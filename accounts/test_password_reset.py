import json
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import urlsplit

from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import User


@override_settings(RESEND_API_KEY='')
class PasswordResetTests(TestCase):
    old_password = 'Old-Reef-Key-287!'
    new_password = 'New-Reef-Key-493!'

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username='recovery-user', email='recovery@example.com',
            password=self.old_password, role='researcher',
        )
        self.request_url = reverse('password_reset')
        self.done_url = reverse('password_reset_done')

    def request_reset(self, email):
        return self.client.post(self.request_url, {'email': email})

    def get_reset_path(self):
        self.assertRedirects(self.request_reset(self.user.email), self.done_url)
        message = mail.outbox[-1]
        url = next(line for line in message.body.splitlines() if line.startswith('http'))
        self.assertEqual(urlsplit(url).netloc, 'testserver')
        return urlsplit(url).path

    def test_registered_user_can_reset_password_and_cannot_reuse_link(self):
        link = self.get_reset_path()
        reset_form = self.client.get(link)
        self.assertEqual(reset_form.status_code, 302)
        self.assertNotIn(link.rsplit('/', 2)[1], reset_form.url)
        invalid = self.client.post(reset_form.url, {
            'new_password1': self.new_password, 'new_password2': 'Different-Reef-Key-493!',
        })
        self.assertContains(invalid, 'The two password fields')
        valid = self.client.post(reset_form.url, {
            'new_password1': self.new_password, 'new_password2': self.new_password,
        }, follow=True)
        self.assertContains(valid, 'Your password has been reset')
        login_url = reverse('login')
        self.assertEqual(valid.redirect_chain, [(login_url, 302)])
        self.user.refresh_from_db()
        self.assertFalse(self.user.check_password(self.old_password))
        self.assertTrue(self.user.check_password(self.new_password))
        self.assertContains(self.client.get(link), 'Reset link unavailable')
        self.assertRedirects(self.client.post(login_url, {
            'email': self.user.email, 'password': self.new_password,
        }), reverse('researcher_dashboard'))

    def test_expired_and_tampered_links_offer_a_fresh_request(self):
        link = self.get_reset_path()
        tampered = self.client.get(link.rstrip('/') + 'x/')
        self.assertContains(tampered, 'Request a new link')
        self.assertNotContains(tampered, 'name="new_password1"')
        now = default_token_generator._now()
        with patch.object(default_token_generator, '_now', return_value=now + timedelta(hours=23)):
            self.assertEqual(self.client.get(link).status_code, 302)
        with patch.object(default_token_generator, '_now', return_value=now + timedelta(hours=25)):
            response = self.client.get(link)
            self.assertContains(response, 'Reset link unavailable')
            self.assertNotContains(response, 'name="new_password1"')

    def test_ineligible_accounts_and_cooldown_have_the_same_public_response(self):
        User.objects.create_user(username='google-user', email='google@example.com', role='researcher')
        for email in ('unknown@example.com', 'google@example.com', self.user.email, self.user.email.upper()):
            self.assertRedirects(self.request_reset(email), self.done_url)
        self.assertContains(self.client.get(self.done_url), 'If that address belongs')
        self.assertEqual([message.to for message in mail.outbox], [[self.user.email]])

    @override_settings(RESEND_API_KEY='test-key', EMAIL_VERIFICATION_ORIGIN='https://coralsense.example')
    @patch('accounts.account_email.urlopen')
    def test_resend_payload_includes_a_public_link_and_branded_email(self, send):
        self.assertRedirects(self.request_reset(self.user.email), self.done_url)
        request = send.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(request.full_url, 'https://api.resend.com/emails')
        self.assertEqual(payload['to'], [self.user.email])
        self.assertEqual(payload['subject'], '[CoralSense] Reset your password')
        self.assertIn('https://coralsense.example/accounts/password-reset/', payload['text'])
        self.assertIn('expires in 24 hours', payload['text'])
        self.assertIn('Reset password</a>', payload['html'])
        self.assertIn(f'cid:{payload["attachments"][0]["content_id"]}', payload['html'])
