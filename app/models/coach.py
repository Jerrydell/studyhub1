from app.extensions import db
from app.models.base import created_column, owner_key, utcnow


class AnswerLog(db.Model):
    """One answered question: the record that strengths and weaknesses come from."""
    __tablename__ = 'answer_log'

    id = db.Column(db.Integer, primary_key=True)
    user_id = owner_key('users.id')
    subject = db.Column(db.String(100), nullable=False)
    topic = db.Column(db.String(200), nullable=False)
    source = db.Column(db.String(10), nullable=False)  # quiz, daily or lesson
    correct = db.Column(db.Boolean, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)


class ReviewItem(db.Model):
    """The mistake bank: a missed question that comes back until it is mastered."""
    __tablename__ = 'review_items'
    __table_args__ = (db.UniqueConstraint('user_id', 'key', name='uq_review_question'),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = owner_key('users.id')
    key = db.Column(db.String(64), nullable=False)
    question = db.Column(db.JSON, nullable=False)
    streak = db.Column(db.Integer, default=0, nullable=False)
    due_on = db.Column(db.Date, nullable=False)


class NoteQuestions(db.Model):
    """Questions made from a note, kept so the AI is not asked twice."""
    __tablename__ = 'note_questions'

    id = db.Column(db.Integer, primary_key=True)
    note_id = db.Column(db.Integer, db.ForeignKey('notes.id', ondelete='CASCADE'),
                        nullable=False, unique=True)
    content_hash = db.Column(db.String(64), nullable=False)
    questions = db.Column(db.JSON, nullable=False)


class DailyTest(db.Model):
    __tablename__ = 'daily_tests'
    __table_args__ = (db.UniqueConstraint('user_id', 'day', name='uq_daily_test'),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = owner_key('users.id')
    day = db.Column(db.Date, nullable=False)
    questions = db.Column(db.JSON, nullable=False)
    answers = db.Column(db.JSON)
    score = db.Column(db.Integer)
    created_at = created_column()


class Lesson(db.Model):
    __tablename__ = 'lessons'

    id = db.Column(db.Integer, primary_key=True)
    user_id = owner_key('users.id')
    subject = db.Column(db.String(100), nullable=False)
    topic = db.Column(db.String(200), nullable=False)
    body = db.Column(db.Text, nullable=False)
    questions = db.Column(db.JSON, nullable=False)
    created_at = created_column()


class PageExplanation(db.Model):
    """A saved explanation of a past-paper page, shared by everyone who asks the same thing."""
    __tablename__ = 'page_explanations'
    __table_args__ = (db.UniqueConstraint('image_id', 'question', name='uq_page_question'),)

    id = db.Column(db.Integer, primary_key=True)
    image_id = owner_key('paper_images.id')
    question = db.Column(db.String(20), default='', nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = created_column()
