import json
import io
from unittest.mock import patch

import pytest

from app import ai_service, cloudinary_client
from app.extensions import db
from app.models import (
    AIRequest, Announcement, Category, Note, Notification, PaperImage, PastPaper, Report, Resource,
    StudyGroup, Subject, User
)

PAPER = {'title': 'Core Maths Paper 2', 'subject': 'Mathematics', 'exam_type': 'WASSCE (School)',
         'year': '2024', 'paper': 'Paper 2', 'description': ''}


@pytest.fixture
def people(app, make_user, monkeypatch):
    monkeypatch.setenv('CLOUDINARY_URL', 'cloudinary://key:topsecret@MyCloud')
    clients = {name: make_user(name) for name in ('boss', 'helper', 'pupil')}
    with app.app_context():
        User.query.filter_by(username='boss').one().role = 'owner'
        User.query.filter_by(username='helper').one().role = 'admin'
        db.session.commit()
    return clients


def uid(app, name):
    with app.app_context():
        return User.query.filter_by(username=name).one().id


def upload(public_id='studyhub/past-papers/p1'):
    return {'public_id': public_id, 'version': 7, 'width': 1000, 'height': 1400,
            'secure_url': f'https://res.cloudinary.com/MyCloud/image/upload/v7/{public_id}.jpg',
            'signature': cloudinary_client.sign({'public_id': public_id, 'version': '7'}, 'topsecret')}


def make_paper(app, client):
    client.post('/admin/papers/new', data=PAPER)
    with app.app_context():
        return PastPaper.query.one().id


def test_upload_ticket_never_contains_the_secret(app, people):
    paper = make_paper(app, people['boss'])
    ticket = people['boss'].post(f'/admin/papers/{paper}/sign').get_json()
    assert 'topsecret' not in json.dumps(ticket)
    assert ticket['url'] == 'https://api.cloudinary.com/v1_1/MyCloud/image/upload'
    assert people['pupil'].post(f'/admin/papers/{paper}/sign').status_code == 404


@pytest.mark.parametrize('change', [
    {'signature': 'forged'}, {'secure_url': 'https://evil.example/v7/studyhub/past-papers/p1.jpg'},
    {'public_id': 'someone/else'}])
def test_unverified_uploads_are_rejected(app, people, change):
    paper = make_paper(app, people['boss'])
    assert people['boss'].post(f'/admin/papers/{paper}/pages',
                               json={**upload(), **change}).status_code == 400


def test_paper_lifecycle(app, people):
    boss, pupil = people['boss'], people['pupil']
    paper = make_paper(app, boss)
    boss.post(f'/admin/publish/paper/{paper}', data={'publish': '1'})
    assert pupil.get(f'/past-questions/{paper}').status_code == 404  # no pages yet
    for name in ('p1', 'p2'):
        assert boss.post(f'/admin/papers/{paper}/pages',
                         json=upload(f'studyhub/past-papers/{name}')).status_code == 200
    with app.app_context():
        second = PaperImage.query.filter(PaperImage.public_id.endswith('p2')).one().id
    boss.post(f'/admin/papers/{paper}/pages/{second}/up')
    boss.post(f'/admin/publish/paper/{paper}', data={'publish': '1'})
    page = pupil.get(f'/past-questions/{paper}').get_data(as_text=True)
    assert 'f_auto,q_auto,c_limit,w_800/' in page and 'loading="lazy"' in page
    assert page.index('/p2.jpg') < page.index('/p1.jpg')
    assert b'Core Maths' in pupil.get('/past-questions?year=2024&subject=Mathematics').data

    with patch('app.routes.admin_papers.destroy', side_effect=cloudinary_client.CloudinaryError('down')):
        boss.post(f'/admin/papers/{paper}/delete')
    with app.app_context():
        assert PaperImage.query.count() == 2  # nothing forgotten while the image still exists
    with patch('app.routes.admin_papers.destroy') as destroy:
        boss.post(f'/admin/papers/{paper}/delete')
    assert destroy.call_count == 2
    with app.app_context():
        assert PastPaper.query.count() == 0 and PaperImage.query.count() == 0


def test_delete_user_needs_email_and_removes_their_data(app, people):
    pupil = people['pupil']
    pupil.post('/subject/new', data={'name': 'Art', 'color': '#000000'})
    target = uid(app, 'pupil')
    people['boss'].post(f'/admin/users/{target}/delete', data={'email': 'wrong@example.com'})
    with app.app_context():
        assert db.session.get(User, target)
    people['boss'].post(f'/admin/users/{target}/delete', data={'email': 'pupil@example.com'})
    with app.app_context():
        assert db.session.get(User, target) is None and Subject.query.count() == 0


@pytest.mark.parametrize('actor,target', [('boss', 'boss'), ('helper', 'boss'), ('helper', 'helper')])
def test_protected_accounts_cannot_be_deleted(app, people, actor, target):
    response = people[actor].post(f'/admin/users/{uid(app, target)}/delete',
                                  data={'email': f'{target}@example.com'})
    assert response.status_code == 403


