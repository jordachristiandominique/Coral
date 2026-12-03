from urllib.parse import urljoin

from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.templatetags.static import static
from django.urls import reverse

from .email_verification import (
    VERIFICATION_LOGO_CONTENT_ID,
    has_verified_registration_email,
    request_registration_verification,
    send_verification_message,
)


class CoralSenseAccountAdapter(DefaultAccountAdapter):
    """Describe account access when allauth completes a sign-in."""

    def pre_login(self, request, user, **kwargs):
        response = super().pre_login(request, user, **kwargs)
        if response is not None or not user.is_pending() or has_verified_registration_email(user):
            return response

        sociallogin = (kwargs.get('signal_kwargs') or {}).get('sociallogin')
        if sociallogin and any(
            address.verified and address.email.casefold() == user.email.casefold()
            for address in sociallogin.email_addresses
        ):
            address, _ = EmailAddress.objects.get_or_create(
                user=user, email=user.email.lower(), defaults={'primary': True},
            )
            if self.confirm_email(request, address):
                return None
        return request_registration_verification(request, user, signup=kwargs.get('signup', False))

    @transaction.atomic
    def confirm_email(self, request, email_address):
        if email_address.pk:
            current = EmailAddress.objects.select_for_update().filter(pk=email_address.pk).first()
            if current is None or current.email != email_address.email:
                return False
            if current.verified:
                email_address.verified = True
                return True
        return super().confirm_email(request, email_address)

    def send_confirmation_mail(self, request, emailconfirmation, signup):
        address = emailconfirmation.email_address
        if not address.user.is_pending():
            return super().send_confirmation_mail(request, emailconfirmation, signup)

        origin = settings.EMAIL_VERIFICATION_ORIGIN or request.build_absolute_uri('/')
        logo_url = (
            f'cid:{VERIFICATION_LOGO_CONTENT_ID}'
            if settings.RESEND_API_KEY
            else urljoin(origin, static('images/logo.png'))
        )
        message = self.render_mail('account/email/verify_registration', address.email, {
            'activate_url': urljoin(origin, reverse('account_confirm_email', args=[emailconfirmation.key])),
            'logo_url': logo_url,
            'expiry_days': settings.ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS,
        })
        send_verification_message(message)

    def add_message(
        self, request, level, message_template=None, message_context=None,
        extra_tags='', message=None,
    ):
        user = (message_context or {}).get('user')
        if message_template == 'account/messages/logged_in.txt' and user and user.is_pending():
            level = messages.INFO
            message_template = None
            message = 'Your account is pending administrator approval. You can access the research workspace after approval.'

        return super().add_message(
            request, level, message_template=message_template,
            message_context=message_context, extra_tags=extra_tags, message=message,
        )
