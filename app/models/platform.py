from app.extensions import db
from app.models.base import created_column, owner_key, utcnow


def _person(**kwargs):
    """A user reference that survives the account being deleted."""
    return db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), index=True, **kwargs)


class Category(db.Model):
    """The shared list of academic subjects used by sources, quizzes and past papers."""
    __tablename__ = 'categories'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)


class PastPaper(db.Model):
    __tablename__ = 'past_papers'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    subject = db.Column(db.String(100), nullable=False, index=True)
    exam_type = db.Column(db.String(50), nullable=False, index=True)
    year = db.Column(db.Integer, nullable=False, index=True)
    paper = db.Column(db.String(50), default='', nullable=False)
    description = db.Column(db.Text, default='', nullable=False)
    is_published = db.Column(db.Boolean, default=False, nullable=False, index=True)
    created_by = _person()
    created_at = created_column()
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    pages = db.relationship('PaperImage', order_by='PaperImage.position, PaperImage.id',
                            cascade='all, delete-orphan')


class PaperImage(db.Model):
    """One page. The picture lives in Cloudinary; only its identifiers are stored here."""
    __tablename__ = 'paper_images'

    id = db.Column(db.Integer, primary_key=True)
    paper_id = owner_key('past_papers.id')
    position = db.Column(db.Integer, default=0, nullable=False)
    public_id = db.Column(db.String(255), nullable=False, unique=True)
    url = db.Column(db.String(500), nullable=False)
    width = db.Column(db.Integer, default=0, nullable=False)
    height = db.Column(db.Integer, default=0, nullable=False)


class AIRequest(db.Model):
    """One AI call, for the usage and error reports. No prompt or reply text is kept."""
    __tablename__ = 'ai_requests'

    id = db.Column(db.Integer, primary_key=True)
    user_id = _person()
    feature = db.Column(db.String(60), nullable=False)
    model = db.Column(db.String(100), default='', nullable=False)
    ok = db.Column(db.Boolean, nullable=False)
    error = db.Column(db.String(200), default='', nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)


class Report(db.Model):
    __tablename__ = 'reports'

    id = db.Column(db.Integer, primary_key=True)
    user_id = _person()
    kind = db.Column(db.String(30), nullable=False)
    page = db.Column(db.String(300), default='', nullable=False)
    message = db.Column(db.String(1000), nullable=False)
    status = db.Column(db.String(10), default='open', nullable=False, index=True)
    resolution = db.Column(db.String(500), default='', nullable=False)
    resolved_by = _person()
    resolved_at = db.Column(db.DateTime)
    created_at = created_column()

    reporter = db.relationship('User', foreign_keys=[user_id])


class Announcement(db.Model):
    __tablename__ = 'announcements'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    message = db.Column(db.String(300), nullable=False)
    audience = db.Column(db.String(10), default='all', nullable=False)  # all, group or user
    target_id = db.Column(db.Integer)
    is_published = db.Column(db.Boolean, default=False, nullable=False)
    created_by = _person()
    created_at = created_column()
