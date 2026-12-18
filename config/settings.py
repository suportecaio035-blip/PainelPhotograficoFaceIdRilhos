"""
GhostWire Photo - Configurações Django
======================================
Baseado em django-environ para configuração via variáveis de ambiente.
"""
import os
from pathlib import Path
import environ

# ==============================================================================
# PATHS & ENV
# ==============================================================================
BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ['localhost', '127.0.0.1']),
    DATABASE_URL=(str, 'sqlite:///db.sqlite3'),
    SECRET_KEY=(str, 'django-insecure-dev-key-change-in-production'),
    
    # Storage
    AWS_ACCESS_KEY_ID=(str, ''),
    AWS_SECRET_ACCESS_KEY=(str, ''),
    AWS_STORAGE_BUCKET_NAME=(str, ''),
    AWS_S3_REGION_NAME=(str, 'us-east-1'),
    AWS_S3_ENDPOINT_URL=(str, ''),
    AWS_S3_CUSTOM_DOMAIN=(str, ''),
    AWS_DEFAULT_ACL=(str, 'private'),
    AWS_QUERYSTRING_AUTH=(bool, True),
    AWS_QUERYSTRING_EXPIRE=(int, 3600),
    
    # Mercado Pago
    MERCADO_PAGO_ACCESS_TOKEN=(str, ''),
    MERCADO_PAGO_PUBLIC_KEY=(str, ''),
    MERCADO_PAGO_WEBHOOK_SECRET=(str, ''),
    MERCADO_PAGO_SANDBOX=(bool, True),

    # Google OAuth
    GOOGLE_OAUTH_CLIENT_ID=(str, ''),
    GOOGLE_OAUTH_CLIENT_SECRET=(str, ''),

    # Email
    EMAIL_BACKEND=(str, 'django.core.mail.backends.console.EmailBackend'),
    EMAIL_HOST=(str, ''),
    EMAIL_PORT=(int, 587),
    EMAIL_USE_TLS=(bool, True),
    EMAIL_HOST_USER=(str, ''),
    EMAIL_HOST_PASSWORD=(str, ''),
    DEFAULT_FROM_EMAIL=(str, 'GhostWire Photo <noreply@localhost>'),
    
    # Celery/Redis
    CELERY_BROKER_URL=(str, 'redis://localhost:6379/0'),
    CELERY_RESULT_BACKEND=(str, 'redis://localhost:6379/1'),
    
    # Rate limiting
    RATELIMIT_LOGIN=(str, '5/m'),
    RATELIMIT_REGISTER=(str, '3/m'),
    RATELIMIT_FACE_SEARCH=(str, '10/m'),
    RATELIMIT_UPLOAD=(str, '20/m'),
    
    # CSRF
    CSRF_TRUSTED_ORIGINS=(list, ['http://localhost:8000', 'http://127.0.0.1:8000']),
    
    # Privacy
    PRIVACY_NOTICE_VERSION=(str, '1.0'),
    SELFIE_RETENTION_DAYS=(int, 7),
    BIOMETRIC_RETENTION_DAYS=(int, 365),
    
    # Site
    SITE_NAME=(str, 'GhostWire Photo'),
    SITE_URL=(str, 'http://localhost:8000'),
)

# Ler .env se existir
environ.Env.read_env(BASE_DIR / '.env')

# ==============================================================================
# CORE SETTINGS
# ==============================================================================
SECRET_KEY = env('SECRET_KEY')
DEBUG = env('DEBUG')
ALLOWED_HOSTS = env('ALLOWED_HOSTS')

