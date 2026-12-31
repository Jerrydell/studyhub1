"""Sends email over SMTP (for example Gmail with an app password, or Brevo)."""

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

log = logging.getLogger(__name__)


def mail_configured():
    return all(os.environ.get(k) for k in ('MAIL_SERVER', 'MAIL_USERNAME', 'MAIL_PASSWORD'))


def site_url():
    """The public address, taken from settings and never from the request's Host header."""
    url = os.environ.get('APP_URL')
    if not url:
        host = os.environ.get('VERCEL_URL')
        url = f'https://{host}' if host else 'http://127.0.0.1:5000'
    return url.rstrip('/')


def send_mail(to, subject, text):
    message = EmailMessage()
    message['From'] = os.environ.get('MAIL_FROM') or os.environ['MAIL_USERNAME']
    message['To'] = to
    message['Subject'] = subject
    message.set_content(text)
    try:
        port = int(os.environ.get('MAIL_PORT') or 587)
        with smtplib.SMTP(os.environ['MAIL_SERVER'], port, timeout=15) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(os.environ['MAIL_USERNAME'], os.environ['MAIL_PASSWORD'])
            smtp.send_message(message)
        return True
    except Exception as error:
        log.error('Email could not be sent: %s', type(error).__name__)
        return False
