import os

import pytest
from sqlalchemy import event

from app import create_app
from app.extensions import db
from app.models import Note, StudyGroup, Subject, User

PASSWORD = 'correct-horse-battery'


@pytest.fixture
def app():
    url = os.environ.get('TEST_DATABASE_URL', 'sqlite:///:memory:')
    app = create_app('testing', {'SQLALCHEMY_DATABASE_URI': url})
    with app.app_context():
        if db.engine.dialect.name == 'sqlite':
            # Enforce foreign keys, as PostgreSQL does
            event.listen(db.engine, 'connect',
                         lambda conn, _: conn.execute('PRAGMA foreign_keys=ON'))
            db.engine.dispose()
        db.drop_all()
        db.create_all()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def make_user(app):
    def _make(name):
        with app.app_context():
            user = User(username=name, email=f'{name}@example.com')
            user.set_password(PASSWORD)
            db.session.add(user)
            db.session.commit()
        client = app.test_client()
        client.post('/auth/login', data={'email': f'{name}@example.com', 'password': PASSWORD})
        return client
    return _make


@pytest.fixture
def shared(app, make_user):
    """Alice owns a note shared with a group that Bobby has joined; Carol is outside."""
    alice, bobby, carol = make_user('alice'), make_user('bobby'), make_user('carol')
    alice.post('/subject/new', data={'name': 'Maths', 'color': '#000000'})
    with app.app_context():
        subject_id = Subject.query.one().id
    alice.post(f'/subject/{subject_id}/note/new',
               data={'title': 'Algebra', 'content': 'x < 5 and <b>never closed'})
    alice.post('/groups/create', data={'name': 'Study crew'})
    with app.app_context():
        note_id, group = Note.query.one().id, StudyGroup.query.one()
        group_id, code = group.id, group.invite_code
    bobby.post('/groups/join', data={'invite_code': code})
    alice.post(f'/groups/{group_id}/share', data={'note_id': note_id})
    return dict(alice=alice, bobby=bobby, carol=carol,
                subject_id=subject_id, note_id=note_id, group_id=group_id)
