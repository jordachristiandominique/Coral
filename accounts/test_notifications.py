from datetime import date

from allauth.account.models import EmailAddress
from django.test import Client, TestCase
from django.urls import reverse

from .models import ActivityLog, DataRepository, Notification, User


class NotificationDeliveryTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username='admin-notification', role='admin')
        self.researcher = User.objects.create_user(
            username='new-researcher', email='researcher@example.com', role='pending',
        )
        EmailAddress.objects.create(user=self.researcher, email=self.researcher.email, verified=True, primary=True)
        self.other = User.objects.create_user(username='unrelated', role='researcher')
        self.admin_client = Client()
        self.admin_client.force_login(self.admin)
        self.researcher_client = Client()
        self.researcher_client.force_login(self.researcher)
        self.feed = reverse('notification_feed')

    def test_registration_and_approval_are_available_to_their_recipients(self):
        admin_feed = self.admin_client.get(self.feed)
        self.assertIn('no-store', admin_feed['Cache-Control'])
        self.assertEqual(admin_feed.json()['unread_count'], 1)
        self.assertEqual(admin_feed.json()['items'][0]['verb'], 'registration_pending')
        pending = self.researcher_client.get(self.feed).json()
        self.assertEqual(pending['items'], [])
        self.assertFalse(pending['researcher_approved'])

        response = self.admin_client.post(reverse('accept_researcher'), {
            'action': 'approve', 'user_id': self.researcher.pk,
        })
        self.assertEqual(response.status_code, 302)
        approved = self.researcher_client.get(self.feed).json()
        self.assertTrue(approved['researcher_approved'])
        self.assertEqual(approved['unread_count'], 1)
        self.assertEqual(approved['items'][0]['verb'], 'account_approved')
        event = ActivityLog.objects.get(action=ActivityLog.Action.ACCOUNT_APPROVED)
        self.assertEqual((event.actor_id, event.actor_role, event.target_id),
                         (self.admin.pk, 'admin', self.researcher.pk))
        self.assertEqual(self.researcher.notifications.get(verb='account_approved').activity, event)
        self.admin_client.post(reverse('accept_researcher'), {
            'action': 'approve', 'user_id': self.researcher.pk,
        })
        self.assertEqual(ActivityLog.objects.count(), 1)
        self.assertEqual(self.researcher.notifications.count(), 1)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.feed).json()['items'], [])

    def test_read_unread_and_mark_all_are_private(self):
        note = Notification.objects.get(recipient=self.admin)
        status_url = reverse('notification_status')
        self.client.force_login(self.other)
        payload = {'id': note.pk, 'is_read': 'true'}
        self.assertEqual(self.client.post(status_url, payload).status_code, 404)
        self.assertEqual(self.admin_client.post(status_url, payload).status_code, 200)
        self.assertEqual(self.admin_client.get(self.feed).json()['unread_count'], 0)
        self.assertEqual(self.admin_client.post(status_url, {**payload, 'is_read': 'false'}).status_code, 200)
        self.assertEqual(self.admin_client.get(self.feed).json()['unread_count'], 1)
        self.assertEqual(self.admin_client.post(reverse('notifications_mark_read')).status_code, 200)
        self.assertEqual(self.admin_client.get(self.feed).json()['unread_count'], 0)
        self.assertEqual(self.admin_client.get(status_url).status_code, 405)
        strict_client = Client(enforce_csrf_checks=True)
        strict_client.force_login(self.admin)
        self.assertEqual(strict_client.post(status_url, payload).status_code, 403)
        self.assertEqual(Client().get(self.feed).status_code, 302)

    def test_saving_tags_notifies_the_new_collaborator_once(self):
        batch = DataRepository.objects.create(
            user=self.admin, name='Shared survey', area_name='Reef', survey_date=date(2026, 11, 30),
            latitude=7, longitude=125,
        )
        detail = reverse('batch_detail', args=[batch.pk])
        payload = {
            'name': batch.name, 'area_name': batch.area_name, 'survey_date': '2026-11-30',
            'latitude': '7', 'longitude': '125', 'surveyor_tags_present': 'on',
            'surveyor_ids': [self.admin.pk, self.other.pk],
        }
        for _ in range(2):
            self.assertRedirects(self.admin_client.post(detail, payload), detail, fetch_redirect_response=False)
        self.client.force_login(self.other)
        items = self.client.get(self.feed).json()['items']
        self.assertEqual([(item['verb'], item['url']) for item in items], [('repository_shared', detail)])
        self.assertFalse(Notification.objects.filter(recipient=self.admin, verb='repository_shared').exists())
