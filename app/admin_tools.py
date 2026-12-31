"""Access rules and helpers for the admin panel."""

from functools import wraps

from flask import abort
from flask_login import current_user

from app.extensions import db
from app.models import AdminAction
from app.settings_store import get_setting

def admin_required(view):
    """Everyone who is not an admin is told the page does not exist."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not (current_user.is_authenticated and current_user.is_admin):
            abort(404)
        return view(*args, **kwargs)
    return wrapped


def record(action):
    """Add a log entry; the caller commits it together with the change."""
    db.session.add(AdminAction(admin_id=current_user.id, action=action[:300]))


def ai_daily_limit():
    return int(get_setting('ai_daily_limit'))
