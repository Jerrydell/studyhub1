"""Admin management of past examination papers."""

from flask import abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func

from app.admin_tools import admin_required, record
from app.cloudinary_client import CloudinaryError, destroy, upload_fields, verified_upload
from app.extensions import db
from app.models import PaperImage, PastPaper, utcnow
from app.routes import main_bp
from app.security import json_body

EXAM_TYPES = ('WASSCE (School)', 'WASSCE (Private)', 'Mock', 'BECE', 'Other')
MAX_PAGES = 40


@main_bp.route('/admin/papers')
@admin_required
def admin_papers():
    papers = PastPaper.query.order_by(PastPaper.year.desc(), PastPaper.subject, PastPaper.title).all()
    return render_template('admin/papers.html', papers=papers)


@main_bp.route('/admin/papers/new', methods=['GET', 'POST'], defaults={'paper_id': None})
@main_bp.route('/admin/papers/<int:paper_id>', methods=['GET', 'POST'])
@admin_required
def admin_paper(paper_id):
    paper = db.get_or_404(PastPaper, paper_id) if paper_id else None
    fields = ('title', 'subject', 'exam_type', 'year', 'paper', 'description')
    data = {name: getattr(paper, name) if paper else '' for name in fields}
    if request.method == 'POST':
        data = {name: request.form.get(name, '').strip() for name in fields}
        year = request.form.get('year', type=int)
        publish = request.form.get('is_published') == '1'
        if not (2 <= len(data['title']) <= 200 and 1 <= len(data['subject']) <= 100):
            flash('Add a title and a subject.', 'danger')
        elif data['exam_type'] not in EXAM_TYPES or year is None or not 1990 <= year <= utcnow().year + 1:
            flash('Choose the examination type and a valid year.', 'danger')
        elif len(data['paper']) > 50 or len(data['description']) > 5000:
            flash('The paper name or description is too long.', 'danger')
        else:
            is_new = paper is None
            if is_new:
                paper = PastPaper(created_by=current_user.id)
                db.session.add(paper)
            for name, value in {**data, 'year': year}.items():
                setattr(paper, name, value)
            paper.is_published = publish and not is_new and bool(paper.pages)
            record(f'{"Created" if is_new else "Updated"} past paper: {paper.title}')
            db.session.commit()
            if publish and not paper.is_published:
                flash('Saved as a draft. Add at least one page before publishing.', 'warning')
            else:
                flash('Past paper saved.', 'success')
            return redirect(url_for('main.admin_paper', paper_id=paper.id))
    return render_template('admin/paper_form.html', paper=paper, data=data, exam_types=EXAM_TYPES)


@main_bp.route('/admin/papers/<int:paper_id>/sign', methods=['POST'])
@admin_required
def admin_paper_sign(paper_id):
    db.get_or_404(PastPaper, paper_id)
    try:
        return jsonify(upload_fields())
    except CloudinaryError as error:
        return jsonify({'error': str(error)}), 503


@main_bp.route('/admin/papers/<int:paper_id>/pages', methods=['POST'])
@admin_required
def admin_paper_add_page(paper_id):
    paper = db.get_or_404(PastPaper, paper_id)
    try:
        image = verified_upload(json_body())
    except CloudinaryError as error:
        return jsonify({'error': str(error)}), 400
    if len(paper.pages) >= MAX_PAGES or PaperImage.query.filter_by(public_id=image['public_id']).first():
        return jsonify({'error': 'That page cannot be added.'}), 400
    position = db.session.query(func.coalesce(func.max(PaperImage.position), 0)).filter(
        PaperImage.paper_id == paper.id).scalar() + 1
    paper.pages.append(PaperImage(position=position, **image))
    paper.updated_at = utcnow()
    record(f'Uploaded a page to past paper: {paper.title}')
    db.session.commit()
    return jsonify({'ok': True})


def _page(paper_id, page_id):
    page = db.get_or_404(PaperImage, page_id)
    if page.paper_id != paper_id:
        abort(404)
    return page


@main_bp.route('/admin/papers/<int:paper_id>/pages/<int:page_id>/delete', methods=['POST'])
@admin_required
def admin_paper_delete_page(paper_id, page_id):
    page = _page(paper_id, page_id)
    paper = db.get_or_404(PastPaper, paper_id)
    try:
        destroy(page.public_id)
    except CloudinaryError as error:
        flash(str(error), 'danger')
        return redirect(url_for('main.admin_paper', paper_id=paper_id))
    paper.pages.remove(page)
    if not paper.pages:
        paper.is_published = False
    record(f'Removed a page from past paper: {paper.title}')
    db.session.commit()
    flash('Page removed.', 'success')
    return redirect(url_for('main.admin_paper', paper_id=paper_id))


@main_bp.route('/admin/papers/<int:paper_id>/pages/<int:page_id>/up', methods=['POST'])
@admin_required
def admin_paper_move_page(paper_id, page_id):
    page = _page(paper_id, page_id)
    pages = list(db.get_or_404(PastPaper, paper_id).pages)
    index = pages.index(page)
    if index:
        pages[index - 1], pages[index] = pages[index], pages[index - 1]
        for position, item in enumerate(pages, start=1):
            item.position = position
        db.session.commit()
    return redirect(url_for('main.admin_paper', paper_id=paper_id))


@main_bp.route('/admin/papers/<int:paper_id>/delete', methods=['POST'])
@admin_required
def admin_paper_delete(paper_id):
    paper = db.get_or_404(PastPaper, paper_id)
    title = paper.title
    try:
        # One page at a time, saving as we go, so a failure never leaves broken records
        for page in list(paper.pages):
            destroy(page.public_id)
            paper.pages.remove(page)
            paper.is_published = False
            db.session.commit()
    except CloudinaryError as error:
        flash(str(error), 'danger')
        return redirect(url_for('main.admin_paper', paper_id=paper_id))
    db.session.delete(paper)
    record(f'Deleted past paper: {title}')
    db.session.commit()
    flash('Past paper deleted.', 'success')
    return redirect(url_for('main.admin_papers'))
