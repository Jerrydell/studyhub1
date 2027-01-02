from app.extensions import db
from app.models.base import created_column, owner_key, utcnow


class TutorChat(db.Model):
    __tablename__ = 'tutor_chats'

    id = db.Column(db.Integer, primary_key=True)
    user_id = owner_key('users.id')
    title = db.Column(db.String(60), nullable=False)
    messages = db.Column(db.JSON, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class ExamMock(db.Model):
    """A practice paper drafted for one exam date."""
    __tablename__ = 'exam_mocks'

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey('exam_dates.id', ondelete='CASCADE'),
                        nullable=False, unique=True)
    questions = db.Column(db.JSON, nullable=False)
    answers = db.Column(db.JSON)
    score = db.Column(db.Integer)
    created_at = created_column()


class PodcastScript(db.Model):
    """A spoken-style explanation of one part of a note, saved so it is written once."""
    __tablename__ = 'podcast_scripts'
    __table_args__ = (db.UniqueConstraint('note_id', 'part_hash', name='uq_podcast_part'),)

    id = db.Column(db.Integer, primary_key=True)
    note_id = owner_key('notes.id')
    part_hash = db.Column(db.String(64), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = created_column()
