"""
GhostWire Photo - Photos Signals
===============================
"""
from django.conf import settings
from django.db.models.signals import post_save, pre_delete
from django.dispatch import receiver

from .models import Photo


@receiver(post_save, sender=Photo)
def photo_post_save(sender, instance, created, **kwargs):
    """Ações pós-save da foto."""
    if created and not getattr(settings, 'DISABLE_PHOTO_SIGNALS', False):
        # Disparar geração de prévia via Celery
        from apps.photos.tasks import generate_photo_preview
        generate_photo_preview.delay(instance.pk)


@receiver(pre_delete, sender=Photo)
def photo_pre_delete(sender, instance, **kwargs):
    """Limpeza antes de deletar foto."""
    if getattr(settings, 'DISABLE_PHOTO_SIGNALS', False):
        return
    # Deletar arquivos do storage
    from apps.photos.storage import delete_photo_files
    delete_photo_files(instance.original_storage_key, instance.preview_storage_key)

    # FaceReferences serão deletadas em cascata