"""Admin panel. Admins never see students' private notes here."""

from urllib.parse import urlsplit

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, or_

from app.admin_tools import admin_required, ai_daily_limit, record
from app.ai_service import AIError, call_ai, parse_json
from app.charts import daily_counts
from app.extensions import db
from app.models import (
    AdminAction, AppSetting, Note, Notification, Quiz, QuizAttempt, QuizQuestion, Resource,
    StudyGroup, User, group_members, group_resources
)
from app.quiz_tools import MAX_QUESTIONS, clean_question, questions_from_ai, questions_from_form
from app.routes import main_bp
from app.security import ai_requests_last_day, rate_limit


@main_bp.route('/admin')
@admin_required
def admin_home():
    top = db.session.query(
        Quiz.title, func.count(QuizAttempt.id),
        func.avg(QuizAttempt.score * 100.0 / QuizAttempt.total),
    ).join(QuizAttempt).group_by(Quiz.id, Quiz.title).order_by(func.count(QuizAttempt.id).desc()).limit(5).all()
    return render_template('admin/overview.html', stats={
        'Users': User.query.count(),
        'Notes': Note.query.count(),
        'Published sources': Resource.query.filter(Resource.is_published.is_(True)).count(),
        'Published quizzes': Quiz.query.filter(Quiz.is_published.is_(True)).count(),
        'Quiz attempts': QuizAttempt.query.count(),
        'AI requests (24 hours)': ai_requests_last_day(),
    }, charts=[
        ('New users', daily_counts(User.created_at)),
        ('Notes written', daily_counts(Note.created_at)),
        ('Quiz attempts', daily_counts(QuizAttempt.created_at)),
    ], top=top, drafts=(
        Resource.query.filter(Resource.is_published.is_(False)).count()
        + Quiz.query.filter(Quiz.is_published.is_(False)).count()
    ))


@main_bp.route('/admin/users')
@admin_required
def admin_users():
    q = request.args.get('q', '').strip()[:100]
    query = User.query
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(or_(func.lower(User.username).like(like),
                                 func.lower(User.email).like(like)))
    users = query.order_by(User.created_at.desc(), User.id.desc()).paginate(per_page=30, error_out=False)
    return render_template('admin/users.html', users=users, q=q)


def _manageable(user_id):
    """The account, if the signed-in admin may act on it."""
    user = db.get_or_404(User, user_id)
    if user.id == current_user.id or user.is_owner or (user.is_admin and not current_user.is_owner):
        abort(403)
    return user


@main_bp.route('/admin/users/<int:user_id>/suspend', methods=['POST'])
@admin_required
def admin_suspend(user_id):
    user = _manageable(user_id)
    user.is_suspended = request.form.get('suspend') == '1'
    verb = 'Suspended' if user.is_suspended else 'Restored'
    record(f'{verb} {user.email}')
    db.session.commit()
    flash(f'{verb} {user.username}.', 'success')
    return redirect(url_for('main.admin_users'))


@main_bp.route('/admin/users/<int:user_id>/role', methods=['POST'])
@admin_required
def admin_role(user_id):
    if not current_user.is_owner:
        abort(403)
    user = _manageable(user_id)
    role = request.form.get('role')
    if role not in ('student', 'admin'):
        abort(400)
    user.role = role
    record(f'Made {user.email} {"an admin" if role == "admin" else "a student"}')
    db.session.commit()
    flash(f'{user.username} is now {"an admin" if role == "admin" else "a student"}.', 'success')
    return redirect(url_for('main.admin_users'))


@main_bp.route('/admin/sources')
@admin_required
def admin_sources():
    resources = Resource.query.order_by(Resource.updated_at.desc()).all()
    return render_template('admin/sources.html', resources=resources)


def _source_problem(data):
    if not 2 <= len(data['title']) <= 200:
        return 'The title needs 2 to 200 characters.'
    if not 1 <= len(data['subject']) <= 100:
        return 'Enter a subject (up to 100 characters).'
    if len(data['url']) > 500 or len(data['body']) > 50000:
        return 'The link or text is too long.'
    if data['url']:
        parts = urlsplit(data['url'])
        if parts.scheme not in ('http', 'https') or not parts.netloc:
            return 'The link must start with http:// or https://'
    if not data['url'] and not data['body']:
        return 'Add a link, some text, or both.'
    return None


