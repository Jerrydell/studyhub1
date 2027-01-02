"""Practice questions for an exam that is close."""

import random

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app import learning
from app.ai_service import AIError, call_ai, parse_json
from app.extensions import db
from app.models import ExamDate, ExamMock, Note, Quiz, ReviewItem, Subject
from app.quiz_tools import questions_from_ai
from app.routes import main_bp

OPENS_DAYS_BEFORE = 3
MOCK_SIZE, WARMUP_SIZE = 10, 5


def days_left(exam):
    return (exam.exam_date.date() - learning.today()).days


def mock_open(exam):
    return 0 <= days_left(exam) <= OPENS_DAYS_BEFORE


def _draft(exam, size):
    """Missed questions first, then new ones from the AI, then published quizzes."""
    subject = exam.subject_name.strip().lower()
    questions = [dict(i.question) for i in ReviewItem.query.filter_by(user_id=current_user.id)
                 if i.question.get('subject', '').lower() == subject][:size // 3]
    notes = Note.query.join(Subject).filter(
        Subject.user_id == current_user.id, db.func.lower(Subject.name) == subject
    ).order_by(Note.updated_at.desc()).limit(5).all()
    material = '\n\n'.join(f'{n.title}\n{n.content[:900]}' for n in notes)
    problem, wanted = '', size - len(questions)
    try:
        reply = call_ai(
            f'Write {wanted} exam-style multiple-choice questions on {exam.subject_name} for an exam '
            f'that is {days_left(exam)} days away. Return only a JSON array. Each item: '
            '{"prompt": "...", "options": ["a", "b", "c", "d"], "correct": 0, "explanation": "..."}. '
            f'Topics the student listed: {(exam.notes or "none")[:500]}\n'
            f'{"Base them on these notes:" if material else ""}\n{material}', max_tokens=3000)
        questions += [{**q, 'subject': exam.subject_name, 'topic': f'{exam.subject_name} exam practice'}
                      for q in questions_from_ai(parse_json(reply, '[', ']'))[:wanted]]
    except AIError as error:
        problem = str(error)
    if len(questions) < size:
        extra = [{'prompt': q.prompt, 'options': q.options, 'correct': q.correct,
                  'explanation': q.explanation, 'subject': quiz.subject, 'topic': quiz.title}
                 for quiz in Quiz.query.filter(Quiz.is_published.is_(True),
                                               db.func.lower(Quiz.subject) == subject)
                 for q in quiz.questions]
        random.shuffle(extra)
        questions += extra[:size - len(questions)]
    return questions, problem


@main_bp.route('/exams/<int:exam_id>/mock', methods=['GET', 'POST'])
@login_required
def exam_mock(exam_id):
    exam = db.get_or_404(ExamDate, exam_id)
    if exam.user_id != current_user.id:
        abort(404)
    if not mock_open(exam):
        flash(f'Practice opens {OPENS_DAYS_BEFORE} days before the exam.', 'warning')
        return redirect(url_for('main.exams'))
    mock = ExamMock.query.filter_by(exam_id=exam.id).first()
    if mock is None:
        if request.method == 'POST':
            return redirect(url_for('main.exam_mock', exam_id=exam.id))
        questions, problem = _draft(exam, WARMUP_SIZE if days_left(exam) == 0 else MOCK_SIZE)
        if not questions:
            flash(problem or 'Could not draft questions. Please try again.', 'warning')
            return redirect(url_for('main.exams'))
        mock = ExamMock(exam_id=exam.id, questions=questions)
        db.session.add(mock)
        db.session.commit()

    # On the day itself a finished mock becomes a short warm-up, missed questions first
    warmup = days_left(exam) == 0 and mock.score is not None
    questions = mock.questions
    if warmup:
        pairs = sorted(zip(mock.questions, mock.answers), key=lambda p: p[1] == p[0]['correct'])
        questions = [q for q, _ in pairs][:WARMUP_SIZE]
    title = f'{exam.subject_name} {"warm-up" if warmup else "mock exam"}'

    if request.method == 'POST' and (warmup or mock.score is None):
        answers = [request.form.get(f'q{i}', type=int) for i in range(len(questions))]
        score = sum(a == q['correct'] for a, q in zip(answers, questions))
        if not warmup:
            mock.answers, mock.score = answers, score
        learning.record(current_user.id, 'quiz', list(zip(questions, answers)))
        db.session.commit()
    elif mock.score is not None and not warmup:
        answers, score = mock.answers, mock.score
    else:
        return render_template('coach/test.html', title=title, questions=questions)
    return render_template('coach/result.html', title=title, questions=questions, answers=answers,
                           score=score, streak=learning.streak(current_user.id))
