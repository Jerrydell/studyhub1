"""Users, AI, academic content, reports, announcements, settings and backup."""

import json

from flask import Response, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func

from app.admin_tools import admin_required, record
from app.ai_service import DEFAULT_MODELS
from app.charts import daily_counts
from app.cloudinary_client import credentials
from app.extensions import db
from app.mailer import deliver, mail_configured, mail_settings
from app.models import (
    AIRequest, Announcement, Category, Note, Notification, PastPaper, Quiz, QuizAttempt, Report,
    Resource, StudyGroup, Subject, User, group_members, utcnow
)
from app.routes import main_bp
from app.routes.admin import _manageable
from app.routes.papers import REPORT_KINDS
from app.security import rate_limit
from app.settings_store import AI_FEATURES, LENGTHS, LEVELS, get_setting, set_setting

PUBLISHABLE = {'source': (Resource, 'main.admin_sources'), 'quiz': (Quiz, 'main.admin_quizzes'),
               'paper': (PastPaper, 'main.admin_papers')}


@main_bp.route('/admin/publish/<kind>/<int:item_id>', methods=['POST'])
@admin_required
def admin_publish(kind, item_id):
    if kind not in PUBLISHABLE:
        abort(404)
    model, back = PUBLISHABLE[kind]
    item = db.get_or_404(model, item_id)
    publish = request.form.get('publish') == '1'
    if publish and kind == 'paper' and not item.pages:
        flash('Add at least one page before publishing.', 'warning')
    else:
        item.is_published = publish
        record(f'{"Published" if publish else "Unpublished"} {kind}: {item.title}')
        db.session.commit()
        flash('Published.' if publish else 'Hidden from students.', 'success')
    return redirect(url_for(back))


# ---------- Users

@main_bp.route('/admin/users/<int:user_id>')
@admin_required
def admin_user(user_id):
    user = db.get_or_404(User, user_id)
    attempts = QuizAttempt.query.filter_by(user_id=user.id)
    average = db.session.query(func.avg(QuizAttempt.score * 100.0 / QuizAttempt.total)).filter(
        QuizAttempt.user_id == user.id).scalar()
    stats = {
        'Subjects': Subject.query.filter_by(user_id=user.id).count(),
        'Notes': Note.query.join(Subject).filter(Subject.user_id == user.id).count(),
        'Quiz attempts': attempts.count(),
        'Average score': '-' if average is None else f'{round(average)}%',
        'AI requests': AIRequest.query.filter_by(user_id=user.id).count(),
        'Groups': db.session.query(func.count()).select_from(group_members).filter(
            group_members.c.user_id == user.id).scalar(),
    }
    manageable = user.id != current_user.id and not user.is_owner and (
        current_user.is_owner or not user.is_admin)
    return render_template('admin/user.html', user=user, stats=stats, manageable=manageable,
                           recent=attempts.order_by(QuizAttempt.id.desc()).limit(8).all(),
                           groups=StudyGroup.query.filter_by(created_by=user.id).count())


@main_bp.route('/admin/users/<int:user_id>/delete', methods=['POST'])
@admin_required
def admin_user_delete(user_id):
    user = _manageable(user_id)
    if request.form.get('email', '').strip().lower() != user.email.lower():
        flash('Type the account email exactly to confirm deletion.', 'warning')
        return redirect(url_for('main.admin_user', user_id=user.id))
    email = user.email
    # The database removes everything the account owns
    db.session.execute(db.delete(User).where(User.id == user.id))
    record(f'Permanently deleted account {email}')
    db.session.commit()
    flash('Account deleted.', 'success')
    return redirect(url_for('main.admin_users'))


# ---------- AI management

@main_bp.route('/admin/ai', methods=['GET', 'POST'])
@admin_required
def admin_ai():
    if request.method == 'POST':
        limit = request.form.get('ai_daily_limit', type=int)
        total = request.form.get('ai_global_limit', get_setting('ai_global_limit'), type=str)
        level, length = request.form.get('ai_level'), request.form.get('ai_length')
        style = request.form.get('ai_style', '').strip()
        models = ','.join(m.strip() for m in request.form.get('ai_models', '').split(',') if m.strip())
        enabled = request.form.getlist('feature')
        if (limit is None or not 1 <= limit <= 500 or level not in LEVELS or length not in LENGTHS
                or len(style) > 1000 or len(models) > 500
                or not total.isdigit() or not 1 <= int(total) <= 5000):
            flash('Check the values: the daily limit is 1 to 500.', 'danger')
        else:
            disabled = ','.join(f for f in AI_FEATURES if f not in enabled)
            for key, value in (('ai_daily_limit', str(limit)), ('ai_level', level), ('ai_global_limit', total),
                               ('ai_length', length), ('ai_style', style),
                               ('ai_models', models), ('ai_disabled', disabled)):
                set_setting(key, value)
            record('Changed AI settings')
            db.session.commit()
            flash('AI settings saved. They apply to the next request.', 'success')
        return redirect(url_for('main.admin_ai'))

    by_feature = db.session.query(
        AIRequest.feature, func.count(), func.sum(db.case((AIRequest.ok.is_(False), 1), else_=0))
    ).group_by(AIRequest.feature).order_by(func.count().desc()).all()
    errors = AIRequest.query.filter(AIRequest.ok.is_(False)).order_by(AIRequest.id.desc()).limit(10).all()
    keys = ('ai_daily_limit', 'ai_global_limit', 'ai_level', 'ai_length', 'ai_style', 'ai_models', 'ai_disabled')
    return render_template(
        'admin/ai.html', values={k: get_setting(k) for k in keys}, features=AI_FEATURES,
        levels=LEVELS, lengths=LENGTHS, default_models=', '.join(DEFAULT_MODELS),
        by_feature=by_feature, errors=errors, trend=daily_counts(AIRequest.created_at))


