import secrets

from app.extensions import db
from app.models.base import created_column, owner_key, utcnow

# No 0/O, 1/I/L: codes are read aloud and typed on phones
CODE_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'


def new_code():
    return ''.join(secrets.choice(CODE_ALPHABET) for _ in range(6))


class Competition(db.Model):
    """A quiz a student hosts for others to take before a deadline."""
    __tablename__ = 'competitions'

    id = db.Column(db.Integer, primary_key=True)
    host_id = owner_key('users.id')
    title = db.Column(db.String(200), nullable=False)
    code = db.Column(db.String(6), nullable=False, unique=True, default=new_code)
    questions = db.Column(db.JSON, nullable=False)
    closes_at = db.Column(db.DateTime, nullable=False)
    created_at = created_column()

    host = db.relationship('User')
    entries = db.relationship('CompetitionEntry', cascade='all, delete-orphan')

    @property
    def is_open(self):
        return utcnow() < self.closes_at

    @property
    def closes_in(self):
        minutes = max(int((self.closes_at - utcnow()).total_seconds() // 60), 0)
        if minutes >= 2880:
            return f'{minutes // 1440} days'
        if minutes >= 120:
            return f'{minutes // 60} hours'
        return f'{minutes} minute{"" if minutes == 1 else "s"}'


class CompetitionEntry(db.Model):
    """One player's single attempt."""
    __tablename__ = 'competition_entries'
    __table_args__ = (db.UniqueConstraint('competition_id', 'user_id', name='uq_competition_player'),)

    id = db.Column(db.Integer, primary_key=True)
    competition_id = owner_key('competitions.id')
    user_id = owner_key('users.id')
    started_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    finished_at = db.Column(db.DateTime)
    score = db.Column(db.Integer)
    answers = db.Column(db.JSON)
    removed = db.Column(db.Boolean, default=False, nullable=False)

    player = db.relationship('User')

    @property
    def seconds(self):
        return int((self.finished_at - self.started_at).total_seconds()) if self.finished_at else None
