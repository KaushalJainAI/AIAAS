"""U2 (gap register): account export and deletion.

The export must contain the account's own data and never another user's,
and must never carry credential secrets. Deletion needs the password and
removes the account (and, by cascade, what it owns).
"""
import json

from django.contrib.auth.models import User
from rest_framework.test import APITestCase

from agents.models import SubAgent
from chat.models import ChatMessage, ChatSession
from credentials.models import Credential, CredentialType


class AccountExportU2Tests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='owner', email='o@example.com', password='pw-owner-1')
        self.other = User.objects.create_user(
            username='other', email='x@example.com', password='pw-other-1')
        self.client.force_authenticate(user=self.user)
        session = ChatSession.objects.create(user=self.user, title='Mine')
        ChatMessage.objects.create(session=session, role='user',
                                   content='my own words')
        other_session = ChatSession.objects.create(user=self.other)
        ChatMessage.objects.create(session=other_session, role='user',
                                   content='someone elses words')
        SubAgent.objects.create(user=self.user, name='Mine Agent', prompt='p')

    def test_u2_export_contains_own_data_and_not_anothers(self):
        r = self.client.get('/api/auth/account/export/')
        self.assertEqual(r.status_code, 200)
        data = json.loads(b''.join(r.streaming_content)
                          if hasattr(r, 'streaming_content') else r.content)
        self.assertEqual(data['exported_for']['email'], 'o@example.com')
        contents = [m['content'] for c in data['chats'] for m in c['messages']]
        self.assertIn('my own words', contents)
        self.assertNotIn('someone elses words', contents)
        self.assertEqual([a['name'] for a in data['agents']], ['Mine Agent'])

    def test_u2_export_never_carries_credential_secrets(self):
        ctype, _ = CredentialType.objects.update_or_create(
            slug='gmail-u2', defaults={'name': 'Gmail U2'})
        Credential.objects.create(
            user=self.user, credential_type=ctype, name='Main',
            encrypted_data=b'secret-bytes')
        r = self.client.get('/api/auth/account/export/')
        body = r.content.decode() if not hasattr(r, 'streaming_content') \
            else b''.join(r.streaming_content).decode()
        self.assertNotIn('secret-bytes', body)
        self.assertNotIn('encrypted_data', body)

    def test_u2_export_requires_auth(self):
        self.client.force_authenticate(user=None)
        r = self.client.get('/api/auth/account/export/')
        self.assertEqual(r.status_code, 401)


class AccountDeleteU2Tests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='leaver', email='l@example.com', password='pw-leaver-1')
        self.client.force_authenticate(user=self.user)
        self.session = ChatSession.objects.create(user=self.user)

    def test_u2_wrong_password_keeps_the_account(self):
        r = self.client.delete('/api/auth/account/',
                               {'password': 'nope'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_u2_correct_password_erases_the_account(self):
        r = self.client.delete('/api/auth/account/',
                               {'password': 'pw-leaver-1'}, format='json')
        self.assertEqual(r.status_code, 204)
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())
        self.assertFalse(ChatSession.objects.filter(pk=self.session.pk).exists())

    def test_u2_delete_requires_auth(self):
        self.client.force_authenticate(user=None)
        r = self.client.delete('/api/auth/account/',
                               {'password': 'pw-leaver-1'}, format='json')
        self.assertEqual(r.status_code, 401)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())
