"""
Flask extensions initialization
Extensions are created here but initialized in the application factory
This prevents circular imports and follows Flask best practices
"""

from sqlalchemy import event
from sqlalchemy.engine import Engine

from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect

# Initialize extensions (without app binding)
db = SQLAlchemy()
login_manager = LoginManager()
migrate = Migrate()
csrf = CSRFProtect()


@event.listens_for(Engine, 'connect')
def _sqlite_foreign_keys(connection, _record):
    """SQLite ignores ON DELETE rules unless asked; PostgreSQL always applies them."""
    if type(connection).__module__.startswith('sqlite3'):
        connection.execute('PRAGMA foreign_keys=ON')
