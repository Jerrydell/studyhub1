"""Admin panel. Admins never see students' private notes here."""

from urllib.parse import urlsplit

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, or_

from app.admin_tools import admin_required, ai_daily_limit, record
from app.extensions import db
from app.models import AdminAction, AppSetting, Note, Notification, Resource, User
from app.routes import main_bp
from app.security import ai_requests_last_day


@main_bp.route('/admin')
@admin_required
def admin_home():
    return render_template('admin/overview.html', stats={
        'Users': User.query.count(),
        'Suspended': User.query.filter(User.is_suspended.is_(True)).count(),
        'Notes': Note.query.count(),
        'Published sources': Resource.query.filter(Resource.is_published.is_(True)).count(),
        'AI requests (24 hours)': ai_requests_last_day(),
    })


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
