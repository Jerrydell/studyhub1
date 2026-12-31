"""Student-hosted quiz competitions."""

from datetime import timedelta

from flask import abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

from app.ai_service import AIError, call_ai, parse_json
from app.extensions import db
from app.models import Competition, CompetitionEntry, utcnow
from app.quiz_tools import MAX_QUESTIONS, clean_question, questions_from_ai, questions_from_form
from app.routes import main_bp
from app.security import rate_limit

DURATIONS = {'1': '1 hour', '6': '6 hours', '24': '1 day', '72': '3 days', '168': '1 week'}


def _form(data, questions):
    return render_template('compete/new.html', data=data, questions=questions, durations=DURATIONS)


@main_bp.route('/compete')
@login_required
def competitions():
    hosted = Competition.query.filter_by(host_id=current_user.id).order_by(Competition.id.desc()).limit(20).all()
    joined = Competition.query.join(CompetitionEntry).filter(
        CompetitionEntry.user_id == current_user.id, CompetitionEntry.removed.is_(False)
    ).order_by(Competition.id.desc()).limit(20).all()
    return render_template('compete/index.html', hosted=hosted, joined=joined)


@main_bp.route('/compete/new', methods=['GET', 'POST'])
@login_required
@rate_limit('host', 20, 3600, by='user', form=True)
def host_quiz():
    if request.method == 'GET':
        return _form({'title': '', 'hours': '24'}, [])
    data = {'title': request.form.get('title', '').strip(), 'hours': request.form.get('hours', '')}
    questions, complete = questions_from_form(request.form)
    if not 2 <= len(data['title']) <= 200 or data['hours'] not in DURATIONS:
        flash('Add a title and choose how long the competition stays open.', 'danger')
    elif not complete:
        flash('Every question needs its text and all four answers.', 'danger')
    elif not 1 <= len(questions) <= MAX_QUESTIONS:
        flash(f'Add between 1 and {MAX_QUESTIONS} questions.', 'danger')
    else:
        competition = Competition(
            host_id=current_user.id, title=data['title'],
            questions=[clean_question(**q) for q in questions],
            closes_at=utcnow() + timedelta(hours=int(data['hours'])))
        db.session.add(competition)
        db.session.commit()
        flash('Your competition is ready. Share the code or link.', 'success')
        return redirect(url_for('main.competition', code=competition.code))
    return _form(data, questions)


@main_bp.route('/compete/draft', methods=['POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user', form=True)
def competition_draft():
    topic = request.form.get('topic', '').strip()[:200]
    count = min(max(request.form.get('number', 5, type=int), 1), 10)
    if len(topic) < 2:
        flash('Enter a topic for the draft.', 'danger')
        return redirect(url_for('main.host_quiz'))
    prompt = (f'Write {count} multiple-choice questions about "{topic}". Return only a JSON array. '
              'Each item: {"prompt": "...", "options": ["a", "b", "c", "d"], "correct": 0, '
              '"explanation": "..."} where "correct" is the index of the right option.')
    try:
        questions = questions_from_ai(parse_json(call_ai(prompt, max_tokens=2500), '[', ']'))
    except AIError as error:
        flash(str(error), 'danger')
        return redirect(url_for('main.host_quiz'))
    if not questions:
        flash('The AI did not return usable questions. Please try again.', 'danger')
        return redirect(url_for('main.host_quiz'))
    flash('Draft ready. Check every answer before you share it.', 'success')
    return _form({'title': topic, 'hours': '24'}, questions)


@main_bp.route('/compete/join', methods=['POST'])
@login_required
@rate_limit('join-quiz', 20, 600)
def join_competition():
    code = ''.join(request.form.get('code', '').split()).upper()
    if not Competition.query.filter_by(code=code).first():
        flash('No competition has that code. Check it and try again.', 'warning')
        return redirect(url_for('main.competitions'))
    return redirect(url_for('main.competition', code=code))


@main_bp.route('/c/<code>')
def competition(code):
    """The invite link."""
    if not current_user.is_authenticated:
        # Come back here after logging in or signing up
        session['after_login'] = url_for('main.competition', code=code[:6])
        flash('Log in or create an account to join the quiz.', 'info')
        return redirect(url_for('auth.login'))
    item = Competition.query.filter_by(code=code.upper()).first_or_404()
    entries = [e for e in item.entries if not e.removed]
    board = sorted((e for e in entries if e.finished_at),
                   key=lambda e: (-e.score, e.seconds, e.id))
    mine = next((e for e in item.entries if e.user_id == current_user.id), None)
    is_host = item.host_id == current_user.id
    return render_template('compete/view.html', item=item, board=board, mine=mine, is_host=is_host,
                           playing=len(entries) - len(board))


@main_bp.route('/c/<code>/play', methods=['GET', 'POST'])
@login_required
def play_competition(code):
    item = Competition.query.filter_by(code=code.upper()).first_or_404()
    back = redirect(url_for('main.competition', code=item.code))
    if item.host_id == current_user.id:
        flash('Hosts know the answers, so they cannot compete.', 'warning')
        return back
    entry = CompetitionEntry.query.filter_by(competition_id=item.id, user_id=current_user.id).first()
    if entry and (entry.removed or entry.finished_at):
        return back
    if not item.is_open:
        flash('This competition has closed.', 'warning')
        return back
    if entry is None:
        if request.method == 'POST':
            return back
        entry = CompetitionEntry(competition_id=item.id, user_id=current_user.id)
        db.session.add(entry)
        db.session.commit()
    if request.method == 'GET':
        return render_template('compete/play.html', item=item)
    answers = [request.form.get(f'q{i}', type=int) for i in range(len(item.questions))]
    entry.answers = answers
    entry.score = sum(a == q['correct'] for a, q in zip(answers, item.questions))
    entry.finished_at = utcnow()
    db.session.commit()
    flash(f'You scored {entry.score} out of {len(item.questions)}.', 'success')
    return back


def _manage(code):
    item = Competition.query.filter_by(code=code.upper()).first_or_404()
    if item.host_id != current_user.id and not current_user.is_admin:
        abort(403)
    return item


@main_bp.route('/c/<code>/end', methods=['POST'])
@login_required
def end_competition(code):
    item = _manage(code)
    if item.is_open:
        item.closes_at = utcnow()
        db.session.commit()
    return redirect(url_for('main.competition', code=item.code))


@main_bp.route('/c/<code>/delete', methods=['POST'])
@login_required
def delete_competition(code):
    item = _manage(code)
    if item.host_id != current_user.id:
        from app.admin_tools import record
        record(f'Deleted competition: {item.title}')
    db.session.delete(item)
    db.session.commit()
    flash('Competition deleted.', 'success')
    return redirect(url_for('main.competitions'))


@main_bp.route('/c/<code>/remove/<int:entry_id>', methods=['POST'])
@login_required
def remove_player(code, entry_id):
    item = _manage(code)
    entry = db.get_or_404(CompetitionEntry, entry_id)
    if entry.competition_id != item.id:
        abort(404)
    entry.removed = True  # kept, so the player cannot simply start again
    db.session.commit()
    return redirect(url_for('main.competition', code=item.code))
