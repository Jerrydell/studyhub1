"""
Local development server: python run.py
"""

from wsgi import app, config_name

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=config_name == 'development')
