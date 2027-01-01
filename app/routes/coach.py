"""The coach: daily test, mistake review and lessons."""

import hashlib
import random

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app import learning
from app.ai_service import AIError, call_ai, parse_json
from app.extensions import db
from app.models import DailyTest, Lesson, Note, NoteQuestions, Quiz, ReviewItem, Subject
from app.quiz_tools import questions_from_ai
from app.routes import main_bp
from app.security import rate_limit

TEST_SIZE = 5
JSON_SHAPE = ('a JSON array. Each item: {"prompt": "...", "options": ["a", "b", "c", "d"], '
              '"correct": 0, "explanation": "..."} where "correct" is the index of the right option')


def _answers(questions):
    return [request.form.get(f'q{i}', type=int) for i in range(len(questions))]


@main_bp.route('/coach')
@login_required
def coach():
    topics = learning.topics(current_user.id)
    return render_template(
        'coach/index.html', plan=learning.plan(current_user), topics=topics,
        streak=learning.streak(current_user.id), progress=learning.progress(current_user.id),
        mistakes=ReviewItem.query.filter_by(user_id=current_user.id).count(),
        lessons=Lesson.query.filter_by(user_id=current_user.id).order_by(Lesson.id.desc()).limit(8).all(),
        topic=request.args.get('topic', '')[:200], subject=request.args.get('subject', '')[:100])


# ---------- daily test

def _note_bank(note):
    """Saved questions for this note, if they still match what it says."""
    digest = hashlib.sha256(note.content.encode()).hexdigest()
    bank = NoteQuestions.query.filter_by(note_id=note.id).first()
    return digest, bank, (bank.questions if bank and bank.content_hash == digest else None)


def _from_notes(wanted):
    """Questions from recently edited notes, calling the AI for at most one new note."""
    notes = Note.query.join(Subject).filter(Subject.user_id == current_user.id).order_by(
        Note.updated_at.desc()).limit(5).all()
    pool, asked, problem = [], False, ''
    for note in notes:
        digest, bank, questions = _note_bank(note)
        if questions is None and not asked and len(note.content) >= 40:
            asked = True
            try:
                reply = call_ai(
                    f'Write 10 multiple-choice questions that test this study note. Use only facts in '
                    f'it. Return only {JSON_SHAPE}.\n\nTitle: {note.title}\n{note.content[:3500]}',
                    max_tokens=2500)
                questions = questions_from_ai(parse_json(reply, '[', ']'))[:10]
            except AIError as error:
                problem = str(error)
            if questions:
                if bank is None:
                    bank = NoteQuestions(note_id=note.id)
                    db.session.add(bank)
                bank.content_hash, bank.questions = digest, questions
                db.session.commit()
        pool += [{**q, 'subject': note.subject.name, 'topic': note.title} for q in questions or []]
    random.shuffle(pool)
    return pool[:wanted], problem


def _from_quizzes(wanted, used):
    mine = {s.name.lower() for s in current_user.subjects}
    quizzes = Quiz.query.filter(Quiz.is_published.is_(True)).all()
    pool = [{'prompt': q.prompt, 'options': q.options, 'correct': q.correct,
             'explanation': q.explanation, 'subject': quiz.subject, 'topic': quiz.title,
             'mine': quiz.subject.lower() in mine}
            for quiz in quizzes for q in quiz.questions if q.prompt not in used]
    random.shuffle(pool)
    pool.sort(key=lambda q: not q.pop('mine'))
    return pool[:wanted]


def build_daily_test():
    questions = [item.question for item in learning.due_reviews(current_user.id).limit(2)]
    fresh, problem = _from_notes(TEST_SIZE - len(questions))
    used = {q['prompt'] for q in questions}
    questions += [q for q in fresh if q['prompt'] not in used]
    if len(questions) < TEST_SIZE:
        questions += _from_quizzes(TEST_SIZE - len(questions), {q['prompt'] for q in questions})
    return questions, problem


