"""The sources library that students browse."""

from flask import abort, render_template, request
from flask_login import current_user, login_required
from sqlalchemy import func, or_

from app.extensions import db
from app.models import Resource
from app.routes import main_bp


@main_bp.route('/library')
@login_required
def library():
    q = request.args.get('q', '').strip()[:100]
    subject = request.args.get('subject', '')[:100]
    published = Resource.query.filter(Resource.is_published.is_(True))
    subjects = [row.subject for row in
                published.with_entities(Resource.subject).distinct().order_by(Resource.subject)]
    if subject:
        published = published.filter(Resource.subject == subject)
    if q:
        like = f'%{q.lower()}%'
        published = published.filter(or_(func.lower(Resource.title).like(like),
                                         func.lower(Resource.body).like(like)))
    resources = published.order_by(Resource.updated_at.desc()).limit(100).all()
    return render_template('library/index.html', resources=resources, subjects=subjects,
                           q=q, subject=subject)


@main_bp.route('/library/<int:resource_id>')
@login_required
def library_item(resource_id):
    resource = db.get_or_404(Resource, resource_id)
    if not resource.is_published and not current_user.is_admin:
        abort(404)
    return render_template('library/view.html', resource=resource)
