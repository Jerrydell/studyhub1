import smtplib

import pytest

from app import mailer
from app.extensions import db
from app.models import User


@pytest.fixture
def settings(monkeypatch):
    for key, value in {'MAIL_SERVER': ' smtp.gmail.com ', 'MAIL_PORT': '587',
                       'MAIL_USERNAME': '"me@gmail.com"', 'MAIL_PASSWORD': 'abcd efgh ijkl mnop'}.items():
        monkeypatch.setenv(key, value)


def test_pasted_values_are_tidied(settings):
    assert mailer.mail_settings() == {'server': 'smtp.gmail.com', 'port': '587',
                                      'username': 'me@gmail.com', 'password': 'abcdefghijklmnop'}


def test_failure_reason_never_contains_the_password(settings, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError(16, 'Device or resource busy abcdefghijklmnop')

    monkeypatch.setattr(smtplib, 'SMTP', fail)
    reason = mailer.deliver('a@example.com', 's', 't')
    assert 'Errno 16' in reason and 'abcdefghijklmnop' not in reason


def test_only_the_owner_can_send_a_test(app, make_user, settings, monkeypatch):
    owner, admin = make_user('owner'), make_user('admin')
    with app.app_context():
        User.query.filter_by(username='owner').one().role = 'owner'
        User.query.filter_by(username='admin').one().role = 'admin'
        db.session.commit()
    monkeypatch.setattr('app.routes.admin_manage.deliver', lambda *a: 'gaierror: Name not known')
    assert admin.post('/admin/settings/test-email').status_code == 403
    page = owner.post('/admin/settings/test-email', follow_redirects=True).get_data(as_text=True)
    assert 'gaierror: Name not known' in page and 'abcdefgh' not in page
