"""Subjects routes."""
from flask import render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from app.extensions import db
from app.forms import SubjectForm
from app.models import Subject, Note
from app.security import clean_color
from app.routes import main_bp


@main_bp.route('/subjects')
@login_required
def subjects():
    """
    Display all subjects for the current user
    """
    subjects = current_user.subjects.order_by(Subject.created_at.desc()).all()
    return render_template('subjects/list.html', title='My Subjects', subjects=subjects)


@main_bp.route('/subject/new', methods=['GET', 'POST'])
@login_required
def create_subject():
    """
    Create a new subject
    """
    form = SubjectForm()
    
    if form.validate_on_submit():
        try:
            subject = Subject(
                name=form.name.data,
                description=form.description.data,
                color=clean_color(form.color.data, '#0d6efd'),
                user_id=current_user.id
            )
            
            db.session.add(subject)
            db.session.commit()
            
            flash(f'Subject "{subject.name}" created successfully!', 'success')
            return redirect(url_for('main.subjects'))
            
        except Exception as e:
            db.session.rollback()
            flash('An error occurred while creating the subject. Please try again.', 'danger')
            print(f"Subject creation error: {e}")
    
    return render_template('subjects/form.html', title='New Subject', form=form, action='Create')


@main_bp.route('/subject/<int:subject_id>')
@login_required
def view_subject(subject_id):
    """
    View a specific subject and its notes
    """
    subject = db.get_or_404(Subject, subject_id)
    
    # Security: Ensure the subject belongs to the current user
    if subject.user_id != current_user.id:
        abort(403)  # Forbidden
    
    # Get all notes for this subject - pinned first, then by update time
    notes = subject.notes.order_by(Note.is_pinned.desc(), Note.updated_at.desc()).all()
    
    return render_template('subjects/view.html', title=subject.name, subject=subject, notes=notes)


@main_bp.route('/subject/<int:subject_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_subject(subject_id):
    """
    Edit an existing subject
    """
    subject = db.get_or_404(Subject, subject_id)
    
    # Security: Ensure the subject belongs to the current user
    if subject.user_id != current_user.id:
        abort(403)
    
    form = SubjectForm()
    
    if form.validate_on_submit():
        try:
            subject.name = form.name.data
            subject.description = form.description.data
            subject.color = clean_color(form.color.data, '#0d6efd')
            
            db.session.commit()
            
            flash(f'Subject "{subject.name}" updated successfully!', 'success')
            return redirect(url_for('main.view_subject', subject_id=subject.id))
            
        except Exception as e:
            db.session.rollback()
            flash('An error occurred while updating the subject. Please try again.', 'danger')
            print(f"Subject update error: {e}")
    
    # Pre-populate form with existing data
    elif request.method == 'GET':
        form.name.data = subject.name
        form.description.data = subject.description
        form.color.data = subject.color
    
    return render_template('subjects/form.html', title='Edit Subject', form=form, action='Update', subject=subject)


@main_bp.route('/subject/<int:subject_id>/delete', methods=['POST'])
@login_required
def delete_subject(subject_id):
    """
    Delete a subject and all its notes (cascade)
    """
    subject = db.get_or_404(Subject, subject_id)
    
    # Security: Ensure the subject belongs to the current user
    if subject.user_id != current_user.id:
        abort(403)
    
    try:
        subject_name = subject.name
        note_count = subject.note_count
        
        db.session.delete(subject)
        db.session.commit()
        
        flash(f'Subject "{subject_name}" and {note_count} note(s) deleted successfully.', 'success')
        
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while deleting the subject. Please try again.', 'danger')
        print(f"Subject deletion error: {e}")
    
    return redirect(url_for('main.subjects'))
