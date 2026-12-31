from app.extensions import db
from app.plain_text import plain_text
from app.models.base import created_column, owner_key, utcnow


class Subject(db.Model):
    __tablename__ = 'subjects'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    color = db.Column(db.String(7), default='#0d6efd', nullable=False)
    user_id = owner_key('users.id')
    created_at = created_column()

    notes = db.relationship('Note', backref='subject', lazy='dynamic', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<Subject {self.name}>'

    @property
    def note_count(self):
        return self.notes.count()

    @property
    def mastered_count(self):
        return self.notes.filter_by(progress='mastered').count()

    @property
    def progress_percent(self):
        total = self.note_count
        if total == 0:
            return 0
        return int((self.mastered_count / total) * 100)


class Note(db.Model):
    __tablename__ = 'notes'
    __table_args__ = (
        db.CheckConstraint("progress IN ('unread', 'reading', 'mastered')", name='ck_notes_progress'),
    )

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    is_pinned = db.Column(db.Boolean, default=False, nullable=False)
    progress = db.Column(db.String(20), default="unread", nullable=False)
    color = db.Column(db.String(7), default="#ffffff", nullable=False)  # Note background color
    subject_id = owner_key('subjects.id')
    created_at = created_column()
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    shares = db.relationship('SharedNote', backref='note', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<Note {self.title}>'

    @property
    def preview(self):
        text = plain_text(self.content)
        return text[:100] + '...' if len(text) > 100 else text

    @property
    def progress_badge(self):
        badges = {
            'unread': ('secondary', '📖 Unread'),
            'reading': ('warning', '📝 In Progress'),
            'mastered': ('success', '✅ Mastered')
        }
        return badges.get(self.progress, ('secondary', 'Unread'))
