import os
from datetime import timedelta

basedir = os.path.abspath(os.path.dirname(__file__))


def normalise_db_url(url):
    """Point PostgreSQL URLs at the psycopg 3 driver, keeping options such as sslmode."""
    for prefix in ('postgres://', 'postgresql://'):
        if url.startswith(prefix):
            return 'postgresql+psycopg://' + url[len(prefix):]
    return url


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY')
    SQLALCHEMY_DATABASE_URI = normalise_db_url(os.environ.get('DATABASE_URL') or '')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    SESSION_COOKIE_SECURE = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    REMEMBER_COOKIE_DURATION = timedelta(days=30)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = 'Lax'
    REMEMBER_COOKIE_SECURE = False
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None
    MAX_CONTENT_LENGTH = 3 * 1024 * 1024
    RATELIMIT_ENABLED = True
    # Number of reverse proxies in front of the app (Vercel uses one)
    TRUSTED_PROXIES = 0
    # Serverless instances should not keep their own connection pool
    DB_NULL_POOL = False


class DevelopmentConfig(Config):
    DEBUG = True
    SECRET_KEY = Config.SECRET_KEY or 'local-development-only'
    SQLALCHEMY_DATABASE_URI = (Config.SQLALCHEMY_DATABASE_URI
                               or 'sqlite:///' + os.path.join(basedir, 'studyhub.db'))


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True
    TRUSTED_PROXIES = int(os.environ.get('TRUSTED_PROXIES', '1'))
    DB_NULL_POOL = True


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = 'testing-only'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': ProductionConfig
}
