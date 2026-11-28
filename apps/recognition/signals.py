"""
GhostWire Photo - Recognition Signals
=====================================
"""
from django.db.models.signals import post_save, pre_delete
from django.dispatch import receiver

from apps.events.models import Event
from apps.photos.models import Photo
from apps.recognition.tasks import process_photo_faces, process_event_faces, delete_event_collection


@receiver(post_save, sender=Event)
def event_post_save(sender, instance, created, **kwargs):
    """Cria collection facial quando evento é criado."""
    if created:
        # Collection será criada na primeira indexação
        pass


@receiver(pre_delete, sender=Event)
def event_pre_delete(sender, instance, **kwargs):
    """Deleta collection facial quando evento é excluído."""
    delete_event_collection.delay(instance.pk)


@receiver(post_save, sender=Photo)
def photo_post_save(sender, instance, created, **kwargs):
    """Dispara indexação facial quando foto fica pronta."""
    if created:
        # A prévia será gerada primeiro, depois a indexação
        pass
    elif instance.processing_status == 'completed' and not instance.face_references.exists():
        # Foto foi completada (prévia gerada) - indexar faces
        process_photo_faces.delay(instance.pk)
