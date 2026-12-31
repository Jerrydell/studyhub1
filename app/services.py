"""Scoring shared by the profile page and the leaderboard."""

from sqlalchemy import case, func

from app.extensions import db
from app.models import Note, Subject, User


def _score(notes, subjects, mastered):
    return notes * 10 + subjects * 5 + mastered * 20


def _stats_query():
    """One row per user with subject, note and mastered counts, in a single query."""
    mastered = func.coalesce(func.sum(case((Note.progress == 'mastered', 1), else_=0)), 0)
    return db.session.query(
        User.id, User.username,
        func.count(func.distinct(Subject.id)).label('subjects'),
        func.count(Note.id).label('notes'),
        mastered.label('mastered'),
    ).outerjoin(Subject, Subject.user_id == User.id
                ).outerjoin(Note, Note.subject_id == Subject.id
                            ).group_by(User.id, User.username)


def _entry(row):
    return {
        'username': row.username,
        'total_notes': row.notes,
        'total_subjects': row.subjects,
        'mastered': row.mastered,
        'score': _score(row.notes, row.subjects, row.mastered),
    }


def user_stats(user):
    return _entry(_stats_query().filter(User.id == user.id).one())


def leaderboard_entries(viewer_id):
    """Ranked entries for users who chose to take part."""
    rows = _stats_query().filter(User.leaderboard_opt_in.is_(True), User.is_suspended.is_(False)).all()
    entries = [{**_entry(row), 'is_me': row.id == viewer_id} for row in rows]
    entries.sort(key=lambda e: (-e['score'], e['username'].lower()))
    for rank, entry in enumerate(entries, start=1):
        entry['rank'] = rank
    return entries
