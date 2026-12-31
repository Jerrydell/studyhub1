from app.extensions import db
from app.models.base import created_column, owner_key, utcnow

# Sources an admin has sent to study groups
group_resources = db.Table(
    'group_resources',
    db.Column('group_id', db.Integer, db.ForeignKey('study_groups.id', ondelete='CASCADE'), primary_key=True),
    db.Column('resource_id', db.Integer, db.ForeignKey('resources.id', ondelete='CASCADE'),
              primary_key=True, index=True),
    db.Column('created_at', db.DateTime, default=utcnow, nullable=False),
)


class Quiz(db.Model):
    __tablename__ = 'quizzes'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    subject = db.Column(db.String(100), nullable=False)
    is_published = db.Column(db.Boolean, default=False, nullable=False, index=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), index=True)
    created_at = created_column()
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    questions = db.relationship('QuizQuestion', order_by='QuizQuestion.position',
                                cascade='all, delete-orphan')
    attempts = db.relationship('QuizAttempt', backref='quiz', cascade='all, delete-orphan')


class QuizQuestion(db.Model):
    __tablename__ = 'quiz_questions'

    id = db.Column(db.Integer, primary_key=True)
    quiz_id = owner_key('quizzes.id')
    position = db.Column(db.Integer, nullable=False)
    prompt = db.Column(db.String(500), nullable=False)
    options = db.Column(db.JSON, nullable=False)
    correct = db.Column(db.Integer, nullable=False)
    explanation = db.Column(db.String(500), default='', nullable=False)


class QuizAttempt(db.Model):
    __tablename__ = 'quiz_attempts'

    id = db.Column(db.Integer, primary_key=True)
    quiz_id = owner_key('quizzes.id')
    user_id = owner_key('users.id')
    score = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Integer, nullable=False)
    created_at = created_column()
