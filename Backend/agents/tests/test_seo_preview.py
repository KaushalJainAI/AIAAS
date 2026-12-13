"""`/api/seo/a/<slug>/`: the link preview for a publicly shared agent.

What is pinned: a public agent gets a card with its own name and tagline, the
markup in a name or tagline is escaped rather than rendered, and every refusal
(link-only, platform, withdrawn, never existed) is the same 404 with the same
body, so the preview cannot be used to tell which slugs exist privately.
"""
from django.conf import settings
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from agents.models import SubAgent


class AgentPreviewTests(APITestCase):
    def setUp(self):
        self.author = User.objects.create_user('author', 'a@example.com', 'pw')
        from core.models import UserProfile
        UserProfile.objects.update_or_create(user=self.author, defaults={'email_verified': True})  # U5 gate
        self.agent = SubAgent.objects.create(
            user=self.author, name='Reconciler', prompt='Reconcile.',
            tool_grants={'webSearch': True},
        )
        self.share_url = reverse('orchestrator:agent_share', args=[self.agent.id])

    def publish(self, visibility, tagline='Reconciles invoices.'):
        self.client.force_authenticate(user=self.author)
        response = self.client.post(
            self.share_url,
            {'tagline': tagline, 'visibility': visibility},
            format='json')
        assert response.status_code == status.HTTP_200_OK, response.data
        self.client.force_authenticate(user=None)
        return response.data['slug']

    def preview(self, slug):
        return self.client.get(reverse('seo-agent-preview', args=[slug]))

    # ---- a public agent ---------------------------------------------------

    def test_a_public_agent_gets_a_card_with_its_own_name(self):
        slug = self.publish('public')
        response = self.preview(slug)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response['Content-Type'].startswith('text/html'))
        body = response.content.decode()
        self.assertIn('<meta property="og:title" content="Reconciler — AIAAS">', body)
        self.assertIn('<meta property="og:description" content="Reconciles invoices.">', body)
        self.assertIn(f'<link rel="canonical" href="{settings.PUBLIC_SITE_URL}/a/{slug}">', body)
        self.assertIn(f'<meta property="og:image" content="{settings.PUBLIC_SITE_URL}/og-image.png">', body)
        self.assertIn('<meta name="twitter:card" content="summary_large_image">', body)

    def test_the_preview_may_be_cached_for_five_minutes(self):
        slug = self.publish('public')
        self.assertEqual(self.preview(slug)['Cache-Control'], 'public, max-age=300')

    def test_markup_in_the_name_and_tagline_is_escaped(self):
        self.agent.name = '<script>alert(1)</script>'
        self.agent.save(update_fields=['name'])
        slug = self.publish('public', tagline='<img src=x onerror=alert(2)>')

        body = self.preview(slug).content.decode()
        self.assertNotIn('<script>alert(1)</script>', body)
        self.assertNotIn('<img src=x', body)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', body)
        self.assertIn('&lt;img src=x onerror=alert(2)&gt;', body)

    # ---- every refusal is the same 404 ------------------------------------

    def test_link_and_platform_shares_are_a_404_like_a_missing_slug(self):
        missing = self.preview('never-existed').content
        for n, visibility in enumerate(('link', 'platform')):
            agent = SubAgent.objects.create(
                user=self.author, name=f'Private {n}', prompt='Keep it private.',
                tool_grants={'webSearch': True},
            )
            self.client.force_authenticate(user=self.author)
            share = self.client.post(
                reverse('orchestrator:agent_share', args=[agent.id]),
                {'tagline': 'Not for strangers.', 'visibility': visibility},
                format='json')
            self.client.force_authenticate(user=None)
            self.assertEqual(share.status_code, status.HTTP_200_OK, share.data)

            response = self.preview(share.data['slug'])
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, visibility)
            self.assertEqual(response.content, missing, visibility)

    def test_a_withdrawn_public_agent_is_a_404(self):
        slug = self.publish('public')
        self.client.force_authenticate(user=self.author)
        self.client.delete(self.share_url)
        self.client.force_authenticate(user=None)

        response = self.preview(slug)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.content, self.preview('never-existed').content)

    def test_the_preview_and_the_json_detail_agree_on_visibility(self):
        slug = self.publish('link')
        json_detail = self.client.get(reverse('orchestrator:public_agent_detail', args=[slug]))
        self.assertEqual(json_detail.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.preview(slug).status_code, status.HTTP_404_NOT_FOUND)
