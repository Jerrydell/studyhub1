"""Notes routes."""
import io
import re
from xml.sax.saxutils import escape
from flask import (
    render_template,
    redirect,
    url_for,
    flash,
    request,
    abort,
    jsonify,
    send_file,
    current_app
)
from flask_login import login_required, current_user
from app.extensions import db
from app.forms import NoteForm
from app.models import Subject, Note, SharedNote, group_members
from app.security import clean_color, json_body, safe_referrer
from app.routes import main_bp


@main_bp.route('/subject/<int:subject_id>/note/new', methods=['GET', 'POST'])
@login_required
def create_note(subject_id):
    """
    Create a new note in a specific subject
    """
    subject = db.get_or_404(Subject, subject_id)
    
    # Security: Ensure the subject belongs to the current user
    if subject.user_id != current_user.id:
        abort(403)
    
    form = NoteForm()
    
    if form.validate_on_submit():
        try:
            note = Note(
                title=form.title.data,
                content=form.content.data,
                subject_id=subject.id
            )
            
            db.session.add(note)
            db.session.commit()
            
            flash(f'Note "{note.title}" created successfully!', 'success')
            return redirect(url_for('main.view_subject', subject_id=subject.id))
            
        except Exception as e:
            db.session.rollback()
            flash('An error occurred while creating the note. Please try again.', 'danger')
            print(f"Note creation error: {e}")
    
    return render_template('notes/form.html', title='New Note', form=form, subject=subject, action='Create')


@main_bp.route('/note/<int:note_id>')
@login_required
def view_note(note_id):
    """
    View a note: full page for its owner, read-only for group members it is shared with
    """
    note = db.get_or_404(Note, note_id)

    if note.subject.user_id == current_user.id:
        return render_template('notes/view.html', title=note.title, note=note)

    shared = SharedNote.query.join(
        group_members, group_members.c.group_id == SharedNote.group_id
    ).filter(
        SharedNote.note_id == note.id, group_members.c.user_id == current_user.id
    ).first()
    if not shared:
        abort(403)
    return render_template('notes/shared.html', title=note.title, note=note, group=shared.group)