# ==============================================================================
# APPLICATIONS
# ==============================================================================
INSTALLED_APPS = [
    # Django Core
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sites',

    # Third Party
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'allauth.socialaccount.providers.google',
    'corsheaders',
    'storages',
    'django_celery_beat',
    'django_ratelimit',
    'csp',

    # Local Apps
    'apps.core',
    'apps.accounts',
    'apps.events',
    'apps.photos',
    'apps.recognition',
    'apps.orders',
    'apps.payments',
    'apps.privacy',
    'apps.earnings',
    'admin_panel',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'allauth.account.middleware.AccountMiddleware',
    'django_ratelimit.middleware.RatelimitMiddleware',
    'csp.middleware.CSPMiddleware',
    'config.middleware.PermissionsPolicyMiddleware',
    'config.middleware.SecurityHeadersMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.template.context_processors.csrf',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'config.context_processors.site_settings',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# ==============================================================================
# DATABASE
# ==============================================================================
DATABASES = {
    'default': env.db('DATABASE_URL'),
}

# SQLite não suporta CONN_MAX_AGE e connect_timeout
if 'sqlite' in DATABASES['default']['ENGINE']:
    DATABASES['default']['CONN_MAX_AGE'] = 0
else:
    DATABASES['default']['CONN_MAX_AGE'] = 60
    DATABASES['default']['OPTIONS'] = {
        'connect_timeout': 10,
    }

# ==============================================================================
# AUTHENTICATION
# ==============================================================================
AUTH_USER_MODEL = 'accounts.User'

AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Allauth settings (0.63+ format)
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "optional"  # "mandatory" para produção
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_RATE_LIMITS = {"login_failed": "5/5m"}
ACCOUNT_SESSION_REMEMBER = True
ACCOUNT_LOGOUT_ON_GET = False
ACCOUNT_LOGOUT_REDIRECT_URL = "/"
LOGIN_REDIRECT_URL = "/dashboard/"
LOGOUT_REDIRECT_URL = "/"
SITE_ID = 1

ACCOUNT_ADAPTER = "apps.accounts.adapters.AccountAdapter"
SOCIALACCOUNT_ADAPTER = "apps.accounts.adapters.SocialAccountAdapter"

# Social Account settings (Google OAuth)
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": env('GOOGLE_OAUTH_CLIENT_ID'),
            "secret": env('GOOGLE_OAUTH_CLIENT_SECRET'),
        },
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online", "prompt": "select_account"},
        "OAUTH_PKCE_ENABLED": True,
    }
}

# Auto-signup for social accounts (no email verification needed)
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_EMAIL_VERIFICATION = "none"  # Google already verified the email
SOCIALACCOUNT_EMAIL_REQUIRED = True
SOCIALACCOUNT_QUERY_EMAIL = True
SOCIALACCOUNT_STORE_TOKENS = True

# Redirect after social login/signup
SOCIALACCOUNT_LOGIN_ON_GET = True

# ==============================================================================
# INTERNATIONALIZATION
# ==============================================================================
LANGUAGE_CODE = 'pt-br'
TIME_ZONE = 'America/Sao_Paulo'
USE_I18N = True
USE_TZ = True

# ==============================================================================
# STATIC & MEDIA FILES
# ==============================================================================
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']

MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

# ==============================================================================
# STORAGE (S3-compatível)
# ==============================================================================
if env('AWS_STORAGE_BUCKET_NAME'):
    # Produção / Staging com S3 real
    DEFAULT_FILE_STORAGE = 'storages.backends.s3boto3.S3Boto3Storage'
    STATICFILES_STORAGE = 'storages.backends.s3boto3.S3Boto3Storage'
    
    AWS_ACCESS_KEY_ID = env('AWS_ACCESS_KEY_ID')
    AWS_SECRET_ACCESS_KEY = env('AWS_SECRET_ACCESS_KEY')
    AWS_STORAGE_BUCKET_NAME = env('AWS_STORAGE_BUCKET_NAME')
    AWS_S3_REGION_NAME = env('AWS_S3_REGION_NAME')
    AWS_S3_ENDPOINT_URL = env('AWS_S3_ENDPOINT_URL') or None
    AWS_S3_CUSTOM_DOMAIN = env('AWS_S3_CUSTOM_DOMAIN') or None
    AWS_DEFAULT_ACL = env('AWS_DEFAULT_ACL')
    AWS_QUERYSTRING_AUTH = env('AWS_QUERYSTRING_AUTH')
    AWS_QUERYSTRING_EXPIRE = env('AWS_QUERYSTRING_EXPIRE')
    AWS_S3_OBJECT_PARAMETERS = {
        'CacheControl': 'max-age=86400',
    }
    AWS_S3_FILE_OVERWRITE = False
    AWS_S3_VERIFY = True
