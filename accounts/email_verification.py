import logging
from smtplib import SMTPException

from allauth.account.models import EmailAddress
from allauth.account.views import ConfirmEmailView
from django.contrib import messages
from django.core.cache import cache
from django.http import Http404
from django.shortcuts import redirect
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache


logger = logging.getLogger(__name__)
VERIFICATION_USER_SESSION_KEY = 'verification_user_id'
VERIFICATION_EMAIL_COOLDOWN_SECONDS = 180


@method_decorator(never_cache, name='dispatch')
class RegistrationEmailConfirmView(ConfirmEmailView):
    def post(self, *args, **kwargs):
        try:
            return super().post(*args, **kwargs)
        except Http404:
            self.object = None
            return self.render_to_response(self.get_context_data())


def has_verified_registration_email(user):
    return bool(user.email) and EmailAddress.objects.filter(
        user=user, email__iexact=user.email, verified=True,
    ).exists()


def request_registration_verification(request, user, *, signup=False):
    request.session[VERIFICATION_USER_SESSION_KEY] = user.pk
    if not user.email:
        messages.error(request, 'This account has no email address. Contact your CoralSense administrator.')
        return redirect('verify_registration_email')

    email = user.email.lower()
    address, _ = EmailAddress.objects.get_or_create(user=user, email=email, defaults={'primary': True})
    if address.verified:
        return redirect('verify_registration_email')

    # Tie the cooldown to the address record so a deleted registration cannot
    # block a new one. This also covers Google callbacks, which use GET.
    if not cache.add(
        f'registration-verification:{address.pk}', True, VERIFICATION_EMAIL_COOLDOWN_SECONDS,
    ):
        messages.info(request, 'Use your most recent verification email or try resending in a few minutes.')
        return redirect('verify_registration_email')

    try:
        address.send_confirmation(request, signup=signup)
    except (OSError, SMTPException):
        logger.warning('Verification email delivery failed for user %s', user.pk)
        messages.error(request, 'We could not send the verification email. Please try again shortly.')
    else:
        messages.info(request, 'Your CoralSense verification email was sent.')
    return redirect('verify_registration_email')