# ---------- Academic subjects

def _tidy_name():
    return ' '.join(request.form.get('name', '').split())


@main_bp.route('/admin/content', methods=['GET', 'POST'])
@admin_required
def admin_content():
    if request.method == 'POST':
        name = _tidy_name()
        if not 1 <= len(name) <= 100 or Category.query.filter(func.lower(Category.name) == name.lower()).first():
            flash('Enter a new subject name (up to 100 characters).', 'danger')
        else:
            db.session.add(Category(name=name))
            record(f'Added subject {name}')
            db.session.commit()
        return redirect(url_for('main.admin_content'))
    counts = {model.__name__: dict(db.session.query(model.subject, func.count()).group_by(model.subject))
              for model in (Resource, Quiz, PastPaper)}
    return render_template('admin/content.html', counts=counts,
                           categories=Category.query.order_by(Category.name).all())


@main_bp.route('/admin/content/<int:category_id>', methods=['POST'])
@admin_required
def admin_category(category_id):
    category = db.get_or_404(Category, category_id)
    old = category.name
    if request.form.get('action') == 'delete':
        record(f'Removed subject {old}')
        db.session.delete(category)
    else:
        name = _tidy_name()
        clash = Category.query.filter(func.lower(Category.name) == name.lower(),
                                      Category.id != category.id).first()
        if not 1 <= len(name) <= 100 or clash:
            flash('That name is empty or already used.', 'danger')
            return redirect(url_for('main.admin_content'))
        category.name = name
        for model in (Resource, Quiz, PastPaper):
            db.session.execute(db.update(model).where(model.subject == old).values(subject=name))
        record(f'Renamed subject {old} to {name}')
    db.session.commit()
    flash('Subjects updated.', 'success')
    return redirect(url_for('main.admin_content'))


# ---------- Reports

@main_bp.route('/admin/reports')
@admin_required
def admin_reports():
    status = 'resolved' if request.args.get('status') == 'resolved' else 'open'
    reports = Report.query.filter_by(status=status).order_by(Report.id.desc()).limit(100).all()
    return render_template('admin/reports.html', reports=reports, status=status, kinds=REPORT_KINDS)


@main_bp.route('/admin/reports/<int:report_id>', methods=['POST'])
@admin_required
def admin_report(report_id):
    item = db.get_or_404(Report, report_id)
    if request.form.get('action') == 'reopen':
        item.status, item.resolved_at, item.resolved_by = 'open', None, None
        record(f'Reopened report #{item.id}')
    else:
        item.status, item.resolved_at, item.resolved_by = 'resolved', utcnow(), current_user.id
        item.resolution = request.form.get('resolution', '').strip()[:500]
        if item.user_id:
            db.session.add(Notification(
                user_id=item.user_id, title='Your report was reviewed',
                message=item.resolution[:300] or 'Thank you, it has been resolved.', icon='✅'))
        record(f'Resolved report #{item.id}')
    db.session.commit()
    return redirect(url_for('main.admin_reports'))


# ---------- Announcements

def _recipients(item):
    query = db.select(User.id).where(User.is_suspended.is_(False))
    if item.audience == 'user':
        query = query.where(User.id == item.target_id)
    elif item.audience == 'group':
        query = query.where(User.id.in_(db.select(group_members.c.user_id).where(
            group_members.c.group_id == item.target_id)))
    return db.session.scalars(query).all()


def _publish(item):
    ids = _recipients(item)
    item.is_published = True
    db.session.add_all(Notification(user_id=i, title=item.title, message=item.message,
                                    icon='📣', announcement_id=item.id) for i in ids)
    return len(ids)


