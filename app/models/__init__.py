"""Database models. Import from here: `from app.models import User`."""

from app.models.admin import AdminAction, AppSetting, Resource
from app.models.base import utcnow
from app.models.coach import (
    AnswerLog, DailyTest, Lesson, NoteQuestions, PageExplanation, ReviewItem
)
from app.models.competition import Competition, CompetitionEntry
from app.models.content import Note, Subject
from app.models.exam import ExamDate
from app.models.platform import (
    AIRequest, Announcement, Category, PaperImage, PastPaper, Report
)
from app.models.quiz import Quiz, QuizAttempt, QuizQuestion, group_resources
from app.models.social import Notification, SharedNote, StudyGroup, group_members
from app.models.study_aids import ExamMock, PodcastScript, TutorChat
from app.models.system import RateLimitHit
from app.models.user import User

__all__ = [
    'ExamMock', 'PodcastScript', 'TutorChat',
    'AnswerLog', 'DailyTest', 'Lesson', 'NoteQuestions', 'PageExplanation', 'ReviewItem',
    'Competition', 'CompetitionEntry',
    'AIRequest', 'Announcement', 'Category', 'PaperImage', 'PastPaper', 'Report',
    'Quiz', 'QuizAttempt', 'QuizQuestion', 'group_resources',
    'AdminAction', 'AppSetting', 'Resource',
    'ExamDate', 'Note', 'Notification', 'RateLimitHit', 'SharedNote',
    'StudyGroup', 'Subject', 'User', 'group_members', 'utcnow',
]
