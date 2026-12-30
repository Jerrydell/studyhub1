"""
Entry point used by Vercel and the Flask CLI.
"""

import os

from dotenv import load_dotenv

# Must run before the app is imported, because config.py reads the environment on import
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))

from app import create_app  # noqa: E402

# Production unless a developer explicitly opts out
config_name = os.environ.get('APP_ENV') or 'production'

app = create_app(config_name)