@main_bp.route('/admin/sources/new', methods=['GET', 'POST'], defaults={'resource_id': None})
@main_bp.route('/admin/sources/<int:resource_id>', methods=['GET', 'POST'])
@admin_required
def admin_source(resource_id):
    resource = db.get_or_404(Resource, resource_id) if resource_id else None
    data = {name: getattr(resource, name) if resource else ''
            for name in ('title', 'subject', 'url', 'body')}
    data['is_published'] = bool(resource and resource.is_published)

    if request.method == 'POST':
        data = {name: request.form.get(name, '').strip() for name in ('title', 'subject', 'url', 'body')}
        data['is_published'] = request.form.get('is_published') == '1'
        problem = _source_problem(data)
        if problem:
            flash(problem, 'danger')
        else:
            if resource is None:
                resource = Resource(created_by=current_user.id)
                db.session.add(resource)
            for name, value in data.items():
                setattr(resource, name, value)
            record(f'{"Published" if data["is_published"] else "Saved draft"} source: {data["title"]}')
            db.session.commit()
            flash('Source saved.', 'success')
            return redirect(url_for('main.admin_sources'))

    return render_template('admin/source_form.html', resource=resource, data=data)


@main_bp.route('/admin/sources/<int:resource_id>/delete', methods=['POST'])
@admin_required
def admin_source_delete(resource_id):
    resource = db.get_or_404(Resource, resource_id)
    record(f'Deleted source: {resource.title}')
    db.session.delete(resource)
    db.session.commit()
    flash('Source deleted.', 'success')
    return redirect(url_for('main.admin_sources'))


@main_bp.route('/admin/announcements', methods=['GET', 'POST'])
@admin_required
def admin_announcements():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        message = request.form.get('message', '').strip()
        if not 2 <= len(title) <= 100 or not 2 <= len(message) <= 300:
            flash('Add a title (up to 100 characters) and a message (up to 300).', 'danger')
        else:
            ids = db.session.scalars(db.select(User.id).where(User.is_suspended.is_(False))).all()
            db.session.add_all(Notification(user_id=i, title=title, message=message, icon='📣') for i in ids)
            record(f'Announcement to {len(ids)} users: {title}')
            db.session.commit()
            flash(f'Sent to {len(ids)} users.', 'success')
            return redirect(url_for('main.admin_announcements'))
    return render_template('admin/announcements.html')


@main_bp.route('/admin/settings', methods=['GET', 'POST'])
@admin_required
def admin_settings():
    if request.method == 'POST':
        limit = request.form.get('ai_daily_limit', type=int)
        if limit is None or not 1 <= limit <= 500:
            flash('Enter a number from 1 to 500.', 'danger')
        else:
            db.session.merge(AppSetting(key='ai_daily_limit', value=str(limit)))
            record(f'Set daily AI limit to {limit}')
            db.session.commit()
            flash('Settings saved.', 'success')
        return redirect(url_for('main.admin_settings'))
    return render_template('admin/settings.html', ai_limit=ai_daily_limit())


@main_bp.route('/admin/log')
@admin_required
def admin_log():
    actions = AdminAction.query.order_by(AdminAction.id.desc()).limit(100).all()
    return render_template('admin/log.html', actions=actions)


# ---------- AI drafting. Nothing is saved or published until an admin presses Save.

@main_bp.route('/admin/sources/draft', methods=['POST'])
@admin_required
@rate_limit('ai', 20, 3600, by='user', form=True)
def admin_source_draft():
    topic = request.form.get('topic', '').strip()[:200]
    subject = request.form.get('subject', '').strip()[:100]
    if len(topic) < 2 or not subject:
        flash('Enter a topic and a subject for the draft.', 'danger')
        return redirect(url_for('main.admin_source'))
    try:
        body = call_ai(f'Write a study note for students about "{topic}" ({subject}). Include a short '
                       'introduction, key ideas, an example and points to remember.', max_tokens=2000)
    except AIError as error:
        flash(str(error), 'danger')
        return redirect(url_for('main.admin_source'))
    flash('AI draft ready. Check the facts, then save.', 'success')
    return render_template('admin/source_form.html', resource=None, data={
        'title': topic, 'subject': subject, 'url': '', 'body': body, 'is_published': False})


@main_bp.route('/admin/sources/<int:resource_id>/send', methods=['GET', 'POST'])
@admin_required
def admin_source_send(resource_id):
    resource = db.get_or_404(Resource, resource_id)
    if not resource.is_published:
        flash('Publish the source before sending it to groups.', 'warning')
        return redirect(url_for('main.admin_source', resource_id=resource.id))
    sent = set(db.session.scalars(db.select(group_resources.c.group_id)
                                  .where(group_resources.c.resource_id == resource.id)))
    groups = StudyGroup.query.order_by(StudyGroup.name).all()
    if request.method == 'POST':
        chosen = {g.id for g in groups} & set(request.form.getlist('group', type=int)) - sent
        if not chosen:
            flash('Choose at least one group that does not have it yet.', 'warning')
        else:
            db.session.execute(group_resources.insert(),
                               [{'group_id': g, 'resource_id': resource.id} for g in chosen])
            members = db.session.scalars(db.select(group_members.c.user_id).distinct()
                                         .where(group_members.c.group_id.in_(chosen))).all()
            db.session.add_all(Notification(
                user_id=u, title='New from the StudyHub team', message=resource.title[:300],
                icon='📚', link=url_for('main.library_item', resource_id=resource.id)) for u in members)
            record(f'Sent "{resource.title}" to {len(chosen)} group(s)')
            db.session.commit()
            flash(f'Sent to {len(chosen)} group(s).', 'success')
        return redirect(url_for('main.admin_source_send', resource_id=resource.id))
    return render_template('admin/send.html', resource=resource, groups=groups, sent=sent)


