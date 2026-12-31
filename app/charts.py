"""Daily counts for the admin graphs."""

from collections import Counter
from datetime import timedelta

from app.extensions import db
from app.models import utcnow


def daily_counts(column, days=14):
    """[(label, count)] for each of the last `days` days, oldest first."""
    start = (utcnow() - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    counts = Counter(value.date() for value in
                     db.session.scalars(db.select(column).where(column >= start)))
    dates = [(start + timedelta(days=i)).date() for i in range(days)]
    return [(d.strftime('%d %b'), counts[d]) for d in dates]
