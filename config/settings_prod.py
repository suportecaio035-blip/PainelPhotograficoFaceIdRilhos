"""
GhostWire Photo - Production Settings
======================================
Configurações para produção - herda de settings base e aplica hardening.
"""
from .settings import *
import os

# ==============================================================================
# SECURITY - HARDENING PARA PRODUÇÃO
# ==============================================================================
DEBUG = False

SECRET_KEY = os.environ["SECRET_KEY"]
ALLOWED_HOSTS = os.environ["ALLOWED_HOSTS"].split(",")

# HTTPS enforcment
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# ==============================================================================
# DATABASE - PostgreSQL com connection pooling
# ==============================================================================
import dj_database_url
DATABASES = {
    "default": dj_database_url.parse(
        os.environ["DATABASE_URL"],
        conn_max_age=60,
        conn_health_checks=True,
    )
}

# ==============================================================================
# CACHE & CELERY - Redis
# ==============================================================================
redis_url = os.environ["REDIS_URL"]
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": f"{redis_url}/2",
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
        },
    },
    "ratelimit": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": f"{redis_url}/3",
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient",
        },
    },
}
RATELIMIT_USE_CACHE = "ratelimit"
RATELIMIT_ENABLE = True

CELERY_BROKER_URL = redis_url
CELERY_RESULT_BACKEND = redis_url

# ==============================================================================
# STATIC & MEDIA - WhiteNoise + S3 (se configurado)
# ==============================================================================
STATIC_ROOT = os.environ.get("STATIC_ROOT", BASE_DIR / "staticfiles")
MEDIA_ROOT = os.environ.get("MEDIA_ROOT", BASE_DIR / "media")

# WhiteNoise para static files (Render free tier)
STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"

# S3 para media files se bucket configurado
if os.environ.get("AWS_STORAGE_BUCKET_NAME"):
    DEFAULT_FILE_STORAGE = "storages.backends.s3boto3.S3Boto3Storage"

# ==============================================================================
# CONTENT SECURITY POLICY - Produção
# ==============================================================================
CONTENT_SECURITY_POLICY = {
    "DIRECTIVES": {
        "default-src": ["'self'"],
        "script-src": ["'self'", "'unsafe-inline'", "https://accounts.google.com", "https://apis.google.com", "https://cdn.jsdelivr.net", "https://unpkg.com", "nonce"],
        "style-src": ["'self'", "'unsafe-inline'", "https://fonts.googleapis.com", "https://accounts.google.com", "https://cdn.jsdelivr.net", "nonce"],
        "font-src": ["'self'", "https://fonts.gstatic.com", "data:", "https://cdn.jsdelivr.net"],
        "img-src": ["'self'", "data:", "https:", "blob:"],
        "connect-src": ["'self'", "https://accounts.google.com", "https://oauth2.googleapis.com"],
        "frame-src": ["'self'", "https://accounts.google.com"],
        "object-src": ["'none'"],
        "base-uri": ["'self'"],
        "form-action": ["'self'", "https://accounts.google.com"],
        "frame-ancestors": ["'none'"],
    },
    "INCLUDE_NONCE_IN": ["script-src", "style-src"],
    "REPORT_ONLY": False,
}

# ==============================================================================
# PERMISSIONS POLICY
# ==============================================================================
PERMISSIONS_POLICY = {
    "accelerometer": "()",
    "camera": "(self)",
    "geolocation": "()",
    "gyroscope": "()",
    "magnetometer": "()",
    "microphone": "()",
    "payment": "()",
    "usb": "()",
}

# ==============================================================================
# GOOGLE OAUTH - Produção
# ==============================================================================
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": os.environ["GOOGLE_OAUTH_CLIENT_ID"],
            "secret": os.environ["GOOGLE_OAUTH_CLIENT_SECRET"],
        },
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online"},
        "OAUTH_PKCE_ENABLED": True,
    }
}

# Allauth 0.63+ config (evita warnings de depreciação)
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_RATE_LIMITS = {"login_failed": "5/5m"}

# ==============================================================================
# EMAIL - SMTP
# ==============================================================================
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.environ["EMAIL_HOST"]
EMAIL_PORT = int(os.environ["EMAIL_PORT"])
EMAIL_HOST_USER = os.environ["EMAIL_HOST_USER"]
EMAIL_HOST_PASSWORD = os.environ["EMAIL_HOST_PASSWORD"]
EMAIL_USE_TLS = True
DEFAULT_FROM_EMAIL = os.environ["DEFAULT_FROM_EMAIL"]

# ==============================================================================
# AWS REKOGNITION (se usar)
# ==============================================================================
if os.environ.get("AWS_ACCESS_KEY_ID"):
    AWS_ACCESS_KEY_ID = os.environ["AWS_ACCESS_KEY_ID"]
    AWS_SECRET_ACCESS_KEY = os.environ["AWS_SECRET_ACCESS_KEY"]
    AWS_REKOGNITION_REGION = os.environ.get("AWS_REKOGNITION_REGION", "us-east-1")
    AWS_REKOGNITION_COLLECTION_PREFIX = os.environ.get("AWS_REKOGNITION_COLLECTION_PREFIX", "ghostwire-event-")

# ==============================================================================
# RILIOS LOCAL (se usar)
# ==============================================================================
if os.environ.get("RILIOS_DETECTOR_PATH"):
    RILIOS_DETECTOR_PATH = os.environ["RILIOS_DETECTOR_PATH"]
    RILIOS_EMBEDDER_PATH = os.environ["RILIOS_EMBEDDER_PATH"]
    RILIOS_DB_URL = os.environ.get("RILIOS_DB_URL", os.environ["DATABASE_URL"])
    RILIOS_PROVIDERS = os.environ.get("RILIOS_PROVIDERS", "CPUExecutionProvider").split(",")

# Face provider selection
FACE_PROVIDER = os.environ.get("FACE_PROVIDER", "aws_rekognition")

# ==============================================================================
# LOGGING - Produção
# ==============================================================================
import os
log_dir = os.environ.get("LOG_DIR", "/var/log/rilhos")
# Só criar diretório se tivermos permissão (produção real), senão usa console only
try:
    os.makedirs(log_dir, exist_ok=True)
    has_file_logging = True
except (PermissionError, OSError):
    has_file_logging = False

handlers = {"console": {"level": "INFO", "class": "logging.StreamHandler", "formatter": "verbose"}}
root_handlers = ["console"]
if has_file_logging:
    handlers["file"] = {
        "level": "INFO",
        "class": "logging.handlers.RotatingFileHandler",
        "filename": os.path.join(log_dir, "django.log"),
        "maxBytes": 1024 * 1024 * 10,
        "backupCount": 5,
        "formatter": "verbose",
    }
    root_handlers.append("file")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "{levelname} {asctime} {module} {message}", "style": "{"},
    },
    "handlers": handlers,
    "root": {"handlers": root_handlers, "level": "INFO"},
    "loggers": {"django": {"handlers": root_handlers, "level": "INFO", "propagate": False}},
}