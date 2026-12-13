"""`/api/seo/p/<slug>/`: the link preview for a public published page.

Same rules as the public page detail route: only `public` and listed pages get
a card, and every refusal is the same 404 with the same body. A report's card
describes itself by its opening words, with its markdown stripped, and a
title is escaped like any other text.
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from inference.pages import publish

User = get_user_model()


class PagePreviewTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user('owner', 'owner@example.com', 'pw')
        from core.models import UserProfile
        UserProfile.objects.update_or_create(user=self.owner, defaults={'email_verified': True})  # U5 gate

    def page(self, visibility='public', title='Q3 review', body='# Q3\nRevenue grew.'):
        return publish(self.owner, title=title, kind='report', body=body,
                       visibility=visibility)

    def preview(self, slug):
        return self.client.get(reverse('seo-page-preview', args=[slug]))

    def test_a_public_report_gets_a_card_with_its_title_and_opening_words(self):
        page = self.page()
        response = self.preview(page.slug)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        body = response.content.decode()
        self.assertIn('<meta property="og:title" content="Q3 review — AIAAS">', body)
        self.assertIn('<meta property="og:description" content="Q3 Revenue grew.">', body)
        self.assertIn(f'<link rel="canonical" href="{settings.PUBLIC_SITE_URL}/p/{page.slug}">', body)
        self.assertEqual(response['Cache-Control'], 'public, max-age=300')

    def test_a_title_with_markup_is_escaped(self):
        page = self.page(title='<script>alert(1)</script>')
        body = self.preview(page.slug).content.decode()
        self.assertNotIn('<script>alert(1)</script>', body)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', body)

    def test_link_and_platform_pages_are_a_404_like_a_missing_slug(self):
        missing = self.preview('never-existed').content
        for visibility in ('link', 'platform'):
            page = self.page(visibility=visibility, title=f'Private {visibility}')
            response = self.preview(page.slug)
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND, visibility)
            self.assertEqual(response.content, missing, visibility)

    def test_a_withdrawn_public_page_is_a_404(self):
        page = self.page()
        page.is_listed = False
        page.save(update_fields=['is_listed'])

        response = self.preview(page.slug)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.content, self.preview('never-existed').content)
