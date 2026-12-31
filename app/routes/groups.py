"""Groups routes."""
from flask import render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from app.extensions import db
from app.models import (
    Subject,
    Note,
    StudyGroup,
    SharedNote,
    group_members,
    Notification
)
from app.security import rate_limit
from app.models import Resource, group_resources
from app.routes import main_bp


@main_bp.route('/groups')
@login_required
def groups():
    my_groups = StudyGroup.query.join(group_members).filter(
        group_members.c.user_id == current_user.id
    ).all()
    created_groups = StudyGroup.query.filter_by(created_by=current_user.id).all()
    all_groups = list({g.id: g for g in my_groups + created_groups}.values())
    return render_template('groups/list.html', title='Study Groups', groups=all_groups)


@main_bp.route('/groups/create', methods=['POST'])
@login_required
def create_group():
    name = request.form.get('name', '').strip()
    description = request.form.get('description', '').strip()
    if not name or len(name) > 100 or len(description) > 500:
        flash('Group name is required (up to 100 characters; description up to 500).', 'danger')
        return redirect(url_for('main.groups'))

    invite_code = StudyGroup.generate_invite_code()
    while StudyGroup.query.filter_by(invite_code=invite_code).first():
        invite_code = StudyGroup.generate_invite_code()

    group = StudyGroup(
        name=name,
        description=description,
        invite_code=invite_code,
        created_by=current_user.id
    )
    db.session.add(group)
    db.session.flush()
    group.members.append(current_user)
    db.session.commit()
    flash(f'Group created! Invite code: {invite_code}', 'success')
    return redirect(url_for('main.view_group', group_id=group.id))


@main_bp.route('/groups/join', methods=['POST'])
@login_required
@rate_limit('join', 10, 600, by='ip')
def join_group():
    invite_code = request.form.get('invite_code', '').strip().upper()
    group = StudyGroup.query.filter_by(invite_code=invite_code).first()
    if not group:
        flash('Invalid invite code. Please check and try again.', 'danger')
        return redirect(url_for('main.groups'))
    if current_user in group.members.all():
        flash('You are already a member of this group!', 'info')
        return redirect(url_for('main.view_group', group_id=group.id))
    group.members.append(current_user)
    db.session.commit()
    notif = Notification(user_id=current_user.id, title='Joined Group',
        message=f'You successfully joined the study group "{group.name}"!', icon='👥')
    db.session.add(notif)
    db.session.commit()
    flash(f'You joined {group.name}!', 'success')
    return redirect(url_for('main.view_group', group_id=group.id))


@main_bp.route('/groups/<int:group_id>')
@login_required
def view_group(group_id):
    group = db.get_or_404(StudyGroup, group_id)
    if current_user not in group.members.all() and group.created_by != current_user.id:
        abort(403)
    shared_notes = group.shared_notes.order_by(SharedNote.shared_at.desc()).all()
    user_notes = Note.query.join(Subject).filter(
        Subject.user_id == current_user.id
    ).order_by(Subject.name, Note.title).all()
    members = group.members.all()
    team_sources = db.session.scalars(
        db.select(Resource).join(group_resources)
        .where(group_resources.c.group_id == group.id, Resource.is_published.is_(True))
        .order_by(group_resources.c.created_at.desc())
    ).all()

    return render_template('groups/view.html', team_sources=team_sources, title=group.name,
                           group=group, shared_notes=shared_notes,
                           user_notes=user_notes, members=members)


@main_bp.route('/groups/<int:group_id>/share', methods=['POST'])
@login_required
def share_note_to_group(group_id):
    group = db.get_or_404(StudyGroup, group_id)
    if current_user not in group.members.all():
        abort(403)
    note_id = request.form.get('note_id', type=int)
    note = db.get_or_404(Note, note_id)
    if note.subject.user_id != current_user.id:
        abort(403)
    existing = SharedNote.query.filter_by(note_id=note.id, group_id=group.id).first()
    if existing:
        flash('This note is already shared in this group!', 'info')
        return redirect(url_for('main.view_group', group_id=group_id))
    shared = SharedNote(note_id=note.id, group_id=group.id, shared_by=current_user.id)
    db.session.add(shared)
    db.session.commit()
    flash(f'Note "{note.title}" shared with the group!', 'success')
    return redirect(url_for('main.view_group', group_id=group_id))


@main_bp.route('/groups/<int:group_id>/leave', methods=['POST'])
@login_required
def leave_group(group_id):
    group = db.get_or_404(StudyGroup, group_id)
    if group.created_by == current_user.id:
        flash('The group creator cannot leave the group.', 'warning')
        return redirect(url_for('main.view_group', group_id=group.id))
    if current_user in group.members.all():
        # Leaving also withdraws the notes you shared with this group
        SharedNote.query.filter_by(group_id=group.id, shared_by=current_user.id).delete()
        group.members.remove(current_user)
        db.session.commit()
        flash(f'You left {group.name}.', 'info')
    return redirect(url_for('main.groups'))


@main_bp.route('/groups/<int:group_id>/unshare/<int:shared_id>', methods=['POST'])
@login_required
def unshare_note(group_id, shared_id):
    shared = SharedNote.query.filter_by(id=shared_id, group_id=group_id).first_or_404()
    if shared.shared_by != current_user.id:
        abort(403)
    db.session.delete(shared)
    db.session.commit()
    flash('Note removed from the group.', 'success')
    return redirect(url_for('main.view_group', group_id=group_id))
