"""
Application Factory Pattern
This creates and configures the Flask application
"""

from flask import Flask, flash, redirect, render_template, request, jsonify
from sqlalchemy.pool import NullPool
from werkzeug.middleware.proxy_fix import ProxyFix
from config import config
from app.extensions import db, login_manager, migrate, csrf


def create_app(config_name='default', overrides=None):
    """
    Application factory function
    
    Args:
        config_name (str): Configuration to use ('development', 'production', 'testing')
    
    Returns:
        Flask app instance
    """
    
    # Create Flask app instance
    # public/ is served by Vercel's CDN; Flask serves the same files locally
    app = Flask(__name__, static_folder='../public/static', static_url_path='/static')
    
    # Load configuration
    app.config.from_object(config[config_name])
    app.config.update(overrides or {})

    weak_keys = {'dev-secret-key', 'dev-secret-key-change-in-production', 'local-development-only'}
    if config_name not in ('development', 'testing'):
        key = app.config.get('SECRET_KEY')
        if not key or key in weak_keys or len(key) < 32:
            raise RuntimeError('Set SECRET_KEY to a random value of at least 32 characters.')

    uri = app.config['SQLALCHEMY_DATABASE_URI']
    if config_name not in ('development', 'testing') and not uri.startswith('postgresql'):
        raise RuntimeError('Set DATABASE_URL to a PostgreSQL connection string.')
    if uri.startswith('postgresql'):
        # prepare_threshold=None is needed behind a transaction-mode pooler such as Neon's
        options = {'connect_args': {'prepare_threshold': None, 'connect_timeout': 10}}
        if app.config['DB_NULL_POOL']:
            options['poolclass'] = NullPool
        else:
            options['pool_pre_ping'] = True
        app.config.setdefault('SQLALCHEMY_ENGINE_OPTIONS', options)

    proxies = app.config['TRUSTED_PROXIES']
    if proxies:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxies, x_proto=proxies)
    
    # Initialize extensions with app
    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    
    # Configure Flask-Login
    login_manager.login_view = 'auth.login'  # Redirect to login page if not authenticated
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'info'  # Bootstrap alert category
    
    # User loader callback for Flask-Login
    from app.models import User
    
    @login_manager.user_loader
    def load_user(user_id):
        """Load user by ID for Flask-Login session management"""
        number, _, fingerprint = str(user_id).partition(':')
        user = db.session.get(User, int(number)) if number.isdigit() else None
        if user is not None and user.password_hash[-12:] != fingerprint:
            return None
        # A suspended account is signed out on its next request
        return None if user is None or user.is_suspended else user
    
    # Register blueprints
    from app.routes import main_bp, auth_bp
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    
    from app.security import set_security_headers
    from app.subject_emoji import subject_emoji
    app.add_template_filter(subject_emoji)
    from app.ai_service import AIError
    app.after_request(set_security_headers)

    @app.context_processor
    def platform_settings():
        from app.settings_store import get_setting
        return {'site_notice': get_setting('site_notice'),
                'leaderboard_on': get_setting('leaderboard_enabled') == '1'}

    @app.template_global()
    def subject_names():
        from app.models import Category
        return [c.name for c in Category.query.order_by(Category.name)]

    from app.cloudinary_client import delivery_url
    app.add_template_filter(delivery_url)

    @app.errorhandler(AIError)
    def ai_error(error):
        return jsonify({'error': str(error), 'result': str(error)}), 503

    @app.errorhandler(413)
    def too_large(error):
        flash('That upload is too large. Photos must be under 2MB.', 'warning')
        return redirect(request.path)

    # Register error handlers
    register_error_handlers(app)
    
    # Register custom filters
    register_filters(app)
        
    return app


def register_filters(app):
    """Register custom Jinja2 filters"""
    from app.models import utcnow
    
    @app.template_filter('timeago')
    def timeago_filter(dt):
        """Convert datetime to 'time ago' format"""
        if not dt:
            return ''
        
        now = utcnow()
        diff = now - dt
        
        seconds = diff.total_seconds()
        
        if seconds < 60:
            return 'just now'
        elif seconds < 3600:
            minutes = int(seconds / 60)
            return f'{minutes} minute{"s" if minutes != 1 else ""} ago'
        elif seconds < 86400:
            hours = int(seconds / 3600)
            return f'{hours} hour{"s" if hours != 1 else ""} ago'
        elif seconds < 604800:
            days = int(seconds / 86400)
            return f'{days} day{"s" if days != 1 else ""} ago'
        else:
            return dt.strftime('%B %d, %Y')
    
    @app.template_filter('formatnumber')
    def format_number(value):
        """Format number with commas"""
        try:
            return '{:,}'.format(int(value))
        except (ValueError, TypeError):
            return value


def register_error_handlers(app):
    """Register custom error handlers"""
    
    @app.errorhandler(404)
    def not_found_error(error):
        """Handle 404 errors"""
        return render_template('errors/404.html'), 404
    
    @app.errorhandler(403)
    def forbidden_error(error):
        """Handle 403 errors"""
        return render_template('errors/403.html'), 403
    
    @app.errorhandler(500)
    def internal_error(error):
        """Handle 500 errors"""
        db.session.rollback()  # Rollback any failed transactions
        return render_template('errors/500.html'), 500
