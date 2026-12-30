"""Account routes."""
import base64
from flask import (
    render_template,
    redirect,
    url_for,
    flash,
    request,
    abort,
    jsonify
)
from flask_login import login_required, current_user
from sqlalchemy import func
from app.extensions import db
from app.models import User, Subject, Note, Notification
from app.security import clean_color
from app.routes import main_bp
from app.services import user_stats


@main_bp.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    """
    User settings and preferences
    """
    if request.method == 'POST':
        # Handle settings update
        username = request.form.get('username', '').strip()
        
        if username and username != current_user.username:
            # Check if username is taken
            existing_user = User.query.filter(
                func.lower(User.username) == username.lower(), User.id != current_user.id
            ).first()
            if not 3 <= len(username) <= 80:
                flash('Username must be between 3 and 80 characters.', 'danger')
            elif existing_user:
                flash('Username already taken.', 'danger')
            else:
                current_user.username = username
                db.session.commit()
                flash('Username updated successfully!', 'success')
        
        return redirect(url_for('main.settings'))
    
    # Get user statistics
    total_subjects = current_user.subjects.count()
    total_notes = Note.query.join(Subject).filter(Subject.user_id == current_user.id).count()
    
    return render_template(
        'settings.html',
        title='Settings',
        total_subjects=total_subjects,
        total_notes=total_notes
    )


def image_type(data):
    """Identify an image by its contents, not its filename."""
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if data.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if data.startswith((b'GIF87a', b'GIF89a')):
        return 'image/gif'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    return None


@main_bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        current_user.bio = request.form.get('bio', '').strip()[:200]
        current_user.avatar_color = clean_color(request.form.get('avatar_color'), '#0d6efd')

        # Handle profile photo upload
        photo = request.files.get('profile_photo')
        if photo and photo.filename:
            photo_data = photo.read()
            mime = image_type(photo_data)
            if len(photo_data) > 2 * 1024 * 1024:
                flash('Photo too large. Max size is 2MB.', 'warning')
            elif not mime:
                flash('Invalid file type. Use JPG, PNG, GIF or WEBP.', 'warning')
            else:
                encoded = base64.b64encode(photo_data).decode('ascii')
                current_user.profile_photo = f'data:{mime};base64,{encoded}'

        # Remove photo if requested
        if request.form.get('remove_photo'):
            current_user.profile_photo = None

        db.session.commit()

        notif = Notification(
            user_id=current_user.id,
            title='Profile Updated',
            message='Your profile has been updated successfully!',
            icon='👤'
        )
        db.session.add(notif)
        db.session.commit()

        flash('Profile updated successfully!', 'success')
        return redirect(url_for('main.profile'))

    # Stats for profile page
    stats = user_stats(current_user)

    return render_template('profile.html', title='My Profile', **stats)


@main_bp.route('/notifications')
@login_required
def notifications():
    notifs = current_user.notifications.order_by(Notification.created_at.desc()).all()
    # Mark all as read
    current_user.notifications.filter_by(is_read=False).update({'is_read': True})
    db.session.commit()
    return render_template('notifications.html', title='Notifications', notifications=notifs)


@main_bp.route('/notifications/read/<int:notif_id>', methods=['POST'])
@login_required
def mark_notification_read(notif_id):
    notif = db.get_or_404(Notification, notif_id)
    if notif.user_id != current_user.id:
        abort(403)
    notif.is_read = True
    db.session.commit()
    return jsonify({'success': True})


@main_bp.route('/notifications/clear', methods=['POST'])
@login_required
def clear_notifications():
    current_user.notifications.delete()
    db.session.commit()
    flash('All notifications cleared!', 'success')
    return redirect(url_for('main.notifications'))