@main_bp.route('/today', methods=['GET', 'POST'])
@login_required
def daily_test():
    test = DailyTest.query.filter_by(user_id=current_user.id, day=learning.today()).first()
    if test is None:
        if request.method == 'POST':
            return redirect(url_for('main.daily_test'))
        questions, problem = build_daily_test()
        if not questions:
            flash(problem or 'Add a note of a few sentences and your first test will be made from it.',
                  'warning')
            return redirect(url_for('main.coach'))
        test = DailyTest(user_id=current_user.id, day=learning.today(), questions=questions)
        db.session.add(test)
        db.session.commit()
    if request.method == 'POST' and test.score is None:
        answers = _answers(test.questions)
        test.answers = answers
        test.score = sum(a == q['correct'] for a, q in zip(answers, test.questions))
        learning.record(current_user.id, 'daily', list(zip(test.questions, answers)))
        db.session.commit()
    if test.score is None:
        return render_template('coach/test.html', title='Today’s test', questions=test.questions)
    return render_template('coach/result.html', title='Today’s test', questions=test.questions,
                           answers=test.answers, score=test.score,
                           streak=learning.streak(current_user.id))


# ---------- mistake bank

@main_bp.route('/review', methods=['GET', 'POST'])
@login_required
def review():
    if request.method == 'POST':
        ids = request.form.getlist('item', type=int)[:TEST_SIZE]
        items = [i for i in (db.session.get(ReviewItem, x) for x in ids)
                 if i is not None and i.user_id == current_user.id]
        questions = [dict(i.question) for i in items]
        answers = _answers(questions)
        learning.record(current_user.id, 'daily', list(zip(questions, answers)))
        db.session.commit()
        score = sum(a == q['correct'] for a, q in zip(answers, questions))
        return render_template('coach/result.html', title='Mistake review', questions=questions,
                               answers=answers, score=score, streak=learning.streak(current_user.id))
    items = learning.due_reviews(current_user.id).limit(TEST_SIZE).all()
    if not items:
        flash('No missed questions are due today. 🎉', 'success')
        return redirect(url_for('main.coach'))
    return render_template('coach/test.html', title='Mistake review',
                           questions=[i.question for i in items], items=items)


# ---------- lessons

@main_bp.route('/lessons', methods=['POST'])
@login_required
@rate_limit('ai', 20, 3600, by='user', form=True)
def make_lesson():
    topic = ' '.join(request.form.get('topic', '').split())[:200]
    subject = ' '.join(request.form.get('subject', '').split())[:100] or 'General'
    if len(topic) < 2:
        flash('Enter the topic you want to learn.', 'warning')
        return redirect(url_for('main.coach'))
    saved = Lesson.query.filter(Lesson.user_id == current_user.id,
                                db.func.lower(Lesson.topic) == topic.lower()).first()
    if saved:
        return redirect(url_for('main.lesson', lesson_id=saved.id))
    try:
        reply = call_ai(
            f'Teach "{topic}" ({subject}) as a short lesson with the headings: The idea, An analogy, '
            f'Worked example, Common mistake. Then write a line containing only ===CHECK=== followed '
            f'by 3 questions on the lesson as {JSON_SHAPE}.', max_tokens=2500)
    except AIError as error:
        flash(str(error), 'danger')
        return redirect(url_for('main.coach'))
    body, _, check = reply.partition('===CHECK===')
    lesson_item = Lesson(user_id=current_user.id, subject=subject, topic=topic, body=body.strip(),
                         questions=questions_from_ai(parse_json(check, '[', ']'))[:3])
    db.session.add(lesson_item)
    db.session.commit()
    return redirect(url_for('main.lesson', lesson_id=lesson_item.id))


@main_bp.route('/lessons/<int:lesson_id>', methods=['GET', 'POST'])
@login_required
def lesson(lesson_id):
    item = db.get_or_404(Lesson, lesson_id)
    if item.user_id != current_user.id:
        abort(404)
    questions = [{**q, 'subject': item.subject, 'topic': item.topic} for q in item.questions]
    if request.method == 'POST' and questions:
        answers = _answers(questions)
        learning.record(current_user.id, 'lesson', list(zip(questions, answers)))
        db.session.commit()
        score = sum(a == q['correct'] for a, q in zip(answers, questions))
        return render_template('coach/result.html', title=item.topic, questions=questions,
                               answers=answers, score=score, streak=learning.streak(current_user.id))
    return render_template('coach/lesson.html', lesson=item, questions=questions)
