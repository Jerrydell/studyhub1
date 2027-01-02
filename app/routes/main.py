"""Main routes."""
from flask import render_template, redirect, url_for, flash, request, current_app
from flask_login import login_required, current_user
from app import learning
from app.extensions import db
from app.models import ExamDate, Quiz, Resource, Note, Subject, utcnow
from app.routes import main_bp
from app.routes.exam_mock import mock_open


@main_bp.route('/')
def index():
    """
    Home page / Landing page
    Shows different content for authenticated vs. non-authenticated users
    """
    return render_template('index.html', title='Home')


@main_bp.route('/guidelines')
def guidelines():
    return render_template('guidelines.html', title='How to Use StudyHub')


@main_bp.route('/sw.js')
def service_worker():
    response = current_app.send_static_file('sw.js')
    response.headers['Cache-Control'] = 'no-cache'
    return response


@main_bp.route('/privacy')
def privacy():
    return render_template('privacy.html')


@main_bp.route('/dashboard')
@login_required
def dashboard():
    """
    User dashboard - main app interface
    Requires authentication (login_required decorator)
    Shows user's subjects and recent notes
    """
    # Get user's subjects ordered by creation date
    subjects = current_user.subjects.order_by(Subject.created_at.desc()).all()
    
    # Get user's recent notes across all subjects
    recent_notes = Note.query.join(Subject).filter(
        Subject.user_id == current_user.id
    ).order_by(Note.updated_at.desc()).limit(5).all()
    
    # Calculate statistics
    total_subjects = current_user.subjects.count()
    total_notes = Note.query.join(Subject).filter(Subject.user_id == current_user.id).count()
    
    now = utcnow()
    next_exam = current_user.exam_dates.filter(
        ExamDate.exam_date >= now.replace(hour=0, minute=0, second=0, microsecond=0)
    ).order_by(ExamDate.exam_date).first()

    return render_template(
        'dashboard.html',
        plan=learning.plan(current_user), streak=learning.streak(current_user.id),
        new_quiz=Quiz.query.filter(Quiz.is_published.is_(True)).order_by(Quiz.updated_at.desc()).first(),
        new_source=Resource.query.filter(Resource.is_published.is_(True))
        .order_by(Resource.updated_at.desc()).first(),
        next_exam=next_exam,
        exam_practice=bool(next_exam) and mock_open(next_exam),
        days_left=(next_exam.exam_date.date() - now.date()).days if next_exam else None,
        title='Dashboard',
        subjects=subjects,
        recent_notes=recent_notes,
        total_subjects=total_subjects,
        total_notes=total_notes
    )


@main_bp.route('/search')
@login_required
def search():
    """
    Search notes and subjects
    Query parameter: q (search query)
    """
    query = request.args.get('q', '').strip()
    
    if not query:
        flash('Please enter a search term.', 'warning')
        return redirect(url_for('main.dashboard'))
    
    # Search subjects by name or description
    subjects = Subject.query.filter(
        Subject.user_id == current_user.id,
        db.or_(
            Subject.name.ilike(f'%{query}%'),
            Subject.description.ilike(f'%{query}%')
        )
    ).all()
    
    # Search notes by title or content
    notes = Note.query.join(Subject).filter(
        Subject.user_id == current_user.id,
        db.or_(
            Note.title.ilike(f'%{query}%'),
            Note.content.ilike(f'%{query}%')
        )
    ).order_by(Note.updated_at.desc()).all()
    
    return render_template(
        'search_results.html',
        title=f'Search: {query}',
        query=query,
        subjects=subjects,
        notes=notes
    )


@main_bp.route('/statistics')
@login_required
def statistics():
    """
    Display user statistics and analytics
    """
    # Get all user's subjects and notes
    subjects = current_user.subjects.all()
    all_notes = Note.query.join(Subject).filter(Subject.user_id == current_user.id).all()
    
    # Calculate statistics
    total_subjects = len(subjects)
    total_notes = len(all_notes)
    
    # Notes per subject
    subject_stats = []
    for subject in subjects:
        note_count = subject.notes.count()
        subject_stats.append({
            'name': subject.name,
            'color': subject.color,
            'note_count': note_count,
            'id': subject.id
        })
    
    # Sort by note count
    subject_stats.sort(key=lambda x: x['note_count'], reverse=True)
    
    # Calculate total word count (approximate)
    total_words = sum(len(note.content.split()) for note in all_notes)
    
    # Average notes per subject
    avg_notes = round(total_notes / total_subjects, 1) if total_subjects > 0 else 0
    
    return render_template(
        'statistics.html',
        title='Statistics',
        total_subjects=total_subjects,
        total_notes=total_notes,
        total_words=total_words,
        avg_notes=avg_notes,
        subject_stats=subject_stats
    )


@main_bp.route('/pomodoro')
@login_required
def pomodoro():
    return render_template('pomodoro.html', title='Pomodoro Timer')
