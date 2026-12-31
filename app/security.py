"""Security helpers: redirects, input checks, headers and rate limiting."""

import hashlib
import re
from datetime import timedelta
from functools import wraps
from urllib.parse import urlsplit

from flask import current_app, flash, jsonify, redirect, request
from flask_login import current_user

from app.admin_tools import ai_daily_limit
from app.extensions import db
from app.models import RateLimitHit, utcnow

HEX_COLOR = re.compile(r'#[0-9a-fA-F]{6}')


def is_safe_path(target):
    """True only for a path on this site, such as /dashboard."""
    if not target or not target.startswith('/') or target.startswith('//'):
        return False
    # Browsers treat backslashes as slashes and drop control characters
    if '\\' in target or any(ord(ch) < 32 for ch in target):
        return False
    parts = urlsplit(target)
    return not parts.scheme and not parts.netloc


def clean_color(value, default):
    return value if isinstance(value, str) and HEX_COLOR.fullmatch(value) else default


def json_body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _over_limit(key, limit, seconds):
    """Record a hit and report whether the key is over its limit (database-backed,
    so it still works across serverless instances)."""
    digest = hashlib.sha256(key.encode()).hexdigest()
    now = utcnow()
    cutoff = now - timedelta(seconds=seconds)
    # Drop anything older than the longest window so the table stays small
    RateLimitHit.query.filter(RateLimitHit.created_at < now - timedelta(days=1)).delete()
    hits = RateLimitHit.query.filter(RateLimitHit.key == digest)
    hits.filter(RateLimitHit.created_at < cutoff).delete()
    over = hits.count() >= limit
    if not over:
        db.session.add(RateLimitHit(key=digest))
    db.session.commit()
    return over


AI_TOTAL = 'ai-total'


def ai_requests_last_day():
    digest = hashlib.sha256(AI_TOTAL.encode()).hexdigest()
    return RateLimitHit.query.filter(
        RateLimitHit.key == digest,
        RateLimitHit.created_at >= utcnow() - timedelta(days=1),
    ).count()


def rate_limit(scope, limit, seconds, by='ip', field=None, form=False):
    """Limit POST requests per signed-in user or per IP (optionally plus a form field)."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if request.method == 'POST' and current_app.config['RATELIMIT_ENABLED']:
                who = current_user.get_id() if by == 'user' else request.remote_addr
                if field:
                    who = f"{who}:{request.form.get(field, '').strip().lower()}"
                message = None
                if _over_limit(f'{scope}:{who}', limit, seconds):
                    message = 'Too many attempts. Please wait a few minutes and try again.'
                elif scope == 'ai':
                    if _over_limit(f'ai-day:{who}', ai_daily_limit(), 86400):
                        message = "You have used today's AI requests. Try again tomorrow."
                    else:
                        _over_limit(AI_TOTAL, 10**9, 86400)  # counted for the admin overview
                if message:
                    if by == 'user' and not form:
                        return jsonify({'error': message, 'result': message}), 429
                    flash(message, 'warning')
                    return redirect(safe_referrer(request.path))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def _same_host(url):
    return bool(url) and urlsplit(url).netloc == request.host


def safe_referrer(fallback):
    return request.referrer if _same_host(request.referrer) else fallback


def set_security_headers(response):
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'DENY')
    response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    response.headers.setdefault(
        'Content-Security-Policy',
        "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'")
    if current_app.config['SESSION_COOKIE_SECURE']:
        response.headers.setdefault('Strict-Transport-Security', 'max-age=31536000')
    return response
