from datetime import timedelta

import pytest

from app.extensions import db
from app.models import Competition, CompetitionEntry, User, utcnow
from app.routes.password import reset_token
from tests.conftest import PASSWORD

QUIZ = {'title': 'Cells race', 'hours': '24', 'count': '1', 'q0-prompt': 'Powerhouse?',
        'q0-option0': 'Nucleus', 'q0-option1': 'Mitochondrion', 'q0-option2': 'Wall',
        'q0-option3': 'Vacuole', 'q0-correct': '1', 'q0-explanation': 'It releases energy.'}


@pytest.fixture
def race(app, make_user):
    host, player, other = make_user('host'), make_user('player'), make_user('other')
    host.post('/compete/new', data=QUIZ)
    with app.app_context():
        code = Competition.query.one().code
    return dict(host=host, player=player, other=other, code=code)


def close(app):
    with app.app_context():
        Competition.query.one().closes_at = utcnow() - timedelta(seconds=1)
        db.session.commit()


def play(client, code, answer):
    client.get(f'/c/{code}/play')
    return client.post(f'/c/{code}/play', data={'q0': answer}, follow_redirects=True)


def test_join_by_code_and_one_attempt_only(app, race):
    player, code = race['player'], race['code']
    joined = player.post('/compete/join', data={'code': f' {code.lower()} '})
    assert joined.headers['Location'] == f'/c/{code}'
    assert b'You scored 1 out of 1' in play(player, code, '1').data
    player.post(f'/c/{code}/play', data={'q0': '0'})
    with app.app_context():
        assert [e.score for e in CompetitionEntry.query.all()] == [1]


def test_answers_stay_hidden_until_closed(app, race):
    player, code = race['player'], race['code']
    play(player, code, '0')
    assert b'It releases energy' not in player.get(f'/c/{code}').data
    assert b'It releases energy' in race['host'].get(f'/c/{code}').data
    close(app)
    assert b'It releases energy' in player.get(f'/c/{code}').data


def test_no_play_after_closing_or_by_host(app, race):
    code = race['code']
    play(race['host'], code, '1')
    race['player'].get(f'/c/{code}/play')
    close(app)
    race['player'].post(f'/c/{code}/play', data={'q0': '1'})
    race['other'].get(f'/c/{code}/play')
    with app.app_context():
        assert [(e.player.username, e.score) for e in CompetitionEntry.query.all()] == [('player', None)]


def test_scoreboard_order_and_host_controls(app, race):
    code, host = race['code'], race['host']
    play(race['player'], code, '0')
    play(race['other'], code, '1')
    page = host.get(f'/c/{code}').get_data(as_text=True)
    assert page.index('>other</span>') < page.index('>player</span>')
    with app.app_context():
        entry = CompetitionEntry.query.filter_by(score=1).one().id
    assert race['player'].post(f'/c/{code}/remove/{entry}').status_code == 403
    assert race['player'].post(f'/c/{code}/delete').status_code == 403
    host.post(f'/c/{code}/remove/{entry}')
    assert b'removed you' in race['other'].get(f'/c/{code}').data
    host.post(f'/c/{code}/delete')
    with app.app_context():
        assert Competition.query.count() == 0 and CompetitionEntry.query.count() == 0


def test_invite_link_survives_login(app, race):
    visitor = app.test_client()
    assert visitor.get(f"/c/{race['code']}").headers['Location'] == '/auth/login'
    response = visitor.post('/auth/login', data={'email': 'player@example.com', 'password': PASSWORD})
    assert response.headers['Location'] == f"/c/{race['code']}"


@pytest.fixture
def mail(monkeypatch):
    sent = []
    for key in ('MAIL_SERVER', 'MAIL_USERNAME', 'MAIL_PASSWORD'):
        monkeypatch.setenv(key, 'x')
    monkeypatch.setenv('APP_URL', 'https://studyhub.example')
    monkeypatch.setattr('app.routes.password.send_mail', lambda *args: sent.append(args))
    return sent


def test_reset_is_off_without_email_settings(app):
    assert app.test_client().get('/auth/forgot').status_code == 404
    assert b'Forgot password' not in app.test_client().get('/auth/login').data


def test_password_reset(app, make_user, mail):
    signed_in = make_user('alice')
    visitor = app.test_client()
    a = visitor.post('/auth/forgot', data={'email': 'ALICE@example.com'}, follow_redirects=True).data
    b = visitor.post('/auth/forgot', data={'email': 'nobody@example.com'}, follow_redirects=True).data
    assert b'reset link is on its way' in a and b'reset link is on its way' in b
    assert len(mail) == 1
    link = mail[0][2].split('https://studyhub.example')[1].split()[0]
    visitor.post(link, data={'password': 'a-brand-new-one', 'confirm': 'a-brand-new-one'})
    with app.app_context():
        assert User.query.one().check_password('a-brand-new-one')
    assert signed_in.get('/dashboard').status_code == 302  # other sessions end
    reused = visitor.post(link, data={'password': 'another-password', 'confirm': 'another-password'},
                          follow_redirects=True)
    assert b'invalid or has expired' in reused.data


def test_expired_or_forged_links_fail(app, make_user, mail, monkeypatch):
    make_user('alice')
    with app.test_request_context():
        token = reset_token(User.query.one())
    client = app.test_client()
    assert client.get('/auth/reset/forged').status_code == 302
    monkeypatch.setattr('app.routes.password.LINK_SECONDS', -1)
    assert client.get(f'/auth/reset/{token}').status_code == 302


def test_new_pages_render(race):
    for path in ['/compete', '/compete/new', '/privacy', '/quizzes', f"/c/{race['code']}", '/dashboard']:
        assert race['player'].get(path).status_code == 200, path
