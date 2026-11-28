"""
GhostWire Photo - Payments Signals
==================================
"""
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.orders.models import Order
from apps.payments.models import Payment


@receiver(post_save, sender=Order)
def order_post_save(sender, instance, created, **kwargs):
    """Dispara criação de pagamento quando pedido é criado."""
    if created and instance.status == Order.Status.PENDING_PAYMENT:
        from apps.payments.tasks import create_payment_preference
        create_payment_preference.delay(instance.pk)


@receiver(post_save, sender=Payment)
def payment_post_save(sender, instance, created, **kwargs):
    """Ações quando pagamento muda de status."""
    if not created and instance.status == Payment.Status.APPROVED:
        # Pedido já foi marcado como pago no service
        # Aqui poderíamos disparar email de confirmação, etc.
        pass
