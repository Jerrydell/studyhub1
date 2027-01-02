import io
import json
from datetime import timedelta

import pytest

from app import ai_service, learning
from app.ai_service import parse_json
from app.extensions import db
from app.models import (
    AnswerLog, DailyTest, Lesson, Note, PageExplanation, PaperImage, PastPaper, ReviewItem, Subject
)

QUESTIONS = [{'prompt': f'Question {i}?', 'options': ['a', 'b', 'c', 'd'], 'correct': 1,
              'explanation': 'why'} for i in range(10)]
NOTE = 'Osmosis is the movement of water across a partially permeable membrane.'


class Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@pytest.fixture
def ai(monkeypatch):
    """Stands in for OpenRouter and records what was sent."""
    monkeypatch.setenv('OPENROUTER_API_KEY', 'sk-test')
    state = {'reply': json.dumps(QUESTIONS), 'sent': []}

    def fake(request, timeout):
        state['sent'].append(json.loads(request.data))
        return Reply(json.dumps({'choices': [{'message': {'content': state['reply']}}]}).encode())

    monkeypatch.setattr(ai_service.urllib.request, 'urlopen', fake)
    return state


def with_note(app, client, title='Osmosis', content=NOTE):
    client.post('/subject/new', data={'name': 'Biology', 'color': '#000000'})
    with app.app_context():
        subject = Subject.query.order_by(Subject.id.desc()).first().id
    client.post(f'/subject/{subject}/note/new', data={'title': title, 'content': content})
    with app.app_context():
        return Note.query.order_by(Note.id.desc()).first().id


def answer(count, value):
    return {f'q{i}': value for i in range(count)}


def test_daily_test_is_made_once_and_saved(app, make_user, ai):
    alice = make_user('alice')
    with_note(app, alice)
    assert alice.get('/today').status_code == 200
    alice.get('/today')
    assert len(ai['sent']) == 1
    with app.app_context():
        assert len(DailyTest.query.one().questions) == 5
    page = alice.post('/today', data=answer(5, '0')).get_data(as_text=True)
    assert '0 out of 5' in page
    alice.post('/today', data=answer(5, '1'))  # one attempt a day
    with app.app_context():
        assert DailyTest.query.one().score == 0
        assert AnswerLog.query.count() == 5 and ReviewItem.query.count() == 5


def test_next_day_reuses_the_saved_questions(app, make_user, ai, monkeypatch):
    alice = make_user('alice')
    with_note(app, alice)
    alice.get('/today')
    tomorrow = learning.today() + timedelta(days=1)
    monkeypatch.setattr('app.learning.today', lambda: tomorrow)
    alice.get('/today')
    assert len(ai['sent']) == 1


def test_no_notes_means_no_test_and_no_ai(app, make_user, ai):
    alice = make_user('alice')
    response = alice.get('/today', follow_redirects=True)
    assert b'Add a note' in response.data and not ai['sent']


def test_strengths_and_mistake_bank(app, make_user, monkeypatch):
    make_user('alice')
    question = {**QUESTIONS[0], 'subject': 'Biology', 'topic': 'Cells'}
    with app.app_context():
        learning.record(1, 'quiz', [(question, 0)])
        db.session.commit()
        assert learning.topics(1)[0]['level'] == 'weak' and learning.streak(1) == 1
        day = learning.today()
        for gap in (1, 4, 11):  # due after 1, then 3, then 7 more days
            monkeypatch.setattr('app.learning.today', lambda g=gap: day + timedelta(days=g))
            assert learning.due_reviews(1).count() == 1
            learning.record(1, 'daily', [(question, 1)])
            db.session.commit()
        assert ReviewItem.query.count() == 0


