"""Taking published quizzes."""

from flask import abort, render_template, request
from flask_login import current_user, login_required

from app import learning
from app.extensions import db
from app.models import Quiz, QuizAttempt
from app.routes import main_bp


@main_bp.route('/quizzes')
@login_required
def quizzes():
    published = Quiz.query.filter(Quiz.is_published.is_(True)).order_by(Quiz.updated_at.desc()).all()
    attempts = QuizAttempt.query.filter_by(user_id=current_user.id).order_by(QuizAttempt.id.desc()).all()
    best = {}
    for a in attempts:
        percent = round(a.score * 100 / a.total)
        best[a.quiz_id] = max(percent, best.get(a.quiz_id, 0))
    return render_template('quizzes/index.html', quizzes=published, best=best, recent=attempts[:5])


@main_bp.route('/quizzes/<int:quiz_id>', methods=['GET', 'POST'])
@login_required
def take_quiz(quiz_id):
    quiz = db.get_or_404(Quiz, quiz_id)
    # Admins may preview a draft, but only published quizzes record scores
    if not quiz.is_published and not (current_user.is_admin and request.method == 'GET'):
        abort(404)
    if request.method == 'GET':
        return render_template('quizzes/take.html', quiz=quiz)
    answers = [request.form.get(f'q{q.id}', type=int) for q in quiz.questions]
    score = sum(answer == q.correct for q, answer in zip(quiz.questions, answers))
    learning.record(current_user.id, 'quiz', [
        ({'prompt': q.prompt, 'options': q.options, 'correct': q.correct,
          'explanation': q.explanation, 'subject': quiz.subject, 'topic': quiz.title}, answer)
        for q, answer in zip(quiz.questions, answers)])
    db.session.add(QuizAttempt(quiz_id=quiz.id, user_id=current_user.id,
                               score=score, total=len(quiz.questions)))
    db.session.commit()
    return render_template('quizzes/result.html', quiz=quiz, score=score,
                           results=list(zip(quiz.questions, answers)))
