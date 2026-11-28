"""
GhostWire Photo - Context Processors
====================================
Disponibiliza configurações globais nos templates.
"""
from django.conf import settings


def site_settings(request):
    """Configurações do site disponíveis em todos os templates."""
    return {
        'SITE_NAME': getattr(settings, 'SITE_NAME', 'GhostWire Photo'),
        'SITE_URL': getattr(settings, 'SITE_URL', 'http://localhost:8000'),
        'PRIVACY_NOTICE_VERSION': getattr(settings, 'PRIVACY_NOTICE_VERSION', '1.0'),
        'DEBUG': settings.DEBUG,
    }
