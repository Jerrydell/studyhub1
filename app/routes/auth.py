"""Auth routes."""
from flask import render_template, redirect, url_for, flash, request, session
from flask_login import login_user, logout_user, login_required, current_user
from app.extensions import db
from app.forms import RegistrationForm, LoginForm
from app.models import User
from app.security import is_safe_path, rate_limit
from app.mailer import mail_configured
from app.routes import auth_bp
from app.settings_store import get_setting


@auth_bp.route('/register', methods=['GET', 'POST'])
@rate_limit('register', 10, 3600)
def register():
    """
    User registration route
    
    GET: Display registration form
    POST: Process registration, create user, redirect to login
    """
    
    # Redirect if user is already logged in
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    
    if get_setting('registrations_open') != '1':
        flash('New sign-ups are closed for now.', 'warning')
        return redirect(url_for('auth.login'))

    form = RegistrationForm()
    
    if form.validate_on_submit():
        try:
            # Create new user instance
            user = User(
                username=form.username.data,
                email=form.email.data.lower()  # Store email in lowercase
            )
            user.set_password(form.password.data)
            
            # Add to database
            db.session.add(user)
            db.session.commit()
            
            # Success message
            flash('Congratulations! Your account has been created. You can now log in.', 'success')
            return redirect(url_for('auth.login'))
            
        except Exception as e:
            # Rollback on error
            db.session.rollback()
            flash('An error occurred during registration. Please try again.', 'danger')
            print(f"Registration error: {e}")  # Log for debugging
    
    return render_template('auth/register.html', form=form, title='Sign Up')


@auth_bp.route('/login', methods=['GET', 'POST'])
@rate_limit('login-ip', 30, 300)
@rate_limit('login-account', 5, 300, field='email')
def login():
    """
    User login route
    
    GET: Display login form
    POST: Authenticate user and create session
    """
    
    # Redirect if user is already logged in
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    
    form = LoginForm()
    
    if form.validate_on_submit():
        # Query user by email (case-insensitive)
        user = User.query.filter_by(email=form.email.data.lower()).first()
        
        # Validate user exists and password is correct
        if user is None or not user.check_password(form.password.data):
            flash('Invalid email or password. Please try again.', 'danger')
            return redirect(url_for('auth.login'))
        
        if user.is_suspended:
            flash('This account is suspended. Please contact the StudyHub team.', 'danger')
            return redirect(url_for('auth.login'))

        # Log user in (creates session)
        login_user(user, remember=form.remember_me.data)
        
        # Success message
        flash(f'Welcome back, {user.username}!', 'success')
        
        # Redirect to next page if exists, otherwise dashboard
        next_page = request.args.get('next') or session.pop('after_login', None)
        if not is_safe_path(next_page):
            # Only redirect within this site
            next_page = url_for('main.dashboard')
        
        return redirect(next_page)
    
    return render_template('auth/login.html', form=form, title='Login',
                           can_reset=mail_configured())


@auth_bp.route('/logout', methods=['POST'])
@login_required
def logout():
    """
    User logout route
    Destroys session and redirects to home
    """
    logout_user()
    flash('You have been logged out successfully.', 'info')
    return redirect(url_for('main.index'))
