"""
GhostWire Photo - Test Configuration
====================================
Fixtures e configurações compartilhadas para pytest.
"""
import pytest
from django.conf import settings

# Configurar settings de teste apenas se não estiver configurado
if not settings.configured:
    settings.configure(
        DEBUG=True,
        SECRET_KEY='test-secret-key-for-testing-only',
        ALLOWED_HOSTS=['*'],
        DATABASES={
            'default': {
                'ENGINE': 'django.db.backends.sqlite3',
                'NAME': ':memory:',
            }
        },
        INSTALLED_APPS=[
            'django.contrib.auth',
            'django.contrib.contenttypes',
            'django.contrib.sessions',
            'django.contrib.messages',
            'django.contrib.staticfiles',
            'allauth',
            'allauth.account',
            'apps.accounts',
            'apps.events',
            'apps.photos',
            'apps.recognition',
            'apps.orders',
            'apps.payments',
            'apps.privacy',
            'apps.earnings',
        ],
        MIDDLEWARE=[
            'django.middleware.security.SecurityMiddleware',
            'django.contrib.sessions.middleware.SessionMiddleware',
            'django.middleware.common.CommonMiddleware',
            'django.middleware.csrf.CsrfViewMiddleware',
            'django.contrib.auth.middleware.AuthenticationMiddleware',
            'django.contrib.messages.middleware.MessageMiddleware',
            'django.middleware.clickjacking.XFrameOptionsMiddleware',
            'allauth.account.middleware.AccountMiddleware',
            'django_ratelimit.middleware.RatelimitMiddleware',
        ],
        ROOT_URLCONF='config.urls',
        TEMPLATES=[{
            'BACKEND': 'django.template.backends.django.DjangoTemplates',
            'DIRS': [],
            'APP_DIRS': True,
            'OPTIONS': {
                'context_processors': [
                    'django.template.context_processors.debug',
                    'django.template.context_processors.request',
                    'django.contrib.auth.context_processors.auth',
                    'django.contrib.messages.context_processors.messages',
                ],
            },
        }],
        AUTH_USER_MODEL='accounts.User',
        AUTHENTICATION_BACKENDS=[
            'django.contrib.auth.backends.ModelBackend',
            'allauth.account.auth_backends.AuthenticationBackend',
        ],
        ACCOUNT_EMAIL_VERIFICATION='none',
        ACCOUNT_AUTHENTICATION_METHOD='email',
        ACCOUNT_EMAIL_REQUIRED=True,
        ACCOUNT_USERNAME_REQUIRED=False,
        USE_TZ=True,
        TIME_ZONE='America/Sao_Paulo',
        DEFAULT_AUTO_FIELD='django.db.models.BigAutoField',
        # Storage
        DEFAULT_FILE_STORAGE='django.core.files.storage.FileSystemStorage',
        MEDIA_ROOT='/tmp/test_media',
        # Celery
        CELERY_TASK_ALWAYS_EAGER=True,
        CELERY_TASK_EAGER_PROPAGATES=True,
        # Rate limiting disabled for tests
        RATELIMIT_ENABLE=False,
        # Cache for rate limiting (locmem for tests)
        CACHES={
            'default': {
                'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            },
            'ratelimit': {
                'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            }
        },
        RATELIMIT_USE_CACHE='ratelimit',
        # AWS
        AWS_STORAGE_BUCKET_NAME='',
        GHOSTWIRE_ORIGINALS_PREFIX='originals/',
        GHOSTWIRE_PREVIEWS_PREFIX='previews/',
        # Rekognition
        AWS_REKOGNITION_REGION='us-east-1',
        AWS_REKOGNITION_COLLECTION_PREFIX='ghostwire-event-',
        FACE_SIMILARITY_THRESHOLD=90,
        FACE_MAX_FACES=50,
        # Mercado Pago
        MERCADO_PAGO_ACCESS_TOKEN='',
        MERCADO_PAGO_PUBLIC_KEY='',
        MERCADO_PAGO_WEBHOOK_SECRET='',
        MERCADO_PAGO_SANDBOX=True,
        # Privacy
        PRIVACY_NOTICE_VERSION='1.0',
        SELFIE_RETENTION_DAYS=7,
        BIOMETRIC_RETENTION_DAYS=365,
        # Site
        SITE_NAME='GhostWire Photo Test',
        SITE_URL='http://testserver',
    )

    import django
    django.setup()

    from django.core.management import call_command
    call_command('migrate', '--run-syncdb', verbosity=0)


@pytest.fixture
def user_client():
    """Cliente de teste autenticado."""
    from django.test import Client
    from apps.accounts.models import User
    
    user = User.objects.create_user(
        email='test@example.com',
        name='Test User',
        password='testpass123',
        role='customer'
    )
    client = Client()
    client.force_login(user)
    return client, user


@pytest.fixture
def photographer_client():
    """Cliente de teste autenticado como fotógrafo."""
    from django.test import Client
    from apps.accounts.models import User
    
    user = User.objects.create_user(
        email='photo@example.com',
        name='Test Photographer',
        password='testpass123',
        role='photographer'
    )
    client = Client()
    client.force_login(user)
    return client, user


@pytest.fixture
def admin_client():
    """Cliente de teste autenticado como admin."""
    from django.test import Client
    from apps.accounts.models import User
    
    user = User.objects.create_superuser(
        email='admin@example.com',
        name='Test Admin',
        password='testpass123',
    )
    client = Client()
    client.force_login(user)
    return client, user


@pytest.fixture
def event(photographer_client):
    """Evento de teste."""
    _, photographer = photographer_client
    from apps.events.models import Event
    from django.utils import timezone
    from datetime import timedelta
    
    return Event.objects.create(
        photographer=photographer,
        title='Evento Teste',
        description='Descrição do evento teste',
        event_date=timezone.now().date() + timedelta(days=30),
    )


@pytest.fixture
def photo(event):
    """Foto de teste."""
    from apps.photos.models import Photo
    from django.core.files.base import ContentFile
    from PIL import Image
    import io
    
    # Criar imagem de teste simples
    img = Image.new('RGB', (800, 600), color='red')
    buffer = io.BytesIO()
    img.save(buffer, format='JPEG')
    buffer.seek(0)
    
    return Photo.objects.create(
        event=event,
        original_file=ContentFile(buffer.read(), 'test.jpg'),
        original_storage_key='originals/test/test.jpg',
        filename='test.jpg',
        mime_type='image/jpeg',
        file_size=buffer.tell(),
        width=800,
        height=600,
        processing_status='completed',
        price=29.90,
    )


# Configuração para testes com banco real (opcional)
def pytest_configure(config):
    """Configuração adicional do pytest."""
    config.addinivalue_line("markers", "unit: testes unitários")
    config.addinivalue_line("markers", "integration: testes de integração")
    config.addinivalue_line("markers", "slow: testes lentos")


def pytest_collection_modifyitems(config, items):
    """Modificar coleta de testes."""
    for item in items:
        # Marcar testes de integração automaticamente
        if "integration" in str(item.fspath):
            item.add_marker(pytest.mark.integration)
        # Marcar testes lentos
        if "slow" in item.name:
            item.add_marker(pytest.mark.slow)
