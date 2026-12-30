import pytest
from sqlalchemy.exc import IntegrityError

from app import create_app
from app.extensions import db
from app.models import ExamDate, Note, Notification, StudyGroup, Subject, User
from config import normalise_db_url


@pytest.mark.parametrize('scheme', ['postgres', 'postgresql'])
def test_database_url_keeps_ssl_options(scheme):
    url = f'{scheme}://u:p@host/db?sslmode=require&channel_binding=require'
    assert normalise_db_url(url) == (
        'postgresql+psycopg://u:p@host/db?sslmode=require&channel_binding=require')


def test_production_requires_postgres():
    with pytest.raises(RuntimeError, match='DATABASE_URL'):
        create_app('production', {'SECRET_KEY': 'k' * 40, 'SQLALCHEMY_DATABASE_URI': ''})


def test_static_files_served_from_public(app):
    for path in ('/static/css/style.css', '/static/js/markdown.js'):
        assert app.test_client().get(path).status_code == 200


@pytest.mark.parametrize('field,value', [('username', 'ALICE'), ('email', 'Alice@Example.com')])
def test_identity_is_unique_regardless_of_case(app, make_user, field, value):
    make_user('alice')
    with app.app_context():
        data = {'username': 'other', 'email': 'other@example.com', field: value}
        db.session.add(User(password_hash='x', **data))
        with pytest.raises(IntegrityError):
            db.session.commit()


def test_database_cascades_when_a_user_is_deleted(app, shared):
    """Delete with SQL, bypassing the ORM, so only the database rules apply."""
    with app.app_context():
        db.session.execute(db.delete(User).where(User.username == 'alice'))
        db.session.commit()
        for model in (Subject, Note, StudyGroup, ExamDate):
            assert model.query.count() == 0, model.__name__
        assert Notification.query.join(User).filter(User.username == 'alice').count() == 0


def test_leaderboard_is_opt_in(shared):
    alice, bobby = shared['alice'], shared['bobby']
    assert b'Nobody has joined yet' in bobby.get('/leaderboard').data
    alice.post('/leaderboard/participation', data={'join': '1'})
    page = bobby.get('/leaderboard').get_data(as_text=True)
    assert 'alice' in page
    assert '>15</strong>' in page  # one subject (5) and one note (10)
    alice.post('/leaderboard/participation', data={'join': '0'})
    assert b'Nobody has joined yet' in bobby.get('/leaderboard').data
