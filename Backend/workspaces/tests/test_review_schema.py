"""Every unique, partial-unique and check constraint of the six review tables."""
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase

from workspaces.models import (
    CodeFeature, CodeProject, ReviewComment, ReviewDecision, ReviewFinding,
    ReviewGroup, ReviewRound,
)


class SchemaConstraintTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('schema', password='x')
        self.project = CodeProject.objects.create(user=self.user, name='p', workspace_path='/x/p')
        self.feature = self._feature(branch='aiaas/1-a')
        self.round = ReviewRound.objects.create(
            feature=self.feature, number=1, base_sha='a' * 40, head_sha='b' * 40)
        self.group = ReviewGroup.objects.create(round=self.round, order=1, title='g')
        self.finding = ReviewFinding.objects.create(
            group=self.group, severity='info', category='docs', path='f', message='m')

    def _feature(self, **extra):
        return CodeFeature.objects.create(
            user=self.user, project=extra.pop('project', self.project),
            title='t', intent='i', base_branch='main', **extra)

    def _refused(self, fn):
        with self.assertRaises(IntegrityError), transaction.atomic():
            fn()

    def test_defaults(self):
        f = CodeFeature.objects.get(pk=self.feature.pk)
        self.assertEqual((f.status, f.plan, f.max_rounds, f.pr_number), ('planning', {}, 5, None))

    def test_one_branch_per_project_and_blank_is_exempt(self):
        self._refused(lambda: self._feature(branch='aiaas/1-a'))
        self._feature()
        self._feature()

    def test_one_build_per_project(self):
        self._feature(status='implementing')
        self._refused(lambda: self._feature(status='fixing'))
        other = CodeProject.objects.create(user=self.user, name='q', workspace_path='/x/q')
        self._feature(project=other, status='implementing')

    def test_round_number_and_single_current_round(self):
        make = lambda **kw: ReviewRound.objects.create(
            feature=self.feature, base_sha='a', head_sha='b', **kw)
        self._refused(lambda: make(number=1, status='superseded'))
        self._refused(lambda: make(number=2, status='ready'))
        make(number=2, status='superseded')

    def test_group_order_is_unique_in_a_round(self):
        self._refused(lambda: ReviewGroup.objects.create(round=self.round, order=1, title='x'))

    def test_a_comment_on_a_finding_names_its_group(self):
        base = {'round': self.round, 'author': self.user, 'body': 'b'}
        self._refused(lambda: ReviewComment.objects.create(finding=self.finding, **base))
        ReviewComment.objects.create(finding=self.finding, group=self.group, **base)
        ReviewComment.objects.create(**base)

    def test_override_needs_a_finding_and_a_note(self):
        base = {'round': self.round, 'actor': self.user, 'sha': 'a', 'verdict': 'override'}
        self._refused(lambda: ReviewDecision.objects.create(note='why', **base))
        self._refused(lambda: ReviewDecision.objects.create(finding=self.finding, **base))
        ReviewDecision.objects.create(finding=self.finding, note='why', **base)

    def test_group_verdicts_need_a_group(self):
        for verdict in ('approve', 'request_changes', 'reopen'):
            self._refused(lambda v=verdict: ReviewDecision.objects.create(
                round=self.round, actor=self.user, sha='a', verdict=v))
        ReviewDecision.objects.create(
            round=self.round, actor=self.user, sha='a', verdict='merge')
