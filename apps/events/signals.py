"""
GhostWire Photo - Events Signals
================================
"""
from django.db.models.signals import post_save, pre_delete
from django.dispatch import receiver

from .models import Event


@receiver(post_save, sender=Event)
def event_post_save(sender, instance, created, **kwargs):
    """Ações pós-save do evento."""
    if created:
        # Criar collection no Rekognition para este evento
        # Será feito via task assíncrona
        pass


@receiver(pre_delete, sender=Event)
def event_pre_delete(sender, instance, **kwargs):
    """Limpeza antes de excluir evento."""
    # Deletar collection do Rekognition
    # Será feito via task assíncrona
    pass
