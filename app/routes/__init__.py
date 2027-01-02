"""
Blueprints. Each module in this package registers its routes on one of them.
"""

from flask import Blueprint

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')
main_bp = Blueprint('main', __name__)

from app.routes import (  # noqa: E402,F401
    account, admin, admin_manage, admin_papers, ai, auth, coach, compete, exam_mock, exams, groups, leaderboard, library, main, notes, papers, password, podcast, quizzes, subjects, tutor
)
