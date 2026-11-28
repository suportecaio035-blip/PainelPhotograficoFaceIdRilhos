from django.apps import AppConfig


class RecognitionConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.recognition'
    verbose_name = 'Reconhecimento Facial'

    def ready(self):
        import apps.recognition.signals  # noqa
        # Import core models for Django discovery (after apps are loaded)
        from apps.recognition.core.models import (  # noqa: F401
            LocalFaceEmbedding,
            FaceSearchQuery,
            FaceMatchLocal,
        )
