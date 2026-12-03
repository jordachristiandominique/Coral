import os
import runpy
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from allauth.account.adapter import get_adapter
from allauth.account.models import EmailAddress
from allauth.core.context import request_context
from allauth.socialaccount.models import SocialApp
from django.contrib.sites.models import Site
from django.contrib import messages
from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from .models import User


class LocalAuthSettingsTests(SimpleTestCase):
    def load_local_settings(self, entries, process=None):
        settings_file = Path(__file__).resolve().parent.parent / 'coral_app/settings.py'
        with (
            patch.dict(os.environ, {'DB_ENGINE': 'sqlite', **(process or {})}, clear=True),
            patch('pathlib.Path.is_file', return_value=True),
            patch('decouple.RepositoryEnv', return_value=entries),
        ):
            return runpy.run_path(str(settings_file))

    def test_local_auth_reads_dotenv_with_environment_precedence(self):
        values = self.load_local_settings({
            'GOOGLE_OAUTH_CLIENT_ID': 'file-client',
            'GOOGLE_OAUTH_CLIENT_SECRET': 'file-secret',
            'RESEND_API_KEY': 'test-key',
            'DEFAULT_FROM_EMAIL': 'CoralSense <verify@example.com>',
        }, process={'GOOGLE_OAUTH_CLIENT_ID': 'process-client'})
        self.assertEqual(values['SOCIALACCOUNT_PROVIDERS']['google']['APP'], {
            'client_id': 'process-client', 'secret': 'file-secret',
        })
        self.assertEqual(values['RESEND_API_KEY'], 'test-key')
        self.assertEqual(values['DEFAULT_FROM_EMAIL'], 'CoralSense <verify@example.com>')

    def test_incomplete_google_credentials_leave_database_fallback_available(self):
        values = self.load_local_settings({'GOOGLE_OAUTH_CLIENT_ID': 'file-client'})
        self.assertNotIn('APP', values['SOCIALACCOUNT_PROVIDERS']['google'])
        self.assertEqual(values['RESEND_API_KEY'], '')
        self.assertEqual(values['EMAIL_BACKEND'], 'django.core.mail.backends.console.EmailBackend')


@override_settings(ALLOWED_HOSTS=['testserver', '127.0.0.1'])
class GoogleLoginRoutingTests(TestCase):
    @override_settings(SOCIALACCOUNT_PROVIDERS={'google': {
        'APP': {'client_id': 'test.apps.googleusercontent.com', 'secret': 'test-only'},
    }})
    def test_login_and_registration_link_to_google_with_the_local_callback(self):
        login_url = reverse('google_login')
        for route in ('login', 'register'):
            response = self.client.get(reverse(route), HTTP_HOST='127.0.0.1:8000')
            self.assertContains(response, login_url)
        response = self.client.get(login_url, HTTP_HOST='127.0.0.1:8000')
        self.assertEqual(response.status_code, 302)
        provider_url = urlsplit(response['Location'])
        self.assertEqual(provider_url.hostname, 'accounts.google.com')
        self.assertEqual(parse_qs(provider_url.query)['redirect_uri'], [
            'http://127.0.0.1:8000/oauth/google/login/callback/',
        ])

    @override_settings(SOCIALACCOUNT_PROVIDERS={'google': {}})
    def test_database_google_app_is_only_available_on_the_current_site(self):
        app = SocialApp.objects.create(
            provider='google', name='Google', client_id='test-client', secret='test-only',
        )
        login_url = reverse('google_login')
        self.assertNotContains(self.client.get(reverse('login')), login_url)
        app.sites.add(Site.objects.get_current())
        self.assertContains(self.client.get(reverse('login')), login_url)


class SocialLoginApprovalMessageTests(TestCase):
    def post_login_messages(self, user, signup=False):
        request = RequestFactory().get('/oauth/google/login/callback/')
        SessionMiddleware(lambda request: None).process_request(request)
        request.user = user
        request._messages = FallbackStorage(request)
        with request_context(request):
            get_adapter().post_login(
                request, user, email_verification='none', signal_kwargs=None,
                email=user.email, signup=signup, redirect_url=None,
            )
        return list(messages.get_messages(request))

    def test_new_and_returning_pending_google_users_receive_approval_information(self):
        user = User.objects.create_user(username='pending-google', email='pending@example.com', role='pending')
        for signup in (True, False):
            with self.subTest(signup=signup):
                result = self.post_login_messages(user, signup=signup)
                self.assertEqual(len(result), 1)
                self.assertEqual(result[0].level, messages.INFO)
                self.assertIn('pending administrator approval', str(result[0]))
                self.assertNotIn('Successfully signed in', str(result[0]))
                user.refresh_from_db()
                self.assertEqual(user.role, 'pending')

    def test_approved_accounts_keep_the_standard_success_message(self):
        for role in ('researcher', 'admin', 'superadmin'):
            with self.subTest(role=role):
                user = User.objects.create_user(username=f'approved-{role}', role=role)
                result = self.post_login_messages(user)
                self.assertEqual(len(result), 1)
                self.assertEqual(result[0].level, messages.SUCCESS)
                self.assertIn('Successfully signed in', str(result[0]))

    def test_pending_page_sets_current_expectations_and_workspace_remains_guarded(self):
        user = User.objects.create_user(username='waiting-google', email='waiting@example.com', role='pending')
        EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
        self.client.force_login(user)
        response = self.client.get(reverse('pending_approval'))
        self.assertContains(response, 'Account Pending Approval')
        self.assertContains(response, 'This page will show when your')
        self.assertNotContains(response, '24-48')
        self.assertNotContains(response, 'email notification')
        self.assertRedirects(self.client.get(reverse('researcher_dashboard')), reverse('pending_approval'))
