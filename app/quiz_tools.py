"""Reading quiz questions from the editor form and from AI replies."""

MAX_QUESTIONS = 30


def clean_question(prompt, options, correct, explanation=''):
    """A tidy question dict, or None if it is incomplete."""
    prompt = str(prompt or '').strip()[:500]
    options = [str(o).strip()[:200] for o in options] if isinstance(options, list) else []
    if not prompt or len(options) != 4 or not all(options) or correct not in (0, 1, 2, 3):
        return None
    return {'prompt': prompt, 'options': options, 'correct': correct,
            'explanation': str(explanation or '').strip()[:500]}


def questions_from_form(form):
    """Return (questions as typed, True if every non-empty one is complete)."""
    typed, complete = [], True
    for i in range(form.get('count', 0, type=int)):
        if i >= 100:
            break
        item = {'prompt': form.get(f'q{i}-prompt', '').strip(),
                'options': [form.get(f'q{i}-option{n}', '').strip() for n in range(4)],
                'correct': form.get(f'q{i}-correct', 0, type=int),
                'explanation': form.get(f'q{i}-explanation', '').strip()}
        if not item['prompt'] and not any(item['options']):
            continue
        typed.append(item)
        complete = complete and clean_question(**item) is not None
    return typed, complete


def questions_from_ai(data):
    if not isinstance(data, list):
        return []
    cleaned = (clean_question(q.get('prompt'), q.get('options'), q.get('correct'), q.get('explanation'))
               for q in data if isinstance(q, dict))
    return [q for q in cleaned if q][:MAX_QUESTIONS]