# ---------- Quizzes

@main_bp.route('/admin/quizzes')
@admin_required
def admin_quizzes():
    return render_template('admin/quizzes.html',
                           quizzes=Quiz.query.order_by(Quiz.updated_at.desc()).all())


def _quiz_form(quiz, data, questions):
    return render_template('admin/quiz_form.html', quiz=quiz, data=data, questions=questions)


@main_bp.route('/admin/quizzes/new', methods=['GET', 'POST'], defaults={'quiz_id': None})
@main_bp.route('/admin/quizzes/<int:quiz_id>', methods=['GET', 'POST'])
@admin_required
def admin_quiz(quiz_id):
    quiz = db.get_or_404(Quiz, quiz_id) if quiz_id else None
    if request.method == 'GET':
        data = {'title': quiz.title if quiz else '', 'subject': quiz.subject if quiz else '',
                'is_published': bool(quiz and quiz.is_published)}
        questions = [{'prompt': q.prompt, 'options': q.options, 'correct': q.correct,
                      'explanation': q.explanation} for q in quiz.questions] if quiz else []
        return _quiz_form(quiz, data, questions)

    data = {'title': request.form.get('title', '').strip(),
            'subject': request.form.get('subject', '').strip(),
            'is_published': request.form.get('is_published') == '1'}
    questions, complete = questions_from_form(request.form)
    if not (2 <= len(data['title']) <= 200 and 1 <= len(data['subject']) <= 100):
        flash('Add a title (2 to 200 characters) and a subject.', 'danger')
    elif not complete:
        flash('Every question needs its text and all four answers.', 'danger')
    elif not 1 <= len(questions) <= MAX_QUESTIONS:
        flash(f'Add between 1 and {MAX_QUESTIONS} questions.', 'danger')
    else:
        if quiz is None:
            quiz = Quiz(created_by=current_user.id)
            db.session.add(quiz)
        for name, value in data.items():
            setattr(quiz, name, value)
        quiz.questions = [QuizQuestion(position=i, **clean_question(**q))
                          for i, q in enumerate(questions)]
        record(f'{"Published" if data["is_published"] else "Saved draft"} quiz: {data["title"]}')
        db.session.commit()
        flash('Quiz saved.', 'success')
        return redirect(url_for('main.admin_quizzes'))
    return _quiz_form(quiz, data, questions)


@main_bp.route('/admin/quizzes/draft', methods=['POST'])
@admin_required
@rate_limit('ai', 20, 3600, by='user', form=True)
def admin_quiz_draft():
    topic = request.form.get('topic', '').strip()[:200]
    subject = request.form.get('subject', '').strip()[:100]
    count = min(max(request.form.get('number', 5, type=int), 1), 10)
    if len(topic) < 2 or not subject:
        flash('Enter a topic and a subject for the draft.', 'danger')
        return redirect(url_for('main.admin_quiz'))
    prompt = (f'Write {count} multiple-choice questions about "{topic}" ({subject}). Return only a JSON '
              'array. Each item: {"prompt": "...", "options": ["a", "b", "c", "d"], '
              '"correct": 0, "explanation": "..."} where "correct" is the index of the right option.')
    try:
        questions = questions_from_ai(parse_json(call_ai(prompt, max_tokens=2500), '[', ']'))
    except AIError as error:
        flash(str(error), 'danger')
        return redirect(url_for('main.admin_quiz'))
    if not questions:
        flash('The AI did not return usable questions. Please try again.', 'danger')
        return redirect(url_for('main.admin_quiz'))
    flash('AI draft ready. Check every answer, then save.', 'success')
    return _quiz_form(None, {'title': topic, 'subject': subject, 'is_published': False}, questions)


@main_bp.route('/admin/quizzes/<int:quiz_id>/delete', methods=['POST'])
@admin_required
def admin_quiz_delete(quiz_id):
    quiz = db.get_or_404(Quiz, quiz_id)
    record(f'Deleted quiz: {quiz.title}')
    db.session.delete(quiz)
    db.session.commit()
    flash('Quiz deleted.', 'success')
    return redirect(url_for('main.admin_quizzes'))
