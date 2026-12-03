from base64 import b64decode
from io import BytesIO
import json
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import User


@override_settings(RESEND_API_KEY='')
class RegistrationEmailVerificationTests(TestCase):
    email = 'new-researcher@example.com'
    password = 'Wave-sandbar-2048!'

    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_user(username='review-admin', role='admin')
        self.admin_client = Client()
        self.admin_client.force_login(self.admin)
        self.review_url = reverse('accept_researcher')
        self.verify_url = reverse('verify_registration_email')
        self.login_url = reverse('login')

    def register(self):
        response = self.client.post(reverse('register'), {
            'email': self.email, 'first_name': 'Reef', 'last_name': 'Researcher',
            'password1': self.password, 'password2': self.password,
        })
        self.assertRedirects(response, self.verify_url)
        return User.objects.get(email=self.email)

    def confirmation_url(self):
        message = mail.outbox[-1]
        url = next(line for line in message.body.splitlines() if line.startswith('http'))
        return urlsplit(url).path

    def test_verification_and_admin_approval_are_separate_gates(self):
        user = self.register()
        address = EmailAddress.objects.get(user=user, email=self.email)
        self.assertFalse(address.verified)
        self.assertFalse(self.admin.notifications.exists())
        self.assertNotContains(self.admin_client.get(self.review_url), self.email)
        approval = {'action': 'approve', 'user_id': user.pk}
        self.assertRedirects(self.admin_client.post(self.review_url, approval), self.review_url)
        user.refresh_from_db()
        self.assertTrue(user.is_pending())

        credentials = {'email': self.email, 'password': self.password}
        self.assertRedirects(self.client.post(self.login_url, credentials), self.verify_url)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [self.email])
        self.assertIn('CoralSense logo', message.alternatives[0].content)
        link = self.confirmation_url()
        self.assertContains(self.client.get(link), 'Verify your email')
        address.refresh_from_db()
        self.assertFalse(address.verified)
        self.assertRedirects(self.client.post(link), self.login_url)
        address.refresh_from_db()
        self.assertTrue(address.verified)
        self.assertContains(self.client.post(link), 'Verification link unavailable')
        self.assertEqual(self.admin.notifications.filter(verb='registration_pending').count(), 1)
        self.assertContains(self.admin_client.get(self.review_url), self.email)

        self.assertRedirects(self.client.post(self.login_url, credentials), reverse('pending_approval'))
        dashboard = reverse('researcher_dashboard')
        self.assertRedirects(self.client.get(dashboard), reverse('pending_approval'))
        self.assertRedirects(self.admin_client.post(self.review_url, approval), self.review_url)
        self.assertEqual(self.client.get(dashboard).status_code, 200)

    def test_expired_or_tampered_links_are_rejected_and_resend_can_recover(self):
        user = self.register()
        link = self.confirmation_url()
        tampered = link[:-1] + 'x/'
        self.assertContains(self.client.get(tampered), 'Verification link unavailable')
        with patch('django.core.signing.time.time', return_value=4_102_444_800):
            self.assertContains(self.client.post(link), 'Verification link unavailable')
        self.assertFalse(EmailAddress.objects.get(user=user).verified)
        self.client.post(self.verify_url)
        self.assertEqual(len(mail.outbox), 1)
        cache.clear()
        self.client.post(self.verify_url)
        self.assertEqual(len(mail.outbox), 2)

    def test_registering_again_after_deletion_sends_a_new_verification_link(self):
        original = self.register()
        original_id = original.pk
        original_link = self.confirmation_url()
        self.assertRedirects(self.admin_client.post(self.review_url, {
            'action': 'delete', 'user_id': original_id,
        }), self.review_url)
        self.assertFalse(User.objects.filter(pk=original_id).exists())

        replacement = self.register()
        self.assertNotEqual(replacement.pk, original_id)
        self.assertEqual([message.to for message in mail.outbox], [[self.email], [self.email]])
        replacement_link = self.confirmation_url()
        self.assertNotEqual(original_link, replacement_link)

        self.assertContains(self.client.get(original_link), 'Verification link unavailable')
        self.assertRedirects(self.client.post(replacement_link), self.login_url)
        self.assertTrue(EmailAddress.objects.get(user=replacement).verified)

    @override_settings(EMAIL_VERIFICATION_ORIGIN='https://coralsense.example', RESEND_API_KEY='test-key')
    @patch('accounts.account_email.urlopen')
    def test_hosted_delivery_embeds_the_logo_and_keeps_the_public_verification_link(self, send):
        self.register()
        request = send.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(request.full_url, 'https://api.resend.com/emails')
        self.assertEqual(payload['to'], [self.email])
        self.assertEqual(payload['subject'], '[CoralSense] Verify your email address')
        self.assertIn('https://coralsense.example/oauth/confirm-email/', payload['text'])
        self.assertIn('https://coralsense.example/oauth/confirm-email/', payload['html'])
        attachment, = payload['attachments']
        self.assertEqual(attachment['content_type'], 'image/png')
        self.assertIn(f'src="cid:{attachment["content_id"]}"', payload['html'])
        self.assertNotIn('/static/images/logo.png', payload['html'])
        with Image.open(BytesIO(b64decode(attachment['content'], validate=True))) as logo:
            self.assertEqual(logo.format, 'PNG')
            self.assertEqual(max(logo.size), 96)
            logo.verify()

    def test_delivery_error_preserves_registration_for_resend(self):
        with patch('accounts.adapters.send_account_message', side_effect=OSError):
            user = self.register()
        self.assertFalse(EmailAddress.objects.get(user=user).verified)
        self.assertFalse(self.admin.notifications.exists())
        cache.clear()
        self.client.post(self.verify_url)
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(SOCIALACCOUNT_PROVIDERS={'google': {
        'APP': {'client_id': 'test.apps.googleusercontent.com', 'secret': 'test-only'},
    }})
    def test_google_registration_requires_the_coralsense_verification_link(self):
        def continue_with_google():
            start = self.client.get(reverse('google_login'))
            self.assertEqual(start.status_code, 302)
            state = parse_qs(urlsplit(start['Location']).query)['state'][0]
            with (
                patch(
                    'allauth.socialaccount.providers.google.views.GoogleOAuth2Adapter.get_access_token_data',
                    return_value={'access_token': 'test-token', 'id_token': 'test-id-token'},
                ),
                patch(
                    'allauth.socialaccount.providers.google.views.GoogleOAuth2Adapter._decode_id_token',
                    return_value={
                        'sub': 'google-test-user', 'email': self.email, 'email_verified': True,
                        'given_name': 'Reef', 'family_name': 'Researcher',
                    },
                ),
            ):
                return self.client.get(reverse('google_callback'), {'state': state, 'code': 'test-code'})

        self.assertRedirects(continue_with_google(), self.verify_url)
        user = SocialAccount.objects.get(provider='google', uid='google-test-user').user
        address = EmailAddress.objects.get(user=user, email=self.email)
        self.assertFalse(address.verified)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertFalse(self.admin.notifications.exists())
        self.assertNotContains(self.admin_client.get(self.review_url), self.email)
        self.assertContains(self.client.get(self.verify_url), 'the same Google account')
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.email])

        self.assertRedirects(continue_with_google(), self.verify_url)
        self.assertEqual(len(mail.outbox), 1)
        address.refresh_from_db()
        self.assertFalse(address.verified)

        self.assertRedirects(self.client.post(self.confirmation_url()), self.login_url)
        address.refresh_from_db()
        self.assertTrue(address.verified)
        self.assertEqual(self.admin.notifications.filter(verb='registration_pending').count(), 1)
        self.assertRedirects(continue_with_google(), reverse('pending_approval'))
        dashboard = reverse('researcher_dashboard')
        self.assertRedirects(self.client.get(dashboard), reverse('pending_approval'))
        self.admin_client.post(self.review_url, {'action': 'approve', 'user_id': user.pk})
        self.assertEqual(self.client.get(dashboard).status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
