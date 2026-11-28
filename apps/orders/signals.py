"""
GhostWire Photo - Orders Signals
================================
"""
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Order


@receiver(post_save, sender=Order)
def order_post_save(sender, instance, created, **kwargs):
    """Ações pós-criação de pedido."""
    if created:
        # Disparar criação de preferência de pagamento no Mercado Pago
        from apps.payments.tasks import create_payment_preference
        create_payment_preference.delay(instance.pk)
