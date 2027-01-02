"""Exams routes."""
from datetime import datetime
from flask import render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from app.extensions import db
from app.models import ExamDate
from app.routes import main_bp
from app.routes.exam_mock import mock_open


@main_bp.route('/exams')
@login_required
def exams():
    exam_list = ExamDate.query.filter_by(user_id=current_user.id).order_by(ExamDate.exam_date).all()
    subjects = [s.name for s in current_user.subjects]
    return render_template('exams.html', title='Exam Dates', exams=exam_list, subjects=subjects,
                           practice={x.id for x in exam_list if mock_open(x)})


@main_bp.route('/exams/add', methods=['POST'])
@login_required
def add_exam():
    subject_name = request.form.get('subject_name', '').strip()
    exam_date_str = request.form.get('exam_date', '')
    notes = request.form.get('notes', '').strip()
    if not 1 <= len(subject_name) <= 100 or len(notes) > 1000:
        flash('Enter a subject name (up to 100 characters) and shorter notes.', 'danger')
        return redirect(url_for('main.exams'))
    try:
        exam_date = datetime.strptime(exam_date_str, '%Y-%m-%dT%H:%M')
        exam = ExamDate(
            subject_name=subject_name,
            exam_date=exam_date,
            notes=notes,
            user_id=current_user.id
        )
        db.session.add(exam)
        db.session.commit()
        flash('Exam date added!', 'success')
    except ValueError:
        flash('Please enter a valid exam date and time.', 'danger')
    return redirect(url_for('main.exams'))


@main_bp.route('/exams/<int:exam_id>/delete', methods=['POST'])
@login_required
def delete_exam(exam_id):
    exam = db.get_or_404(ExamDate, exam_id)
    if exam.user_id != current_user.id:
        abort(403)
    db.session.delete(exam)
    db.session.commit()
    flash('Exam date deleted.', 'success')
    return redirect(url_for('main.exams'))