@main_bp.route('/note/<int:note_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_note(note_id):
    """
    Edit an existing note
    """
    note = db.get_or_404(Note, note_id)
    
    # Security: Ensure the note belongs to the current user
    if note.subject.user_id != current_user.id:
        abort(403)
    
    form = NoteForm()
    
    if form.validate_on_submit():
        try:
            note.title = form.title.data
            note.content = form.content.data
            
            db.session.commit()
            
            flash(f'Note "{note.title}" updated successfully!', 'success')
            return redirect(url_for('main.view_note', note_id=note.id))
            
        except Exception as e:
            db.session.rollback()
            flash('An error occurred while updating the note. Please try again.', 'danger')
            print(f"Note update error: {e}")
    
    # Pre-populate form with existing data
    elif request.method == 'GET':
        form.title.data = note.title
        form.content.data = note.content
    
    return render_template('notes/form.html', title='Edit Note', form=form, subject=note.subject, action='Update', note=note)


@main_bp.route('/note/<int:note_id>/delete', methods=['POST'])
@login_required
def delete_note(note_id):
    """
    Delete a note
    """
    note = db.get_or_404(Note, note_id)
    
    # Security: Ensure the note belongs to the current user
    if note.subject.user_id != current_user.id:
        abort(403)
    
    try:
        note_title = note.title
        subject_id = note.subject_id
        
        db.session.delete(note)
        db.session.commit()
        
        flash(f'Note "{note_title}" deleted successfully.', 'success')
        return redirect(url_for('main.view_subject', subject_id=subject_id))
        
    except Exception as e:
        db.session.rollback()
        flash('An error occurred while deleting the note. Please try again.', 'danger')
        print(f"Note deletion error: {e}")
        return redirect(url_for('main.view_note', note_id=note_id))


@main_bp.route('/note/<int:note_id>/pin', methods=['POST'])
@login_required
def toggle_pin_note(note_id):
    """
    Toggle pin status of a note
    """
    note = db.get_or_404(Note, note_id)
    
    # Security check
    if note.subject.user_id != current_user.id:
        abort(403)
    
    note.is_pinned = not note.is_pinned
    db.session.commit()
    
    status = 'pinned' if note.is_pinned else 'unpinned'
    flash(f'Note "{note.title}" {status} successfully!', 'success')
    
    # Redirect to referer or note view
    return redirect(safe_referrer(url_for('main.view_note', note_id=note.id)))


@main_bp.route('/note/<int:note_id>/progress', methods=['POST'])
@login_required
def update_progress(note_id):
    note = db.get_or_404(Note, note_id)
    if note.subject.user_id != current_user.id:
        abort(403)
    progress = json_body().get('progress')
    if progress not in ('unread', 'reading', 'mastered'):
        return jsonify({'success': False, 'error': 'Invalid progress value.'}), 400
    note.progress = progress
    db.session.commit()
    return jsonify({'success': True, 'progress': progress})


@main_bp.route('/note/<int:note_id>/color', methods=['POST'])
@login_required
def update_note_color(note_id):
    note = db.get_or_404(Note, note_id)
    if note.subject.user_id != current_user.id:
        abort(403)
    color = clean_color(json_body().get('color'), None)
    if color is None:
        return jsonify({'success': False, 'error': 'Invalid color.'}), 400
    note.color = color
    db.session.commit()
    return jsonify({'success': True, 'color': color})


@main_bp.route('/note/<int:note_id>/export')
@login_required
def export_note(note_id):
    """
    Export a note as a text file
    """
    
    note = db.get_or_404(Note, note_id)
    
    # Security check
    if note.subject.user_id != current_user.id:
        abort(403)
    
    # Create text content
    content = f"""
{'='*60}
{note.title}
{'='*60}

Subject: {note.subject.name}
Created: {note.created_at.strftime('%B %d, %Y at %I:%M %p')}
Updated: {note.updated_at.strftime('%B %d, %Y at %I:%M %p')}

{'='*60}

{note.content}

{'='*60}
Exported from StudyHub
{'='*60}
    """.strip()
    
    return send_file(io.BytesIO(content.encode('utf-8')), mimetype='text/plain',
                     as_attachment=True, download_name=download_name(note.title, 'txt'))


def download_name(title, extension):
    cleaned = re.sub(r'[^\w .()-]+', '_', title).strip(' .') or 'note'
    return f'{cleaned[:80]}.{extension}'


@main_bp.route('/note/<int:note_id>/export/pdf')
@login_required
def export_note_pdf(note_id):
    note = db.get_or_404(Note, note_id)
    if note.subject.user_id != current_user.id:
        abort(403)

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
        from reportlab.lib.enums import TA_CENTER

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4,
                                rightMargin=2*cm, leftMargin=2*cm,
                                topMargin=2*cm, bottomMargin=2*cm)

        styles = getSampleStyleSheet()
        story = []

        # Title
        title_style = ParagraphStyle('Title', parent=styles['Title'],
                                     fontSize=22, spaceAfter=6,
                                     textColor=colors.HexColor('#1a1a2e'))
        story.append(Paragraph(escape(note.title), title_style))

        # Subtitle info
        info_style = ParagraphStyle('Info', parent=styles['Normal'],
                                    fontSize=10, textColor=colors.grey, spaceAfter=4)
        story.append(Paragraph(f"Subject: {escape(note.subject.name)}", info_style))
        story.append(Paragraph(f"Created: {note.created_at.strftime('%B %d, %Y')}", info_style))
        story.append(Paragraph(f"Progress: {note.progress.title()}", info_style))
        story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#0d6efd'), spaceAfter=12))

        # Content
        content_style = ParagraphStyle('Content', parent=styles['Normal'],
                                       fontSize=12, leading=18, spaceAfter=8)
        for line in note.content.split('\n'):
            if line.strip():
                story.append(Paragraph(escape(line.strip()), content_style))
            else:
                story.append(Spacer(1, 6))

        # Footer
        story.append(Spacer(1, 20))
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.grey))
        footer_style = ParagraphStyle('Footer', parent=styles['Normal'],
                                      fontSize=9, textColor=colors.grey, alignment=TA_CENTER)
        story.append(Paragraph("Generated by StudyHub — ABA-TECH", footer_style))

        doc.build(story)
        buffer.seek(0)

        return send_file(buffer, mimetype='application/pdf', as_attachment=True,
                         download_name=download_name(note.title, 'pdf'))

    except Exception:
        current_app.logger.exception('PDF export failed')
        flash('Could not generate the PDF.', 'danger')
        return redirect(url_for('main.view_note', note_id=note_id))
