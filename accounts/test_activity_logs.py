from datetime import datetime, timezone
from unittest.mock import patch

from allauth.account.models import EmailAddress
from django.test import Client, TestCase
from django.urls import reverse

from .activity import record_activity
from .models import ActivityLog, User


class ActivityLogTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username='review-admin', first_name='Reef', last_name='Admin', role='admin',
        )
        self.superadmin = User.objects.create_superuser(
            username='audit-superadmin', password='test-password', role='superadmin',
        )
        self.researcher = User.objects.create_user(
            username='ordinary-researcher', role='researcher', is_staff=True,
        )
        self.client.force_login(self.admin)
        self.url = reverse('activity_logs')

    def make_event(self, actor=None, **overrides):
        fields = {
            'module': ActivityLog.Module.ACCOUNTS,
            'action': ActivityLog.Action.ACCOUNT_APPROVED,
            'target_type': ActivityLog.Target.USER,
            'target_id': 417,
            'description': 'Davao account approved.',
        }
        fields.update(overrides)
        return record_activity(actor or self.admin, **fields)

    def test_log_access_is_read_only_and_requires_an_authorized_role(self):
        entry = self.make_event()
        self.assertEqual(Client().get(self.url).status_code, 302)
        response = self.client.get(self.url)
        self.assertContains(response, 'Davao account approved.')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(self.client.post(self.url, {'action': 'delete'}).status_code, 405)
        self.client.force_login(self.researcher)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.get(reverse('admin:accounts_activitylog_changelist')).status_code, 403)
        self.client.force_login(self.superadmin)
        self.assertRedirects(self.client.get(reverse('admin:accounts_activitylog_changelist')), self.url)
        for name, args in (
            ('admin:accounts_activitylog_add', []),
            ('admin:accounts_activitylog_change', [entry.pk]),
            ('admin:accounts_activitylog_delete', [entry.pk]),
        ):
            self.assertEqual(self.client.post(reverse(name, args=args)).status_code, 403)
        self.assertTrue(ActivityLog.objects.filter(pk=entry.pk).exists())

    def test_filters_use_manila_dates_and_activity_keeps_the_actor_snapshot(self):
        actor = User.objects.create_user(
            username='reviewer-snapshot', first_name='Ana', last_name='Santos', role='researcher',
        )
        event = self.make_event(
            actor, module=ActivityLog.Module.ANALYSIS, action=ActivityLog.Action.ANALYSIS_CORRECTED,
            target_type=ActivityLog.Target.SURVEY_IMAGE, target_id=987, description='Reef image corrected.',
        )
        # December 4 in Manila and December 3 in UTC.
        ActivityLog.objects.filter(pk=event.pk).update(
            created_at=datetime(2026, 12, 3, 17, 30, tzinfo=timezone.utc),
        )
        self.make_event()
        actor.delete()
        filters = {
            'role': 'researcher', 'module': 'analysis', 'action': 'analysis_corrected',
            'status': 'completed', 'date_from': '2026-12-04', 'date_to': '2026-12-04',
        }
        for search in ('Ana Santos', 'Reef image', '987'):
            response = self.client.get(self.url, {**filters, 'q': search})
            self.assertContains(response, 'Ana Santos')
            self.assertContains(response, '1:30:00 AM')
            self.assertNotContains(response, 'Davao account approved.')
        response = self.client.get(self.url, {'date_from': '2026-12-05', 'date_to': '2026-12-04'})
        self.assertContains(response, 'Choose an end date on or after the start date.')

    def test_failed_approval_notification_rolls_back_the_approval_and_audit_entry(self):
        pending = User.objects.create_user(username='rollback', email='rollback@example.com', role='pending')
        EmailAddress.objects.create(user=pending, email=pending.email, verified=True, primary=True)
        with (
            patch('accounts.activity.Notification.objects.create', side_effect=RuntimeError('notification failed')),
            self.assertRaises(RuntimeError),
        ):
            self.client.post(reverse('accept_researcher'), {'action': 'approve', 'user_id': pending.pk})
        pending.refresh_from_db()
        self.assertTrue(pending.is_pending())
        self.assertFalse(ActivityLog.objects.exists())

    def test_django_admin_promotion_records_the_same_approval_event(self):
        pending = User.objects.create_user(username='admin-promotion', email='promote@example.com', role='pending')
        EmailAddress.objects.create(user=pending, email=pending.email, verified=True, primary=True)
        self.client.force_login(self.superadmin)
        url = reverse('admin:accounts_user_change', args=[pending.pk])
        response = self.client.post(url, {
            'username': pending.username, 'email': pending.email, 'role': 'researcher', 'is_active': 'on',
            'date_joined_0': '2026-12-04', 'date_joined_1': '12:00:00', '_save': 'Save',
        })
        self.assertEqual(response.status_code, 302)
        event = ActivityLog.objects.get()
        self.assertEqual((event.actor_id, event.target_id, event.action),
                         (self.superadmin.pk, pending.pk, ActivityLog.Action.ACCOUNT_APPROVED))
        self.assertEqual(pending.notifications.get(verb='account_approved').activity, event)
