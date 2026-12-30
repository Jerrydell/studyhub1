from datetime import datetime, timezone

from app.extensions import db


def utcnow():
    """Current time in UTC, stored without a timezone."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def owner_key(target, **kwargs):
    """Indexed foreign key whose rows are removed with the row they belong to."""
    kwargs.setdefault('nullable', False)
    kwargs.setdefault('index', True)
    return db.Column(db.Integer, db.ForeignKey(target, ondelete='CASCADE'), **kwargs)


def created_column():
    return db.Column(db.DateTime, default=utcnow, nullable=False)
