"""
Ajustes para los tests: SQLite en memoria y claves de prueba, sin .env ni MariaDB.

    python manage.py test --settings=core.settings_test
"""
import os

os.environ.update(
    SECRET_KEY='solo-para-tests-' + 'x' * 40,
    FLAG_SECRET='secreto-solo-para-tests',
    DEBUG='False',
    NUM_PROXIES='1',
    DB_NAME='', DB_USER='', DB_PASSWORD='',
)

from .settings import *  # noqa: E402,F401,F403

DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}}

# Cifrado rápido solo aquí: el de producción es lento a propósito y cada test crea usuarios
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
