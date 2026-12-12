"""
Outward-facing dashboards and pages (O4): a dashboard saved `public` is readable
with no account, so a person has to say yes to it.

Pinned here: an unattended run (schedule, webhook, mission) can save only link
or platform dashboards; an attended call to make one public goes through the
approval policy and the auto-mode reviewer's rules; reversible saves stay free;
and the pages publish tool refuses anything wider than link for every unattended
caller, `mission` included.
"""
from __future__ import annotations

import json

from asgiref.sync import async_to_sync
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from chat.tools import execute_tool, permissions
from chat.tools.dashboards import save_dashboard
from chat.turn import reviewer
from inference.models import Dashboard

User = get_user_model()

TILES = [{'kind': 'text', 'text': 'hi'}]


class DashboardVisibilityTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='dash', password='x')
        from core.models import UserProfile
        UserProfile.objects.update_or_create(user=self.user, defaults={'email_verified': True})  # U5 gate

    def save(self, visibility=None, caller='chat'):
        args = {'title': 'Sales', 'tiles': TILES}
        if visibility is not None:
            args['visibility'] = visibility
        ctx = {'user_id': self.user.id, 'caller': caller}
        return json.loads(async_to_sync(save_dashboard)(args, ctx))

    def test_an_unattended_run_cannot_save_a_public_dashboard(self):
        for caller in ('trigger', 'orchestrator', 'mission'):
            out = self.save('public', caller=caller)
            self.assertIn('needs a person to approve', out['error'], caller)
        self.assertFalse(Dashboard.objects.filter(user=self.user).exists())

    def test_an_unattended_run_may_save_link_and_platform(self):
        for visibility in ('link', 'platform', None):
            out = self.save(visibility, caller='trigger')
            self.assertIn('dashboard_id', out, visibility)
        self.assertEqual(Dashboard.objects.filter(user=self.user).count(), 3)

    def test_an_attended_run_saves_public_itself_and_the_policy_asks(self):
        # The tool does not refuse an attended call; the approval policy pauses
        # the call before dispatch (see the policy tests below).
        out = self.save('public', caller='chat')
        self.assertIn('dashboard_id', out)
        row = Dashboard.objects.get(id=out['dashboard_id'])
        self.assertEqual(row.visibility, 'public')

    def test_an_unknown_visibility_is_still_refused(self):
        out = self.save('secret', caller='chat')
        self.assertIn('must be link, platform or public', out['error'])


class PublicDashboardApprovalTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='gate', password='x')
        from core.models import UserProfile
        UserProfile.objects.update_or_create(user=self.user, defaults={'email_verified': True})  # U5 gate
        self.ctx = {'user_id': self.user.id, 'caller': 'chat'}

    def test_only_a_public_save_needs_a_person(self):
        self.assertTrue(permissions.needs_person_for_args('save_dashboard', {'visibility': 'public'}))
        self.assertTrue(permissions.needs_person_for_args('save_dashboard', {'visibility': ' PUBLIC '}))
        self.assertFalse(permissions.needs_person_for_args('save_dashboard', {'visibility': 'link'}))
        self.assertFalse(permissions.needs_person_for_args('save_dashboard', {}))
        self.assertFalse(permissions.needs_person_for_args('render_dashboard', {'visibility': 'public'}))

    def test_chat_policy_pauses_a_public_save_and_not_a_link_save(self):
        public = async_to_sync(permissions.default_policy)(
            'save_dashboard', {'visibility': 'public'}, self.ctx)
        link = async_to_sync(permissions.default_policy)(
            'save_dashboard', {'visibility': 'link'}, self.ctx)
        self.assertTrue(public)
        self.assertFalse(link)

    def test_an_always_allow_for_that_call_stops_the_prompt(self):
        from chat.models import ToolPermission

        ToolPermission.objects.create(
            user=self.user, tool_name='save_dashboard', session_key='',
            match={'visibility': 'public'})
        self.assertFalse(async_to_sync(permissions.default_policy)(
            'save_dashboard', {'visibility': 'public'}, self.ctx))

    def test_unattended_policy_pauses_a_public_save_too(self):
        self.assertTrue(async_to_sync(permissions.unattended_policy)(
            'save_dashboard', {'visibility': 'public'}, self.ctx))
        self.assertFalse(async_to_sync(permissions.unattended_policy)(
            'save_dashboard', {'visibility': 'link'}, self.ctx))

    def test_auto_mode_reviews_a_public_save_instead_of_running_it_by_rule(self):
        # save_dashboard is reversible, so the rule for auto mode would run it.
        # A public save must not be run by that rule.
        self.assertIn('undone', reviewer.rule_allow('save_dashboard', {'visibility': 'link'}))
        self.assertEqual(reviewer.rule_allow('save_dashboard', {'visibility': 'public'}), '')
        self.assertEqual(reviewer.rule_allow('save_dashboard'), reviewer.rule_allow('save_dashboard', {'visibility': 'link'}))


class PublishToolUnattendedTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='pub', password='x')
        from core.models import UserProfile
        UserProfile.objects.update_or_create(user=self.user, defaults={'email_verified': True})  # U5 gate

    def publish(self, visibility, caller):
        ctx = {'user_id': self.user.id, 'caller': caller}
        args = {'title': 'Outlook', 'kind': 'report', 'body': '# Plans', 'visibility': visibility}
        return json.loads(async_to_sync(execute_tool)('publish_page', args, ctx))

    def test_every_unattended_caller_is_held_to_link(self):
        # `mission` was missing from the tool's own copy of the set.
        for caller in ('trigger', 'orchestrator', 'mission'):
            for visibility in ('platform', 'public'):
                out = self.publish(visibility, caller)
                self.assertIn('unattended', out.get('error', ''), (caller, visibility))
        from inference.models import PublishedPage
        self.assertFalse(PublishedPage.objects.exists())

    def test_a_mission_may_still_publish_a_link(self):
        out = self.publish('link', 'mission')
        self.assertIn('url', out)


class ApprovalShapeTests(SimpleTestCase):
    def test_save_dashboard_is_reversible_and_not_asked_by_name(self):
        from chat.tools.registry import effect_of, sensitive_names

        self.assertEqual(effect_of('save_dashboard'), 'reversible')
        self.assertNotIn('save_dashboard', sensitive_names())
