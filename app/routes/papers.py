"""Past questions for students, and reporting problems."""

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import PastPaper, Report
from app.routes import main_bp
from app.security import is_safe_path, rate_limit

REPORT_KINDS = {'note': 'Incorrect note', 'quiz': 'Wrong quiz question', 'link': 'Broken resource',
                'content': 'Inappropriate content', 'other': 'Other problem'}


@main_bp.route('/past-questions')
@login_required
def papers():
    published = PastPaper.query.filter(PastPaper.is_published.is_(True))
    options = {name: sorted({row[0] for row in
                             published.with_entities(getattr(PastPaper, name)).distinct()},
                            reverse=name == 'year')
               for name in ('subject', 'exam_type', 'year')}
    chosen = {'subject': request.args.get('subject', ''), 'exam_type': request.args.get('exam_type', ''),
              'year': request.args.get('year', type=int)}
    for name, value in chosen.items():
        if value:
            published = published.filter(getattr(PastPaper, name) == value)
    items = published.order_by(PastPaper.year.desc(), PastPaper.subject, PastPaper.title).limit(200).all()
    return render_template('papers/index.html', papers=items, options=options, chosen=chosen)


@main_bp.route('/past-questions/<int:paper_id>')
@login_required
def paper(paper_id):
    item = db.get_or_404(PastPaper, paper_id)
    if not item.is_published and not current_user.is_admin:
        abort(404)
    return render_template('papers/view.html', paper=item)


@main_bp.route('/report', methods=['GET', 'POST'])
@login_required
@rate_limit('report', 10, 3600)
def report():
    page = request.values.get('page', '')[:300]
    page = page if is_safe_path(page) else ''
    if request.method == 'POST':
        kind = request.form.get('kind')
        message = request.form.get('message', '').strip()
        if kind not in REPORT_KINDS or not 5 <= len(message) <= 1000:
            flash('Choose a type and describe the problem (5 to 1000 characters).', 'danger')
        else:
            db.session.add(Report(user_id=current_user.id, kind=kind, page=page, message=message))
            db.session.commit()
            flash('Thank you. The team will look into it.', 'success')
            return redirect(url_for('main.dashboard'))
    return render_template('report.html', page=page, kinds=REPORT_KINDS)