def test_user_page_shows_statistics_not_notes(app, people):
    pupil = people['pupil']
    pupil.post('/subject/new', data={'name': 'Art', 'color': '#000000'})
    with app.app_context():
        subject = Subject.query.one().id
    pupil.post(f'/subject/{subject}/note/new', data={'title': 'My secret', 'content': 'private words here'})
    page = people['boss'].get(f'/admin/users/{uid(app, "pupil")}').data
    assert b'Notes' in page and b'My secret' not in page


class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_ai_settings_change_the_real_request(app, people, monkeypatch):
    monkeypatch.setenv('OPENROUTER_API_KEY', 'sk-test-secret')
    sent = []

    def fake(request, timeout):
        sent.append(json.loads(request.data))
        return Reply(json.dumps({'choices': [{'message': {'content': 'ok'}}]}).encode())

    monkeypatch.setattr(ai_service.urllib.request, 'urlopen', fake)
    boss, pupil = people['boss'], people['pupil']
    boss.post('/admin/ai', data={'ai_daily_limit': '9', 'ai_level': 'jhs', 'ai_length': 'medium',
                                 'ai_style': 'Use Ghanaian examples.', 'ai_models': 'my/model',
                                 'feature': ['ai_chat_followup']})
    assert pupil.post('/ai/chat-followup', json={'message': 'hi'}).get_json()['reply'] == 'ok'
    system = sent[0]['messages'][0]['content']
    assert sent[0]['model'] == 'my/model'
    assert 'Junior High' in system and 'Ghanaian' in system and 'LaTeX' in system
    pupil.post('/subject/new', data={'name': 'Art', 'color': '#000000'})
    off = pupil.post('/ai/study-plan')
    assert off.status_code == 503 and 'turned this AI feature off' in off.get_json()['error']
    page = boss.get('/admin/ai').get_data(as_text=True)
    assert '1 calls' in page and 'sk-test-secret' not in page


def test_ai_errors_are_logged_without_the_key(app, people, monkeypatch):
    monkeypatch.setenv('OPENROUTER_API_KEY', 'sk-test-secret')

    def fail(request, timeout):
        raise OSError('bad key sk-test-secret')

    monkeypatch.setattr(ai_service.urllib.request, 'urlopen', fail)
    people['pupil'].post('/ai/chat-followup', json={'message': 'hi'})
    with app.app_context():
        errors = [r.error for r in AIRequest.query.all()]
    assert errors and all('sk-test-secret' not in e for e in errors)


def test_renaming_a_subject_updates_content(app, people):
    boss = people['boss']
    boss.post('/admin/content', data={'name': 'Maths'})
    boss.post('/admin/sources/new', data={'title': 'Guide', 'subject': 'Maths', 'body': 'x', 'url': ''})
    with app.app_context():
        category = Category.query.one().id
    boss.post(f'/admin/content/{category}', data={'name': 'Core Mathematics'})
    with app.app_context():
        assert Resource.query.one().subject == 'Core Mathematics'


def test_report_and_resolve(app, people):
    pupil = people['pupil']
    pupil.post('/report', data={'kind': 'quiz', 'message': 'Answer 2 is wrong', 'page': '//evil.example'})
    with app.app_context():
        report = Report.query.one()
        assert report.page == ''
        rid = report.id
    assert pupil.get('/admin/reports').status_code == 404
    people['helper'].post(f'/admin/reports/{rid}', data={'resolution': 'Fixed'})
    with app.app_context():
        assert db.session.get(Report, rid).status == 'resolved'
        assert Notification.query.filter_by(message='Fixed').count() == 1


def test_announcement_edit_and_delete(app, people):
    boss = people['boss']
    boss.post('/admin/announcements', data={'title': 'Hi', 'message': 'Draft', 'audience': 'user',
                                            'email': 'pupil@example.com', 'action': 'draft'})
    with app.app_context():
        item = Announcement.query.one().id
        assert Notification.query.count() == 0
    data = {'title': 'Hi', 'message': 'Sent', 'audience': 'user', 'email': 'pupil@example.com'}
    boss.post(f'/admin/announcements/{item}', data=data)
    boss.post(f'/admin/announcements/{item}', data={**data, 'message': 'Edited'})
    with app.app_context():
        assert [n.message for n in Notification.query.all()] == ['Edited']
    boss.post(f'/admin/announcements/{item}/delete')
    with app.app_context():
        assert Notification.query.count() == 0


def test_platform_settings_and_backup_are_owner_only(app, people):
    boss, helper = people['boss'], people['helper']
    assert helper.post('/admin/settings', data={}).status_code == 403
    assert helper.post('/admin/backup/content').status_code == 403
    boss.post('/admin/settings', data={'site_notice': 'Exam week'})
    visitor = app.test_client()
    assert b'Exam week' in visitor.get('/auth/login').data
    assert visitor.get('/auth/register').status_code == 302
    assert people['pupil'].get('/leaderboard').status_code == 404
    backup = boss.post('/admin/backup/content')
    assert backup.status_code == 200 and b'password' not in backup.data
    assert b'@example.com' not in backup.data
    assert b'Downloaded a content backup' in boss.get('/admin/log').data


def test_student_pages_render(people):
    for path in ['/past-questions', '/report', '/dashboard']:
        assert people['pupil'].get(path).status_code == 200, path
