from app.extensions import db
from app.models.base import created_column, owner_key, utcnow


class ExamDate(db.Model):
    __tablename__ = 'exam_dates'

    id = db.Column(db.Integer, primary_key=True)
    subject_name = db.Column(db.String(100), nullable=False)
    exam_date = db.Column(db.DateTime, nullable=False)
    notes = db.Column(db.Text)
    user_id = owner_key('users.id')
    created_at = created_column()

    @property
    def days_remaining(self):
        delta = self.exam_date - utcnow()
        return max(0, delta.days)

    @property
    def is_urgent(self):
        return self.days_remaining <= 7

    def __repr__(self):
        return f'<ExamDate {self.subject_name}>'
