"""Opt-in leaderboard."""

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.routes import main_bp
from app.settings_store import get_setting
from app.services import leaderboard_entries


@main_bp.route('/leaderboard')
@login_required
def leaderboard():
    if get_setting('leaderboard_enabled') != '1':
        abort(404)
    return render_template('leaderboard.html', title='Leaderboard',
                           leaderboard=leaderboard_entries(current_user.id))


@main_bp.route('/leaderboard/participation', methods=['POST'])
@login_required
def leaderboard_participation():
    joining = request.form.get('join') == '1'
    current_user.leaderboard_opt_in = joining
    db.session.commit()
    flash('You are now on the leaderboard.' if joining
          else 'You have been removed from the leaderboard.', 'success')
    return redirect(url_for('main.leaderboard'))
