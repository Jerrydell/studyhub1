"""Password reset by email."""

from flask import abort, current_app, flash, redirect, render_template, request, url_for
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import func

from app.extensions import db
from app.mailer import mail_configured, send_mail, site_url
from app.models import User
from app.routes import auth_bp
from app.security import rate_limit

LINK_SECONDS = 3600


def _signer():
    return URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt='password-reset')


def reset_token(user):
    # Includes part of the current password hash, so a link stops working once used
    return _signer().dumps([user.id, user.password_hash[-16:]])


def _user_for(token):
    try:
        user_id, fingerprint = _signer().loads(token, max_age=LINK_SECONDS)
    except (BadSignature, ValueError, TypeError):
        return None
    user = db.session.get(User, user_id)
    if user is None or user.is_suspended or user.password_hash[-16:] != fingerprint:
        return None
    return user


@auth_bp.route('/forgot', methods=['GET', 'POST'])
@rate_limit('forgot-ip', 10, 3600)
@rate_limit('forgot-account', 3, 3600, field='email')
def forgot_password():
    if not mail_configured():
        abort(404)
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        user = User.query.filter(func.lower(User.email) == email).first()
        if user and not user.is_suspended:
            link = site_url() + url_for('auth.reset_with_token', token=reset_token(user))
            send_mail(user.email, 'Reset your StudyHub password',
                      f'Hello {user.username},\n\nOpen this link within one hour to choose a new '
                      f'password:\n{link}\n\nIf you did not ask for this, ignore this email.')
        # The same answer either way, so nobody can find out who has an account
        flash('If that address has an account, a reset link is on its way. Check spam too.', 'info')
        return redirect(url_for('auth.login'))
    return render_template('auth/forgot.html')


@auth_bp.route('/reset/<token>', methods=['GET', 'POST'])
@rate_limit('reset', 10, 3600)
def reset_with_token(token):
    user = _user_for(token)
    if user is None:
        flash('That reset link is invalid or has expired. Ask for a new one.', 'danger')
        return redirect(url_for('auth.login'))
    if request.method == 'POST':
        password = request.form.get('password', '')
        if not 8 <= len(password) <= 128 or password != request.form.get('confirm'):
            flash('Use 8 to 128 characters and type the same password twice.', 'danger')
        else:
            user.set_password(password)
            db.session.commit()
            flash('Password changed. You can log in now.', 'success')
            return redirect(url_for('auth.login'))
    return render_template('auth/reset.html')
