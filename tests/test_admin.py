import pytest

from app.extensions import db
from app.models import AdminAction, Notification, Resource, User


def set_role(app, name, role):
    with app.app_context():
        User.query.filter_by(username=name).one().role = role
        db.session.commit()


def user_id(app, name):
    with app.app_context():
        return User.query.filter_by(username=name).one().id


@pytest.fixture
def people(app, make_user):
    clients = {name: make_user(name) for name in ('owner', 'admin', 'student')}
    set_role(app, 'owner', 'owner')
    set_role(app, 'admin', 'admin')
    return clients


PAGES = ['/admin', '/admin/users', '/admin/sources', '/admin/sources/new',
         '/admin/announcements', '/admin/settings', '/admin/log', '/admin/ai', '/admin/content',
         '/admin/reports', '/admin/papers', '/admin/papers/new', '/admin/quizzes']


@pytest.mark.parametrize('path', PAGES)
def test_only_admins_can_see_admin_pages(app, people, path):
    assert people['owner'].get(path).status_code == 200
    assert people['admin'].get(path).status_code == 200
    assert people['student'].get(path).status_code == 404
    assert app.test_client().get(path).status_code == 404


def test_only_owner_changes_roles(app, people):
    student = user_id(app, 'student')
    path = f'/admin/users/{student}/role'
    assert people['admin'].post(path, data={'role': 'admin'}).status_code == 403
    assert people['owner'].post(path, data={'role': 'owner'}).status_code == 400
    people['owner'].post(path, data={'role': 'admin'})
    assert people['student'].get('/admin').status_code == 200


@pytest.mark.parametrize('actor,target', [('admin', 'owner'), ('admin', 'admin'), ('owner', 'owner')])
def test_protected_accounts_cannot_be_suspended(app, people, actor, target):
    response = people[actor].post(f'/admin/users/{user_id(app, target)}/suspend', data={'suspend': '1'})
    assert response.status_code == 403


def test_suspension_signs_out_and_blocks_login(app, people):
    student = people['student']
    people['admin'].post(f'/admin/users/{user_id(app, "student")}/suspend', data={'suspend': '1'})
    assert student.get('/dashboard').status_code == 302
    page = student.post('/auth/login', follow_redirects=True,
                        data={'email': 'student@example.com', 'password': 'correct-horse-battery'})
    assert b'suspended' in page.data


def test_sources_are_hidden_until_published(app, people):
    admin, student = people['admin'], people['student']
    data = {'title': 'Cells guide', 'subject': 'Biology', 'body': '## Cells', 'url': ''}
    admin.post('/admin/sources/new', data=data)
    with app.app_context():
        source = Resource.query.one().id
    assert student.get(f'/library/{source}').status_code == 404
    assert b'Cells guide' not in student.get('/library').data
    admin.post(f'/admin/sources/{source}', data={**data, 'is_published': '1'})
    assert student.get(f'/library/{source}').status_code == 200
    assert b'Cells guide' in student.get('/library?q=cells').data
    assert b'Cells guide' in student.get('/dashboard').data


@pytest.mark.parametrize('url', ['javascript:alert(1)', 'data:text/html,x', 'example.com'])
def test_unsafe_source_links_are_rejected(app, people, url):
    people['admin'].post('/admin/sources/new',
                         data={'title': 'Bad', 'subject': 'X', 'url': url, 'body': ''})
    with app.app_context():
        assert Resource.query.count() == 0


def test_announcement_reaches_users_and_is_logged(app, people):
    people['admin'].post('/admin/announcements', data={'title': 'Hello', 'message': 'Exams soon'})
    with app.app_context():
        assert Notification.query.filter_by(title='Hello').count() == 3
        assert AdminAction.query.count() == 1


def test_daily_ai_limit_is_enforced(app, people, monkeypatch):
    monkeypatch.setattr('app.routes.ai.call_ai', lambda *a, **k: 'ok')
    people['admin'].post('/admin/ai', data={'ai_daily_limit': '2', 'ai_level': 'shs', 'ai_length': 'short',
                                          'feature': ['ai_chat_followup']})
    app.config['RATELIMIT_ENABLED'] = True
    codes = [people['student'].post('/ai/chat-followup', json={'message': 'hi'}).status_code
             for _ in range(3)]
    assert codes == [200, 200, 429]
    assert b'AI requests (24 hours)' in people['admin'].get('/admin').data