def test_lesson_is_cached_and_private(app, make_user, ai):
    alice, bobby = make_user('alice'), make_user('bobby')
    ai['reply'] = '## The idea\nWater moves.\n===CHECK===\n' + json.dumps(QUESTIONS[:3])
    first = alice.post('/lessons', data={'topic': 'Osmosis', 'subject': 'Biology'})
    again = alice.post('/lessons', data={'topic': 'osmosis'})
    assert first.headers['Location'] == again.headers['Location'] and len(ai['sent']) == 1
    assert bobby.get(first.headers['Location']).status_code == 404
    page = alice.post(first.headers['Location'], data=answer(3, '1')).get_data(as_text=True)
    assert '3 out of 3' in page


def test_tutor_uses_only_pages_the_student_may_see(app, make_user, ai):
    alice, bobby = make_user('alice'), make_user('bobby')
    note = with_note(app, alice, content='SECRET-WORDS about water and membranes in cells.')
    ai['reply'] = 'Here is help'
    for client in (bobby, alice):
        client.post('/tutor/ask', json={'message': 'explain', 'page': f'/note/{note}'})
    prompts = [s['messages'][1]['content'] for s in ai['sent']]
    assert 'SECRET-WORDS' not in prompts[0] and 'SECRET-WORDS' in prompts[1]


def test_tutor_is_off_during_a_competition(app, make_user, ai):
    host, player = make_user('host'), make_user('player')
    host.post('/compete/new', data={'title': 'Race', 'hours': '1', 'count': '1', 'q0-prompt': 'Q?',
                                    'q0-option0': 'a', 'q0-option1': 'b', 'q0-option2': 'c',
                                    'q0-option3': 'd', 'q0-correct': '0'})
    from app.models import Competition
    with app.app_context():
        code = Competition.query.one().code
    assert b'id="tutor-form"' not in player.get(f'/c/{code}/play').data
    reply = player.post('/tutor/ask', json={'message': 'answer?'}).get_json()['reply']
    assert 'resting' in reply and not ai['sent']


def test_site_wide_and_personal_limits(app, make_user, ai):
    alice = make_user('alice')
    from app.settings_store import set_setting
    with app.app_context():
        set_setting('ai_daily_limit', '1')
        db.session.commit()
    assert alice.post('/tutor/ask', json={'message': 'hi'}).status_code == 200
    assert alice.post('/tutor/ask', json={'message': 'hi'}).status_code == 503
    with app.app_context():
        set_setting('ai_daily_limit', '50')
        set_setting('ai_global_limit', '1')
        db.session.commit()
    error = make_user('bobby').post('/tutor/ask', json={'message': 'hi'}).get_json()['error']
    assert 'free AI allowance' in error and len(ai['sent']) == 1


def test_explaining_a_past_page_sends_the_image_once(app, make_user, ai):
    alice = make_user('alice')
    with app.app_context():
        paper = PastPaper(title='P', subject='Maths', exam_type='Mock', year=2024, is_published=True)
        paper.pages.append(PaperImage(public_id='x', position=1,
                                      url='https://res.cloudinary.com/c/image/upload/v1/x.png'))
        db.session.add(paper)
        db.session.commit()
        image = paper.pages[0].id
    ai['reply'] = 'Step one'
    for _ in range(2):
        response = alice.post(f'/past-questions/page/{image}/explain', json={'question': '3'})
        assert response.get_json()['reply'] == 'Step one'
    content = ai['sent'][0]['messages'][1]['content']
    assert content[1]['image_url']['url'].startswith('https://res.cloudinary.com/c/image/upload/f_auto')
    assert len(ai['sent']) == 1
    with app.app_context():
        assert PageExplanation.query.count() == 1


def test_latex_in_ai_json_survives():
    parsed = parse_json(r'[{"p": "\frac{1}{2} \times \theta \(x\) \rightarrow \n next"}]', '[', ']')
    assert parsed[0]['p'] == '\\frac{1}{2} \\times \\theta \\(x\\) \\rightarrow \n next'


def test_pages_and_install_files(app, make_user):
    alice = make_user('alice')
    for path in ['/coach', '/dashboard', '/sw.js', '/static/manifest.webmanifest',
                 '/static/icons/icon-192.png']:
        assert alice.get(path).status_code == 200, path
    assert alice.get('/review').status_code == 302
    assert b'id="tutor-form"' in alice.get('/dashboard').data


