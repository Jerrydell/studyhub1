"""Sends email over SMTP (for example Gmail with an app password, or Brevo)."""

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

log = logging.getLogger(__name__)


def _setting(name, default=''):
    """An environment value without the stray spaces or quotes that come from pasting."""
    return os.environ.get(name, default).strip().strip('"\'').strip()


def mail_settings():
    server = _setting('MAIL_SERVER')
    password = _setting('MAIL_PASSWORD')
    if server == 'smtp.gmail.com':
        password = password.replace(' ', '')  # Google shows app passwords in groups of four
    return {'server': server, 'port': _setting('MAIL_PORT') or '587',
            'username': _setting('MAIL_USERNAME'), 'password': password}


def mail_configured():
    settings = mail_settings()
    return all(settings[k] for k in ('server', 'username', 'password'))


def site_url():
    """The public address, taken from settings and never from the request's Host header."""
    url = os.environ.get('APP_URL')
    if not url:
        host = os.environ.get('VERCEL_URL')
        url = f'https://{host}' if host else 'http://127.0.0.1:5000'
    return url.rstrip('/')


def deliver(to, subject, text):
    """Send one message. Returns '' on success, otherwise the reason (never the password)."""
    settings = mail_settings()
    try:
        message = EmailMessage()
        message['From'] = _setting('MAIL_FROM') or settings['username']
        message['To'] = to
        message['Subject'] = subject
        message.set_content(text)
        port = int(settings['port'])
        context = ssl.create_default_context()
        if port == 465:
            connection = smtplib.SMTP_SSL(settings['server'], port, timeout=15, context=context)
        else:
            connection = smtplib.SMTP(settings['server'], port, timeout=15)
        with connection as smtp:
            if port != 465:
                smtp.starttls(context=context)
            smtp.login(settings['username'], settings['password'])
            smtp.send_message(message)
        return ''
    except Exception as error:
        reason = f'{type(error).__name__}: {error}'
        if settings['password']:
            reason = reason.replace(settings['password'], '[password]')
        return reason[:300]


def send_mail(to, subject, text):
    reason = deliver(to, subject, text)
    if reason:
        log.error('Email could not be sent via %s:%s: %s',
                  mail_settings()['server'], mail_settings()['port'], reason)
    return not reason
