"""What a student knows, worked out from their answers. No AI calls here."""

import hashlib
from datetime import timedelta

from app.extensions import db
from app.models import AnswerLog, DailyTest, ReviewItem, utcnow

REVIEW_GAPS = (1, 3, 7)  # days until a missed question returns; mastered after three right answers
RECENT = 10


def today():
    return utcnow().date()


def question_key(question):
    return hashlib.sha256(question['prompt'].strip().lower().encode()).hexdigest()


def record(user_id, source, items):
    """items: [(question with subject and topic, chosen index or None)]. Caller commits."""
    for question, chosen in items:
        correct = chosen == question['correct']
        subject = (question.get('subject') or 'General')[:100]
        topic = (question.get('topic') or subject)[:200]
        db.session.add(AnswerLog(user_id=user_id, subject=subject, topic=topic,
                                 source=source, correct=correct))
        key = question_key(question)
        item = ReviewItem.query.filter_by(user_id=user_id, key=key).first()
        if not correct:
            if item is None:
                item = ReviewItem(user_id=user_id, key=key)
                db.session.add(item)
            item.question = {**question, 'subject': subject, 'topic': topic}
            item.streak, item.due_on = 0, today() + timedelta(days=REVIEW_GAPS[0])
        elif item is not None and item.due_on <= today():
            item.streak += 1
            if item.streak >= len(REVIEW_GAPS):
                db.session.delete(item)
            else:
                item.due_on = today() + timedelta(days=REVIEW_GAPS[item.streak])
        db.session.flush()


def topics(user_id):
    """[{subject, topic, percent, answered, level}], weakest first."""
    rows = AnswerLog.query.filter_by(user_id=user_id).order_by(AnswerLog.id.desc()).limit(500)
    found = {}
    for row in rows:
        marks = found.setdefault((row.subject, row.topic), [])
        if len(marks) < RECENT:
            marks.append(row.correct)
    result = []
    for (subject, topic), marks in found.items():
        percent = round(100 * sum(marks) / len(marks))
        if percent < 50:
            level = 'weak'
        elif percent >= 80 and len(marks) >= 3:
            level = 'strong'
        else:
            level = 'improving'
        result.append({'subject': subject, 'topic': topic, 'percent': percent,
                       'answered': len(marks), 'level': level})
    return sorted(result, key=lambda t: (t['percent'], t['topic']))


def _active_days(user_id):
    since = utcnow() - timedelta(days=400)
    return {row.date() for row in db.session.scalars(
        db.select(AnswerLog.created_at).where(AnswerLog.user_id == user_id,
                                              AnswerLog.created_at >= since))}


def streak(user_id):
    """Days in a row with practice, counting back from today or yesterday."""
    days = _active_days(user_id)
    day = today() if today() in days else today() - timedelta(days=1)
    count = 0
    while day in days:
        count, day = count + 1, day - timedelta(days=1)
    return count


def progress(user_id, days=14):
    """[(label, percent correct or None, answers)] oldest first."""
    start = today() - timedelta(days=days - 1)
    marks = {}
    for created, correct in db.session.execute(
            db.select(AnswerLog.created_at, AnswerLog.correct).where(AnswerLog.user_id == user_id)):
        if created.date() >= start:
            marks.setdefault(created.date(), []).append(correct)
    result = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        values = marks.get(day, [])
        percent = round(100 * sum(values) / len(values)) if values else None
        result.append((day.strftime('%d %b'), percent, len(values)))
    return result


def due_reviews(user_id):
    return ReviewItem.query.filter(ReviewItem.user_id == user_id,
                                   ReviewItem.due_on <= today()).order_by(ReviewItem.due_on)


def plan(user):
    """Today's to-do list, from simple rules."""
    steps = []
    test = DailyTest.query.filter_by(user_id=user.id, day=today()).first()
    if test is None or test.score is None:
        steps.append(('🧪', 'Take today’s 5-question test', 'main.daily_test', {}))
    due = due_reviews(user.id).count()
    if due:
        steps.append(('🔁', f'Review {due} question{"" if due == 1 else "s"} you missed',
                      'main.review', {}))
    weak = [t for t in topics(user.id) if t['level'] == 'weak']
    if weak:
        steps.append(('📖', f'Learn “{weak[0]["topic"]}” again (you scored {weak[0]["percent"]}%)',
                      'main.coach', {'topic': weak[0]['topic'], 'subject': weak[0]['subject']}))
    exam = user.exam_dates.filter_by().order_by(None)
    upcoming = [e for e in exam if 0 <= (e.exam_date.date() - today()).days <= 14]
    if upcoming:
        nearest = min(upcoming, key=lambda e: e.exam_date)
        days = (nearest.exam_date.date() - today()).days
        when = 'today' if days == 0 else f'in {days} day{"" if days == 1 else "s"}'
        if days <= 3:
            steps.insert(0, ('📝', f'{nearest.subject_name} exam {when}: practise now',
                             'main.exam_mock', {'exam_id': nearest.id}))
        else:
            steps.append(('📅', f'{nearest.subject_name} exam {when}: try a past question',
                          'main.papers', {}))
    return steps