def test_tutor_chats_are_saved_private_and_limited(app, make_user, ai):
    alice, bobby = make_user('alice'), make_user('bobby')
    ai['reply'] = 'Sure'
    first = alice.post('/tutor/ask', json={'message': 'first question'}).get_json()['chat_id']
    alice.post('/tutor/ask', json={'message': 'second', 'chat_id': first})
    assert 'first question' in ai['sent'][-1]['messages'][1]['content']
    assert len(alice.get(f'/tutor/chats/{first}').get_json()['messages']) == 4
    assert bobby.get(f'/tutor/chats/{first}').status_code == 404
    assert bobby.post(f'/tutor/chats/{first}/delete').status_code == 404
    for i in range(11):
        alice.post('/tutor/ask', json={'message': f'chat {i}'})
    assert len(alice.get('/tutor/chats').get_json()['chats']) == 10
    newest = alice.get('/tutor/chats').get_json()['chats'][0]['id']
    assert alice.post(f'/tutor/chats/{newest}/delete').status_code == 200


def add_exam(app, client, days):
    from app.models import ExamDate
    when = learning.today() + timedelta(days=days)
    client.post('/exams/add', data={'subject_name': 'Biology', 'exam_date': f'{when}T09:00'})
    with app.app_context():
        return ExamDate.query.order_by(ExamDate.id.desc()).first().id


def test_exam_mock_opens_near_the_date(app, make_user, ai):
    alice, bobby = make_user('alice'), make_user('bobby')
    far, near = add_exam(app, alice, 10), add_exam(app, alice, 2)
    assert alice.get(f'/exams/{far}/mock').status_code == 302
    assert bobby.get(f'/exams/{near}/mock').status_code == 404
    assert alice.get(f'/exams/{near}/mock').status_code == 200
    alice.get(f'/exams/{near}/mock')
    assert len(ai['sent']) == 1
    page = alice.post(f'/exams/{near}/mock', data=answer(10, '1')).get_data(as_text=True)
    assert '10 out of 10' in page
    assert b'Practise exam questions' in alice.get('/exams').data


def test_exam_day_warm_up_uses_missed_questions_without_new_ai(app, make_user, ai, monkeypatch):
    alice = make_user('alice')
    exam = add_exam(app, alice, 1)
    alice.get(f'/exams/{exam}/mock')
    alice.post(f'/exams/{exam}/mock', data={**answer(10, '1'), 'q7': '0'})
    day = learning.today() + timedelta(days=1)
    monkeypatch.setattr('app.learning.today', lambda: day)
    page = alice.get(f'/exams/{exam}/mock').get_data(as_text=True)
    assert 'warm-up' in page and page.index('Question 7?') < page.index('Question 0?')
    assert len(ai['sent']) == 1


def test_podcast_parts_and_cached_script(app, make_user, ai):
    alice, bobby = make_user('alice'), make_user('bobby')
    note = with_note(app, alice, content='## Water\nOsmosis moves water.\n\n## Cells\nCells have membranes.')
    page = alice.get(f'/note/{note}/podcast').get_data(as_text=True)
    assert '1. Water' in page and '2. Cells' in page and not ai['sent']
    assert bobby.get(f'/note/{note}/podcast').status_code == 403
    ai['reply'] = 'Hello listener.'
    for _ in range(2):
        response = alice.post(f'/note/{note}/podcast/script', json={'part': 1})
        assert response.get_json() == {'script': 'Hello listener.'}
    assert len(ai['sent']) == 1
    assert alice.post(f'/note/{note}/podcast/script', json={'part': 9}).status_code == 400


def test_sign_in_pages_show_the_illustration(app):
    for path in ('/auth/login', '/auth/register'):
        page = app.test_client().get(path).get_data(as_text=True)
        assert 'class="auth-art"' in page and 'name="csrf_token"' in page or 'class="auth-art"' in page
