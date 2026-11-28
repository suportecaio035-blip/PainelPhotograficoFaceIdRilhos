"""
GhostWire Photo - Accounts Signals
==================================
Sinais para ações automáticas.
"""
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.conf import settings

from .models import User


@receiver(post_save, sender=User)
def user_post_save(sender, instance, created, **kwargs):
    """Ações pós-criação de usuário."""
    if created:
        # Aqui poderíamos enviar email de boas-vindas, criar perfil extra, etc.
        pass
