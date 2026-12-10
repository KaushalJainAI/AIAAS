"""E1 (gap register): a suite with no accepted world runs under a
withhold-only environment — real-account tools are never offered, while
reads and run-local work stay available."""
from django.contrib.auth.models import User
from django.test import TestCase

from agents.models import SubAgent
from eval.environment import (
    EVAL_WITHHOLD_WITHOUT_WORLD, withholding_only)
from eval.models import EvalSuite


class WithholdOnlyE1Tests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='e1u', password='pw')
        self.agent = SubAgent.objects.create(
            user=self.user, name='Evaled', prompt='p')
        self.suite = EvalSuite.objects.create(
            user=self.user, subagent=self.agent, name='No world')

    def test_e1_dangerous_tools_are_withheld(self):
        env = withholding_only(self.user, self.agent, self.suite)
        allowed = {'read_file', 'web_search', 'knowledge_base_search',
                   'message_send', 'publish_page', 'generate_image',
                   'request_signature', 'browser_act', 'call_api',
                   'execute_sql', 'execute_python'}
        withheld = env.withheld_names(set(allowed))
        self.assertTrue(
            {'message_send', 'publish_page', 'generate_image',
             'request_signature', 'browser_act', 'call_api',
             'execute_sql'} <= withheld)
        self.assertFalse(
            withheld & {'read_file', 'web_search', 'knowledge_base_search',
                        'execute_python'})

    def test_e1_every_withheld_name_is_a_real_tool_surface(self):
        # The list must not rot: every name it withholds exists in the
        # grant map (or is a media/browser tool granted elsewhere).
        from agents.grants import GRANT_TOOLS

        granted = set().union(*GRANT_TOOLS.values())
        known_media = {'generate_video', 'generate_audio'}
        self.assertLessEqual(
            set(EVAL_WITHHOLD_WITHOUT_WORLD) - known_media, granted)

    def test_e1_the_factory_marks_the_environment_withhold_only(self):
        env = withholding_only(self.user, self.agent, self.suite)
        self.assertTrue(env.withhold_only)
        self.assertIsNone(env.world)
        self.assertFalse(env.simulates('publish_page'))
