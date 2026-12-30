"""Who may open a note."""

from app.models import SharedNote, group_members


def group_share_for(note, user):
    """The share that lets this user study someone else's note, or None."""
    return SharedNote.query.join(
        group_members, group_members.c.group_id == SharedNote.group_id
    ).filter(
        SharedNote.note_id == note.id, group_members.c.user_id == user.id
    ).first()


def can_study(note, user):
    """Read a note and use study tools on it: its owner, or a group it is shared with.
    Changing a note stays with its owner."""
    return note.subject.user_id == user.id or group_share_for(note, user) is not None
