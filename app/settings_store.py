"""Settings changed from the admin panel, with their defaults."""

from app.extensions import db
from app.models import AppSetting

AI_FEATURES = {
    'ai_summarize': 'Summaries', 'ai_quiz': 'Note quizzes', 'ai_explain': 'Explanations',
    'ai_improve': 'Note suggestions', 'ai_chat': 'Chat with a note', 'ai_study_plan': 'Study plan',
    'generate_flashcards': 'Flashcards', 'generate_mindmap': 'Mind maps',
    'ai_suggest_exams': 'Exam suggestions', 'ai_generate_note': 'AI note generator',
    'ai_chat_followup': 'Follow-up chat', 'competition_draft': 'Competition drafts',
    'tutor_ask': 'Tutor chat', 'daily_test': 'Daily test questions', 'make_lesson': 'Lessons',
    'explain_page': 'Explain a past question',
    'exam_mock': 'Exam mock questions', 'podcast_script': 'Podcast scripts',
}
LEVELS = {'jhs': 'Junior High', 'shs': 'SHS / WASSCE', 'tertiary': 'Tertiary'}
LENGTHS = {'short': 'Short', 'medium': 'Medium', 'detailed': 'Detailed'}

DEFAULTS = {
    'ai_daily_limit': '15', 'ai_global_limit': '45', 'ai_level': 'shs', 'ai_length': 'short', 'ai_style': '',
    'ai_models': '', 'ai_disabled': '',
    'registrations_open': '1', 'leaderboard_enabled': '1', 'site_notice': '',
}


def get_setting(key):
    row = db.session.get(AppSetting, key)
    return row.value if row else DEFAULTS[key]


def set_setting(key, value):
    db.session.merge(AppSetting(key=key, value=value))
