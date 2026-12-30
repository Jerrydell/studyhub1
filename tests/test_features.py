import json

import pytest

from app import ai_service
from app.extensions import db
from app.models import Note, SharedNote


def count(app, model):
    with app.app_context():
        return db.session.query(model).count()


def test_group_member_reads_shared_note(shared):
    response = shared['bobby'].get(f"/note/{shared['note_id']}")
    assert response.status_code == 200
    assert b'read only' in response.data
    assert b'Delete Note' not in response.data
    assert b'<b>never closed' not in response.data


def test_others_cannot_read_or_change(shared):
    note = f"/note/{shared['note_id']}"
    assert shared['carol'].get(note).status_code == 403
    assert shared['bobby'].post(f'{note}/delete').status_code == 403
    assert shared['bobby'].get(f'{note}/edit').status_code == 403
    assert shared['bobby'].get(f'{note}/export').status_code == 403


@pytest.mark.parametrize('path', ['/note/{note_id}/delete', '/subject/{subject_id}/delete'])
def test_deleting_shared_content(app, shared, path):
    shared['alice'].post(path.format(**shared))
    assert count(app, Note) == 0
    assert count(app, SharedNote) == 0
    assert shared['bobby'].get(f"/groups/{shared['group_id']}").status_code == 200


def test_leaving_group_withdraws_shares_and_access(app, shared):
    bobby = shared['bobby']
    bobby.post(f"/groups/{shared['group_id']}/leave")
    assert bobby.get(f"/note/{shared['note_id']}").status_code == 403


def test_only_sharer_can_unshare(app, shared):
    with app.app_context():
        share_id = SharedNote.query.one().id
    path = f"/groups/{shared['group_id']}/unshare/{share_id}"
    assert shared['bobby'].post(path).status_code == 403
    shared['alice'].post(path)
    assert count(app, SharedNote) == 0


@pytest.mark.parametrize('kind,magic', [('export', b'='), ('export/pdf', b'%PDF')])
def test_export_with_markup_characters(shared, kind, magic):
    response = shared['alice'].get(f"/note/{shared['note_id']}/{kind}")
    assert response.status_code == 200
    assert response.data.startswith(magic)


def test_pages_render(shared):
    for path in ['/', '/dashboard', '/subjects', '/statistics', '/exams', '/pomodoro',
                 '/notes/generate', '/groups', f"/groups/{shared['group_id']}",
                 '/leaderboard', '/profile', '/settings', '/notifications', '/search?q=Alg',
                 f"/note/{shared['note_id']}", f"/note/{shared['note_id']}/flashcards",
                 f"/note/{shared['note_id']}/mindmap"]:
        assert shared['alice'].get(path).status_code == 200, path


def test_all_templates_compile(app):
    for name in app.jinja_env.list_templates():
        app.jinja_env.get_template(name)


def test_ai_failure_is_an_error_not_content(shared, monkeypatch):
    monkeypatch.delenv('OPENROUTER_API_KEY', raising=False)
    alice, note = shared['alice'], shared['note_id']
    response = alice.post(f'/note/{note}/ai/summarize')
    assert response.status_code == 503
    assert response.get_json()['error']
    page = alice.post('/notes/generate', data={'topic': 'Cells'})
    assert page.status_code == 200
    assert b'Review and Save' not in page.data


def test_ai_output_is_validated(shared, monkeypatch):
    reply = json.dumps({'center': 'C', 'branches': [{'name': 'n', 'color': 'red" x', 'children': 5}]})
    monkeypatch.setattr('app.routes.ai.call_ai', lambda *a, **k: reply)
    data = shared['alice'].post(f"/note/{shared['note_id']}/mindmap/generate").get_json()
    assert data['mindmap']['branches'][0] == {'name': 'n', 'color': '#667eea', 'children': []}


def test_model_list_is_configurable(monkeypatch):
    monkeypatch.setenv('OPENROUTER_MODELS', 'a/b:free, c/d')
    assert ai_service.get_models() == ['a/b:free', 'c/d']