else:
    # Desenvolvimento local - armazenamento local
    DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'
    # WhiteNoise para servir static files em produção (Render free tier)
    STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# Prefixos para organização no bucket
GHOSTWIRE_ORIGINALS_PREFIX = env('GHOSTWIRE_ORIGINALS_PREFIX', default='originals/')
GHOSTWIRE_PREVIEWS_PREFIX = env('GHOSTWIRE_PREVIEWS_PREFIX', default='previews/')

# ==============================================================================
# SECURITY
# ==============================================================================
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_BROWSER_XSS_FILTER = True
X_FRAME_OPTIONS = 'DENY'

# ==============================================================================
# CONTENT SECURITY POLICY (CSP) - django-csp 4.0+ format
# ==============================================================================
CONTENT_SECURITY_POLICY = {
    'DIRECTIVES': {
        'default-src': ["'self'"],
        'script-src': ["'self'", "'unsafe-inline'", "'unsafe-eval'", "https://accounts.google.com", "https://apis.google.com", "https://cdn.jsdelivr.net", "https://unpkg.com", "nonce"],
        'style-src': ["'self'", "'unsafe-inline'", "https://fonts.googleapis.com", "https://accounts.google.com", "https://cdn.jsdelivr.net", "nonce"],
        'font-src': ["'self'", "https://fonts.gstatic.com", "data:", "https://cdn.jsdelivr.net"],
        'img-src': ["'self'", "data:", "https:", "blob:"],
        'connect-src': ["'self'", "https://accounts.google.com", "https://oauth2.googleapis.com"],
        'frame-src': ["'self'", "https://accounts.google.com"],
        'object-src': ["'none'"],
        'base-uri': ["'self'"],
        'form-action': ["'self'", "https://accounts.google.com"],
        'frame-ancestors': ["'none'"],
    },
    'INCLUDE_NONCE_IN': ['script-src', 'style-src'],
    'REPORT_ONLY': False,
}

# Permissions Policy (Feature Policy)
PERMISSIONS_POLICY = {
    'accelerometer': '()',
    'camera': '(self)',
    'geolocation': '()',
    'gyroscope': '()',
    'magnetometer': '()',
    'microphone': '()',
    'payment': '()',
    'usb': '()',
}

# ==============================================================================
# CACHE (for rate limiting) - Using Redis for shared cache, fallback to local
# ==============================================================================
redis_url = env('REDIS_URL', default='redis://localhost:6379/0')

# Try Redis, fallback to local memory cache if not available
try:
    import redis
    redis_client = redis.from_url(redis_url)
    redis_client.ping()
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': f'{redis_url}/2',
        },
        'ratelimit': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': f'{redis_url}/3',
        }
    }
    RATELIMIT_USE_CACHE = 'ratelimit'
    RATELIMIT_HEADER = 'simple'
