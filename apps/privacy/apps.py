from django.apps import AppConfig


class PrivacyConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.privacy'
    verbose_name = 'Privacidade e LGPD'
    
    def ready(self):
        import apps.privacy.signals  # noqa
