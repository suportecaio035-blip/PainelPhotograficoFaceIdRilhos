"""
GhostWire Photo - Core App Config
=================================
App config para utilitários centrais.
"""
from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.core'
    verbose_name = 'GhostWire Core'
