"""Signal handlers that create in-app notifications for workflow events."""

from allauth.account.models import EmailAddress
from allauth.account.signals import email_confirmed
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.urls import reverse

from .models import User, Notification


@receiver(post_save, sender=EmailAddress)
def notify_admins_of_verified_signup(sender, instance, created, raw, **kwargs):
    # Allauth can create an already-verified address during social signup.
    if created and instance.verified and not raw:
        notify_admins_of_verified_registration(sender, email_address=instance)


@receiver(email_confirmed, sender=EmailAddress)
def notify_admins_of_verified_registration(sender, email_address, **kwargs):
    user = email_address.user
    if not user.is_pending() or user.email.casefold() != email_address.email.casefold():
        return

    name = user.get_full_name() or user.username
    url = reverse('accept_researcher')
    admins = User.objects.filter(role='admin', is_active=True)
    Notification.objects.bulk_create([
        Notification(
            recipient=admin,
            verb='registration_pending',
            message=f'{name} registered and is awaiting approval.',
            url=url,
        )
        for admin in admins
    ])
