from base64 import b64encode
from io import BytesIO
import json
import logging
from smtplib import SMTPException
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from allauth.account.models import EmailAddress
from allauth.account.utils import send_email_confirmation
from allauth.account.views import ConfirmEmailView
from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.http import Http404
from django.shortcuts import redirect
from django.utils.crypto import salted_hmac
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from PIL import Image


logger = logging.getLogger(__name__)
VERIFICATION_USER_SESSION_KEY = 'verification_user_id'
VERIFICATION_LOGO_CONTENT_ID = 'coralsense-verification-logo'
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
    EmailAddress.objects.get_or_create(user=user, email=email, defaults={'primary': True})
    email_hash = salted_hmac('coralsense.registration-verification', email).hexdigest()
    # Allauth's rate limiter skips GET, including the Google callback.
    if not cache.add(
        f'registration-verification:{email_hash}', True, VERIFICATION_EMAIL_COOLDOWN_SECONDS,
    ):
        messages.info(request, 'Use your most recent verification email or try resending in a few minutes.')
        return redirect('verify_registration_email')

    try:
        sent = send_email_confirmation(request, user, signup=signup, email=email)
    except (OSError, SMTPException):
        logger.warning('Verification email delivery failed for user %s', user.pk)
        messages.error(request, 'We could not send the verification email. Please try again shortly.')
    else:
        if not sent:
            messages.info(request, 'Use your most recent verification email or try resending in a few minutes.')
    return redirect('verify_registration_email')


def send_verification_message(message):
    if not settings.RESEND_API_KEY:
        if settings.RAILWAY_DEPLOYMENT and settings.EMAIL_BACKEND == 'django.core.mail.backends.console.EmailBackend':
            raise OSError('No hosted verification email provider configured')
        message.send()
        return

    # Use the bundled logo so recipients do not need to fetch it from Railway.
    with Image.open(settings.BASE_DIR / 'static' / 'images' / 'logo.png') as source:
        logo = source.convert('RGBA')
    logo.thumbnail((96, 96), Image.Resampling.LANCZOS)
    logo_buffer = BytesIO()
    logo.save(logo_buffer, format='PNG', optimize=True)

    payload = {
        'from': message.from_email,
        'to': message.to,
        'subject': message.subject,
        'text': message.body,
        'html': next(content for content, kind in message.alternatives if kind == 'text/html'),
        'attachments': [{
            'filename': 'coralsense-logo.png',
            'content_type': 'image/png',
            'content_id': VERIFICATION_LOGO_CONTENT_ID,
            'content': b64encode(logo_buffer.getvalue()).decode('ascii'),
        }],
    }
    request = Request(
        'https://api.resend.com/emails',
        data=json.dumps(payload).encode('utf-8'),
        headers={
            'Authorization': f'Bearer {settings.RESEND_API_KEY}',
            'Content-Type': 'application/json',
            'User-Agent': 'CoralSense',
        },
        method='POST',
    )
    try:
        with urlopen(request, timeout=10):
            pass
    except HTTPError as exc:
        logger.warning('Verification email provider returned HTTP %s', exc.code)
        exc.close()
        raise OSError('Verification email provider rejected the message') from None
