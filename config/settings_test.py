"""
GhostWire Photo - Test Settings
===============================
Configurações para testes - usa cache local em memória ao invés de Redis.
"""
from .settings import *

# Override para testes - usa dummy cache (sem operações reais)
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.dummy.DummyCache',
    },
    'ratelimit': {
        'BACKEND': 'django.core.cache.backends.dummy.DummyCache',
    }
}

# Celery - usa broker em memória para testes
CELERY_BROKER_URL = 'memory://'
CELERY_RESULT_BACKEND = 'cache+memory://'
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TASK_STORE_EAGER_RESULT = True

# Mock para não processar tasks de preview em testes
import os
os.environ['CELERY_ALWAYS_EAGER'] = 'true'

# Desabilita signals de foto em testes para evitar erros de arquivo
DISABLE_PHOTO_SIGNALS = True

# Desabilita rate limiting completamente nos testes
RATELIMIT_ENABLE = False
RATELIMIT_USE_CACHE = 'ratelimit'

# Remove django_ratelimit de INSTALLED_APPS e MIDDLEWARE para testes
INSTALLED_APPS = [app for app in INSTALLED_APPS if app != 'django_ratelimit']
MIDDLEWARE = [mw for mw in MIDDLEWARE if 'ratelimit' not in mw.lower()]

# Desabilita CSP nos testes para não interferir
CONTENT_SECURITY_POLICY = {
    'DIRECTIVES': {
        'default-src': ["'self'", "'unsafe-inline'", "'unsafe-eval'", "data:", "https:"],
        'script-src': ["'self'", "'unsafe-inline'", "'unsafe-eval'"],
        'style-src': ["'self'", "'unsafe-inline'"],
    }
}

# Password hasher mais rápido para testes
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.MD5PasswordHasher',
]

# Email backend para testes
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'

# Debug para testes
DEBUG = True