import json

import pytest

from app.extensions import db
from app.models import Notification, Quiz, QuizAttempt, Resource, StudyGroup, User


@pytest.fixture
def people(app, make_user):
    clients = {name: make_user(name) for name in ('boss', 'member', 'outsider')}
    with app.app_context():
        User.query.filter_by(username='boss').one().role = 'owner'
        db.session.commit()
    return clients


QUIZ = {'title': 'Cells', 'subject': 'Biology', 'count': '1', 'q0-prompt': 'Powerhouse of the cell?',
        'q0-option0': 'Nucleus', 'q0-option1': 'Mitochondrion', 'q0-option2': 'Wall',
        'q0-option3': 'Vacuole', 'q0-correct': '1', 'q0-explanation': 'It releases energy.'}


def make_quiz(app, client, **extra):
    client.post('/admin/quizzes/new', data={**QUIZ, **extra})
    with app.app_context():
        return Quiz.query.one().id


def test_draft_quiz_is_hidden(app, people):
    quiz = make_quiz(app, people['boss'])
    assert people['member'].get(f'/quizzes/{quiz}').status_code == 404
    assert people['member'].get('/admin/quizzes').status_code == 404


def test_taking_a_quiz_scores_it_without_leaking_answers(app, people):
    quiz = make_quiz(app, people['boss'], is_published='1')
    member = people['member']
    assert b'It releases energy' not in member.get(f'/quizzes/{quiz}').data
    with app.app_context():
        question = db.session.get(Quiz, quiz).questions[0].id
    page = member.post(f'/quizzes/{quiz}', data={f'q{question}': '1'}).get_data(as_text=True)
    assert '1 out of 1' in page and 'It releases energy' in page
    member.post(f'/quizzes/{quiz}', data={f'q{question}': '0'})
    assert 'best 100%' in member.get('/quizzes').get_data(as_text=True)
    overview = people['boss'].get('/admin').get_data(as_text=True)
    assert 'avg 50%' in overview and '2 in the last 14 days' in overview


def test_incomplete_questions_are_not_saved(app, people):
    response = people['boss'].post('/admin/quizzes/new', data={**QUIZ, 'q0-option2': ''})
    assert b'Powerhouse' in response.data  # typed work is kept
    with app.app_context():
        assert Quiz.query.count() == 0


def test_editing_and_deleting(app, people):
    quiz = make_quiz(app, people['boss'], is_published='1')
    boss = people['boss']
    boss.post(f'/admin/quizzes/{quiz}', data={**QUIZ, 'title': 'Cells 2'})
    assert b'Cells 2' in boss.get('/admin/quizzes').data
    boss.post(f'/admin/quizzes/{quiz}/delete')
    with app.app_context():
        assert Quiz.query.count() == 0 and QuizAttempt.query.count() == 0


def test_ai_drafts_are_not_saved_or_published(app, people, monkeypatch):
    reply = json.dumps([{'prompt': 'Q?', 'options': ['a', 'b', 'c', 'd'], 'correct': 2},
                        {'prompt': 'broken', 'options': ['a']}])
    monkeypatch.setattr('app.routes.admin.call_ai', lambda *a, **k: reply)
    boss = people['boss']
    page = boss.post('/admin/quizzes/draft', data={'topic': 'Cells', 'subject': 'Biology'}).data
    assert b'Q?' in page and b'broken' not in page
    boss.post('/admin/sources/draft', data={'topic': 'Cells', 'subject': 'Biology'})
    with app.app_context():
        assert Quiz.query.count() == 0 and Resource.query.count() == 0


def test_source_sent_to_a_group(app, people):
    boss, member = people['boss'], people['member']
    member.post('/groups/create', data={'name': 'Crew'})
    boss.post('/admin/sources/new', data={'title': 'Team guide', 'subject': 'Biology', 'body': 'x',
                                          'url': '', 'is_published': '1'})
    with app.app_context():
        source, group = Resource.query.one().id, StudyGroup.query.one().id
    boss.post(f'/admin/sources/{source}/send', data={'group': [group]})
    assert b'Team guide' in member.get(f'/groups/{group}').data
    assert people['outsider'].get(f'/groups/{group}').status_code in (302, 403)
    with app.app_context():
        assert Notification.query.filter_by(icon='📚').count() == 1
    assert b'Sent' in boss.get(f'/admin/sources/{source}/send').data
    boss.post(f'/admin/sources/{source}/delete')
    assert member.get(f'/groups/{group}').status_code == 200


def test_new_pages_render(app, people):
    for path in ['/admin', '/admin/quizzes', '/admin/quizzes/new', '/admin/sources/new', '/quizzes']:
        assert people['boss'].get(path).status_code == 200, path
