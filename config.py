import os
from datetime import timedelta

basedir = os.path.abspath(os.path.dirname(__file__))


def get_db_url():
    url = os.environ.get('DATABASE_URL') or \
        'sqlite:///' + os.path.join(basedir, 'studyhub.db')
    if 'postgres' in url:
        url = url.split('?')[0]
        if url.startswith('postgres://'):
            url = url.replace('postgres://', 'postgresql+pg8000://', 1)
        elif url.startswith('postgresql://'):
            url = url.replace('postgresql://', 'postgresql+pg8000://', 1)
    return url


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY')
    SQLALCHEMY_DATABASE_URI = get_db_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    SESSION_COOKIE_SECURE = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None
    REMEMBER_COOKIE_DURATION = timedelta(days=30)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = 'Lax'
    REMEMBER_COOKIE_SECURE = False
    MAX_CONTENT_LENGTH = 3 * 1024 * 1024
    RATELIMIT_ENABLED = True
    # Number of reverse proxies in front of the app (Vercel and Railway use one)
    TRUSTED_PROXIES = 0


class DevelopmentConfig(Config):
    DEBUG = True
    SECRET_KEY = Config.SECRET_KEY or 'local-development-only'


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True
    TRUSTED_PROXIES = int(os.environ.get('TRUSTED_PROXIES', '1'))


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = 'testing-only'
    RATELIMIT_ENABLED = False
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    WTF_CSRF_ENABLED = False


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': ProductionConfig
}
