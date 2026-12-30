from app.extensions import db
from app.models.base import utcnow


class RateLimitHit(db.Model):
    """One counted attempt, used for rate limiting."""
    __tablename__ = 'rate_limit_hits'

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(64), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
