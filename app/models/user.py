from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models.base import created_column


class User(UserMixin, db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = created_column()
    avatar_color = db.Column(db.String(7), default='#0d6efd', nullable=False)
    bio = db.Column(db.String(200), default='', nullable=False)
    profile_photo = db.Column(db.Text)
    leaderboard_opt_in = db.Column(db.Boolean, default=False, nullable=False)
    # 'student', 'admin' or 'owner'. The owner is set with SQL, never through the app.
    role = db.Column(db.String(10), default='student', server_default='student', nullable=False)
    is_suspended = db.Column(db.Boolean, default=False, server_default=db.false(), nullable=False)

    __table_args__ = (
        db.CheckConstraint("role IN ('student', 'admin', 'owner')", name='ck_users_role'),
    )

    subjects = db.relationship('Subject', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    exam_dates = db.relationship('ExamDate', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    notifications = db.relationship('Notification', backref='user', lazy='dynamic', cascade='all, delete-orphan')

    @property
    def is_owner(self):
        return self.role == 'owner'

    @property
    def is_admin(self):
        return self.role in ('admin', 'owner')

    @property
    def initials(self):
        return self.username[:2].upper()

    @property
    def unread_notifications_count(self):
        return self.notifications.filter_by(is_read=False).count()

    def get_id(self):
        # Part of the password hash, so a changed password ends older sessions
        return f'{self.id}:{self.password_hash[-12:]}'

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<User {self.username}>'


# Usernames and emails are unique regardless of capitalisation
db.Index('uq_users_username_lower', db.func.lower(User.username), unique=True)
db.Index('uq_users_email_lower', db.func.lower(User.email), unique=True)
