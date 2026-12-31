from app.extensions import db
from app.models.base import created_column, utcnow


def _author_key():
    """Keep the record when the admin's account is deleted."""
    return db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), index=True)


class Resource(db.Model):
    """A study source published by an admin: a link, a written note, or both."""
    __tablename__ = 'resources'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    subject = db.Column(db.String(100), nullable=False, index=True)
    url = db.Column(db.String(500), default='', nullable=False)
    body = db.Column(db.Text, default='', nullable=False)
    is_published = db.Column(db.Boolean, default=False, nullable=False, index=True)
    created_by = _author_key()
    created_at = created_column()
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class AdminAction(db.Model):
    """Activity log entry."""
    __tablename__ = 'admin_actions'

    id = db.Column(db.Integer, primary_key=True)
    admin_id = _author_key()
    action = db.Column(db.String(300), nullable=False)
    created_at = created_column()
    admin = db.relationship('User')


class AppSetting(db.Model):
    __tablename__ = 'app_settings'

    key = db.Column(db.String(50), primary_key=True)
    value = db.Column(db.String(200), nullable=False)
