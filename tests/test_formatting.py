from app.plain_text import plain_text


def test_plain_text_removes_markdown_but_keeps_words():
    source = ('## Plan\n**Goal:** read *one* note\n\n| Day | Focus |\n|---|---|\n'
              '| Monday | Maths<br>Algebra |\n\n- item\n2 * 3 * 4 and snake_case_name')
    assert plain_text(source) == ('Plan\nGoal: read one note\n\nDay - Focus\n'
                                  'Monday - Maths Algebra\n\n• item\n2 * 3 * 4 and snake_case_name')


def test_generated_note_keeps_its_structure(shared, monkeypatch):
    monkeypatch.setattr('app.routes.ai.call_ai', lambda *a, **k: '## Heading\n\n- point')
    page = shared['alice'].post('/notes/generate', data={'topic': 'Cells'}).get_data(as_text=True)
    assert '## Heading' in page