except (redis.ConnectionError, redis.TimeoutError, ImportError):
    # Fallback to fakeredis for development/testing without Redis
    # LocMemCache não funciona com django_ratelimit (E003)
    try:
        import fakeredis
        CACHES = {
            'default': {
                'BACKEND': 'apps.core.cache.fakeredis_backend.FakeRedisCache',
                'LOCATION': 'redis://localhost:6379/2',
            },
            'ratelimit': {
                'BACKEND': 'apps.core.cache.fakeredis_backend.FakeRedisCache',
                'LOCATION': 'redis://localhost:6379/3',
            }
        }
        RATELIMIT_USE_CACHE = 'ratelimit'
        RATELIMIT_HEADER = 'simple'
    except ImportError:
        # Last resort: locmem (will cause django_ratelimit E003 warning)
        CACHES = {
            'default': {
                'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            },
            'ratelimit': {
                'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            }
        }
        RATELIMIT_USE_CACHE = 'ratelimit'
        RATELIMIT_HEADER = 'simple'

CSRF_TRUSTED_ORIGINS = env('CSRF_TRUSTED_ORIGINS')

# ==============================================================================
# CORS
# ==============================================================================
CORS_ALLOWED_ORIGINS = env('CSRF_TRUSTED_ORIGINS')
CORS_ALLOW_CREDENTIALS = True

# ==============================================================================
# SESSION SECURITY
# ==============================================================================
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_AGE = 1209600  # 2 weeks
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_SAVE_EVERY_REQUEST = True  # Rotate session on each request

# Secure session cookies in production
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    CSRF_COOKIE_SAMESITE = 'Strict'

# ==============================================================================
# EMAIL
# ==============================================================================
EMAIL_BACKEND = env('EMAIL_BACKEND')
EMAIL_HOST = env('EMAIL_HOST')
EMAIL_PORT = env('EMAIL_PORT')
EMAIL_USE_TLS = env('EMAIL_USE_TLS')
EMAIL_HOST_USER = env('EMAIL_HOST_USER')
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD')
DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL')

# ==============================================================================
# CELERY
# ==============================================================================
CELERY_BROKER_URL = env('CELERY_BROKER_URL')
CELERY_RESULT_BACKEND = env('CELERY_RESULT_BACKEND')
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30 * 60  # 30 minutos
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BEAT_SCHEDULER = 'django_celery_beat.schedulers:DatabaseScheduler'

# ==============================================================================
# RATE LIMITING
# ==============================================================================
RATELIMIT_USE_CACHE = 'default'
RATELIMIT_ENABLE = True

# Custom rate limit exceeded view (returns 429 instead of 500)
RATELIMIT_VIEW = 'config.views.ratelimited'

# ==============================================================================
# GHOSTWIRE CUSTOM SETTINGS
# ==============================================================================
# Mercado Pago
MERCADO_PAGO_ACCESS_TOKEN = env('MERCADO_PAGO_ACCESS_TOKEN')
MERCADO_PAGO_PUBLIC_KEY = env('MERCADO_PAGO_PUBLIC_KEY')
MERCADO_PAGO_WEBHOOK_SECRET = env('MERCADO_PAGO_WEBHOOK_SECRET')
MERCADO_PAGO_SANDBOX = env('MERCADO_PAGO_SANDBOX')

# Privacy
PRIVACY_NOTICE_VERSION = env('PRIVACY_NOTICE_VERSION')
SELFIE_RETENTION_DAYS = env('SELFIE_RETENTION_DAYS')
BIOMETRIC_RETENTION_DAYS = env('BIOMETRIC_RETENTION_DAYS')

# Site
SITE_NAME = env('SITE_NAME')
SITE_URL = env('SITE_URL')

# ==============================================================================
# RILIOS FACE ENGINE (Local Face Recognition)
# ==============================================================================
# Model paths (download from GitHub releases)
RILIOS_DETECTOR_PATH = env('RILIOS_DETECTOR_PATH', default='')
RILIOS_EMBEDDER_PATH = env('RILIOS_EMBEDDER_PATH', default='')

# Database for pgvector (can be same as main DB)
RILIOS_DB_URL = env('RILIOS_DB_URL', default='')

# ONNX Runtime providers
RILIOS_PROVIDERS = env.list('RILIOS_PROVIDERS', default=['CPUExecutionProvider'])

# Detection parameters
RILIOS_MIN_FACE_SIZE = env.int('RILIOS_MIN_FACE_SIZE', default=64)
RILIOS_QUALITY_THRESHOLD = env.float('RILIOS_QUALITY_THRESHOLD', default=0.5)

# Recognition parameters
RILIOS_SIMILARITY_THRESHOLD = env.float('RILIOS_SIMILARITY_THRESHOLD', default=0.4)

# Face provider selection: 'rilios_local' (only local provider supported)
FACE_PROVIDER = env('FACE_PROVIDER', default='rilios_local')

# ==============================================================================
# LOGGING
# ==============================================================================
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
        'simple': {
            'format': '{levelname} {asctime} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
        'apps': {
            'handlers': ['console'],
            'level': 'DEBUG' if DEBUG else 'INFO',
            'propagate': False,
        },
    },
}

# ==============================================================================
# DEFAULT AUTO FIELD
# ==============================================================================
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
