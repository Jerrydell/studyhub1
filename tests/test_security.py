import io

import pytest

from app import create_app
from app.models import User
from app.security import is_safe_path
from tests.conftest import PASSWORD


@pytest.mark.parametrize('target', ['//evil.example', '/\\evil.example', 'https://evil.example',
                                    '/\t/evil.example', 'evil', '', None])
def test_unsafe_redirect_targets_rejected(target):
    assert not is_safe_path(target)


def test_login_ignores_offsite_next(app, make_user):
    make_user('alice')
    response = app.test_client().post(
        '/auth/login?next=////evil.example',
        data={'email': 'alice@example.com', 'password': PASSWORD})
    assert response.headers['Location'] == '/dashboard'


@pytest.mark.parametrize('key', [None, 'short', 'dev-secret-key-change-in-production'])
def test_production_refuses_weak_secret(key):
    with pytest.raises(RuntimeError):
        create_app('production', {'SECRET_KEY': key})


def test_login_is_rate_limited(app, make_user):
    make_user('alice')
    app.config['RATELIMIT_ENABLED'] = True
    client = app.test_client()
    bad = {'email': 'alice@example.com', 'password': 'wrong'}
    for _ in range(5):
        client.post('/auth/login', data=bad)
    blocked = client.post('/auth/login',
                          data={**bad, 'password': PASSWORD}, follow_redirects=True)
    assert b'Too many attempts' in blocked.data


def test_logout_requires_post(make_user):
    client = make_user('alice')
    assert client.get('/auth/logout').status_code == 405
    assert client.post('/auth/logout').status_code == 302
    assert client.get('/dashboard').status_code == 302


def test_csrf_is_enforced_on_logout(app, make_user):
    client = make_user('alice')
    app.config['WTF_CSRF_ENABLED'] = True
    assert client.post('/auth/logout').status_code == 400


def test_security_headers(app):
    headers = app.test_client().get('/').headers
    assert headers['X-Frame-Options'] == 'DENY'
    assert headers['X-Content-Type-Options'] == 'nosniff'


def test_short_password_rejected(app):
    app.test_client().post('/auth/register', data={
        'username': 'shorty', 'email': 's@example.com',
        'password': 'abcd', 'confirm_password': 'abcd'})
    with app.app_context():
        assert User.query.count() == 0


def test_bad_input_does_not_crash(shared):
    alice, note = shared['alice'], shared['note_id']
    assert alice.post('/settings', data={'username': 'a' * 500}).status_code == 302
    assert alice.post('/notes/generate/save',
                      data={'title': 'tt', 'content': 'c', 'subject_id': 'abc'}).status_code == 302
    assert alice.post(f'/note/{note}/color', json={'color': 'x' * 50}).status_code == 400
    assert alice.post(f'/note/{note}/progress', json=['x']).status_code == 400
    assert alice.post(f'/note/{note}/ai/chat').status_code == 200


def test_photo_is_saved_and_checked_by_content(app, make_user):
    client = make_user('alice')
    png = b'\x89PNG\r\n\x1a\n' + b'0' * 50
    for data, saved in ((b'<script>alert(1)</script>', False), (png, True)):
        client.post('/profile', content_type='multipart/form-data',
                    data={'profile_photo': (io.BytesIO(data), 'me.png')})
        with app.app_context():
            photo = User.query.one().profile_photo
        assert bool(photo) is saved
    assert photo.startswith('data:image/png;base64,')


def test_insecure_password_reset_is_gone(app):
    client = app.test_client()
    assert client.get('/auth/reset-password').status_code == 404
    assert b'reset-password' not in client.get('/auth/login').data