@main_bp.route('/admin/announcements', methods=['GET', 'POST'], defaults={'item_id': None})
@main_bp.route('/admin/announcements/<int:item_id>', methods=['GET', 'POST'])
@admin_required
def admin_announcements(item_id):
    item = db.get_or_404(Announcement, item_id) if item_id else None
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        message = request.form.get('message', '').strip()
        audience = request.form.get('audience', 'all')
        target = None
        if audience == 'group':
            target = request.form.get('group', type=int)
            valid = target and db.session.get(StudyGroup, target)
        elif audience == 'user':
            email = request.form.get('email', '').strip().lower()
            found = User.query.filter(func.lower(User.email) == email).first()
            target, valid = (found.id, True) if found else (None, False)
        else:
            valid = audience == 'all'
        if not (2 <= len(title) <= 100 and 2 <= len(message) <= 300 and valid):
            flash('Add a title, a message and a valid audience.', 'danger')
            return redirect(url_for('main.admin_announcements', item_id=item_id))

        if item is None:
            item = Announcement(created_by=current_user.id)
            db.session.add(item)
        was_published = item.is_published
        same_audience = (item.audience, item.target_id) == (audience, target)
        item.title, item.message, item.audience, item.target_id = title, message, audience, target
        db.session.flush()
        sent = Notification.query.filter_by(announcement_id=item.id)
        if request.form.get('action') == 'draft':
            sent.delete()
            item.is_published = False
            note = 'Saved as a draft.'
        elif was_published and same_audience:
            sent.update({'title': title, 'message': message})
            note = 'Announcement updated.'
        else:
            sent.delete()
            note = f'Sent to {_publish(item)} user(s).'
        record(f'Announcement: {title} ({note.rstrip(".")})')
        db.session.commit()
        flash(note, 'success')
        return redirect(url_for('main.admin_announcements'))

    target_email = ''
    if item and item.audience == 'user' and item.target_id:
        target = db.session.get(User, item.target_id)
        target_email = target.email if target else ''
    return render_template('admin/announcements.html', notice=item, target_email=target_email,
                           groups=StudyGroup.query.order_by(StudyGroup.name).all(),
                           announcements=Announcement.query.order_by(Announcement.id.desc()).limit(50).all())


@main_bp.route('/admin/announcements/<int:item_id>/delete', methods=['POST'])
@admin_required
def admin_announcement_delete(item_id):
    item = db.get_or_404(Announcement, item_id)
    record(f'Deleted announcement: {item.title}')
    db.session.delete(item)  # the database removes its notifications
    db.session.commit()
    flash('Announcement deleted.', 'success')
    return redirect(url_for('main.admin_announcements'))


# ---------- Platform settings and backup

@main_bp.route('/admin/settings', methods=['GET', 'POST'])
@admin_required
def admin_settings():
    if not current_user.is_owner and request.method == 'POST':
        abort(403)
    if request.method == 'POST':
        notice = request.form.get('site_notice', '').strip()[:300]
        for key in ('registrations_open', 'leaderboard_enabled'):
            set_setting(key, '1' if request.form.get(key) == '1' else '0')
        set_setting('site_notice', notice)
        record('Changed platform settings')
        db.session.commit()
        flash('Settings saved.', 'success')
        return redirect(url_for('main.admin_settings'))
    keys = ('registrations_open', 'leaderboard_enabled', 'site_notice')
    return render_template('admin/settings.html', values={k: get_setting(k) for k in keys},
                           cloudinary=bool(credentials()), email=mail_configured(),
                           mail=mail_settings())


@main_bp.route('/admin/settings/test-email', methods=['POST'])
@admin_required
@rate_limit('test-email', 10, 3600)
def admin_test_email():
    """Send a message to the owner's own address and show exactly what went wrong."""
    if not current_user.is_owner:
        abort(403)
    if not mail_configured():
        flash('Email is not set up: add MAIL_SERVER, MAIL_USERNAME and MAIL_PASSWORD, then redeploy.',
              'warning')
    else:
        reason = deliver(current_user.email, 'StudyHub test email', 'Email from StudyHub is working.')
        if reason:
            flash(f'Not sent. {reason}', 'danger')
        else:
            flash(f'Sent to {current_user.email}. Check your inbox and spam folder.', 'success')
    return redirect(url_for('main.admin_settings'))


@main_bp.route('/admin/backup')
@admin_required
def admin_backup():
    if not current_user.is_owner:
        abort(403)
    return render_template('admin/backup.html')


@main_bp.route('/admin/backup/content', methods=['POST'])
@admin_required
def admin_backup_download():
    """Published and draft academic content only: no accounts, passwords or private notes."""
    if not current_user.is_owner:
        abort(403)

    def rows(model, fields, extra=None):
        return [{**{f: getattr(row, f) for f in fields}, **(extra(row) if extra else {})}
                for row in model.query.order_by(model.id)]

    data = {
        'exported_at': utcnow().isoformat() + 'Z',
        'subjects': rows(Category, ['name']),
        'sources': rows(Resource, ['title', 'subject', 'url', 'body', 'is_published']),
        'quizzes': rows(Quiz, ['title', 'subject', 'is_published'], lambda quiz: {'questions': [
            {f: getattr(q, f) for f in ('prompt', 'options', 'correct', 'explanation')}
            for q in quiz.questions]}),
        'past_papers': rows(
            PastPaper, ['title', 'subject', 'exam_type', 'year', 'paper', 'description', 'is_published'],
            lambda paper: {'pages': [{'public_id': p.public_id, 'url': p.url} for p in paper.pages]}),
        'announcements': rows(Announcement, ['title', 'message', 'is_published']),
    }
    record('Downloaded a content backup')
    db.session.commit()
    name = f'studyhub-content-{utcnow():%Y-%m-%d}.json'
    return Response(json.dumps(data, indent=2), mimetype='application/json',
                    headers={'Content-Disposition': f'attachment; filename="{name}"'})
