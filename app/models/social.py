import secrets
import string

from app.extensions import db
from app.models.base import created_column, owner_key, utcnow

group_members = db.Table(
    'group_members',
    db.Column('user_id', db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
    db.Column('group_id', db.Integer, db.ForeignKey('study_groups.id', ondelete='CASCADE'),
              primary_key=True, index=True),
    db.Column('joined_at', db.DateTime, default=utcnow, nullable=False),
)


class StudyGroup(db.Model):
    __tablename__ = 'study_groups'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    invite_code = db.Column(db.String(8), unique=True, nullable=False)
    created_by = owner_key('users.id')
    created_at = created_column()

    creator = db.relationship('User', foreign_keys=[created_by])
    members = db.relationship('User', secondary=group_members, lazy='dynamic')
    shared_notes = db.relationship('SharedNote', backref='group', lazy='dynamic', cascade='all, delete-orphan')

    @staticmethod
    def generate_invite_code():
        alphabet = string.ascii_uppercase + string.digits
        return ''.join(secrets.choice(alphabet) for _ in range(8))

    @property
    def member_count(self):
        return self.members.count()

    def __repr__(self):
        return f'<StudyGroup {self.name}>'


class SharedNote(db.Model):
    __tablename__ = 'shared_notes'
    __table_args__ = (db.UniqueConstraint('note_id', 'group_id', name='uq_shared_note_group'),)

    id = db.Column(db.Integer, primary_key=True)
    note_id = owner_key('notes.id')
    group_id = owner_key('study_groups.id')
    shared_by = owner_key('users.id')
    shared_at = created_column()

    sharer = db.relationship('User')

    def __repr__(self):
        return f'<SharedNote {self.note_id}>'


class Notification(db.Model):
    __tablename__ = 'notifications'

    # Set for announcements, so editing or withdrawing one updates what users see
    announcement_id = db.Column(
        db.Integer, db.ForeignKey('announcements.id', ondelete='CASCADE',
                                  name='fk_notifications_announcement'), index=True)

    id = db.Column(db.Integer, primary_key=True)
    user_id = owner_key('users.id')
    title = db.Column(db.String(100), nullable=False)
    message = db.Column(db.String(300), nullable=False)
    icon = db.Column(db.String(10), default='🔔', nullable=False)
    link = db.Column(db.String(200), default='', nullable=False)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = created_column()

    def __repr__(self):
        return f'<Notification {self.title}>'
