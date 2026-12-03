"""Cloud Run / gunicorn の入口: gunicorn mmcloud.wsgi:app"""
import logging

from .web.app import create_app

logging.basicConfig(level=logging.INFO)
app = create_app()
