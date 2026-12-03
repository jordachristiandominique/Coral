from base64 import b64encode
from io import BytesIO
import json
import logging
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from django.conf import settings
from django.templatetags.static import static
from PIL import Image


logger = logging.getLogger(__name__)
ACCOUNT_EMAIL_LOGO_CONTENT_ID = 'coralsense-logo'


def account_email_logo_url(origin):
    if settings.RESEND_API_KEY:
        return f'cid:{ACCOUNT_EMAIL_LOGO_CONTENT_ID}'
    return urljoin(origin, static('images/logo.png'))


def send_account_message(message):
    if not settings.RESEND_API_KEY:
        if settings.RAILWAY_DEPLOYMENT and settings.EMAIL_BACKEND == 'django.core.mail.backends.console.EmailBackend':
            raise OSError('No hosted account email provider configured')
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
            'content_id': ACCOUNT_EMAIL_LOGO_CONTENT_ID,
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
        logger.warning('Account email provider returned HTTP %s', exc.code)
        exc.close()
        raise OSError('Account email provider rejected the message') from None
