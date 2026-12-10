"""
GhostWire Photo - Payments Celery Tasks
=======================================
Tarefas assíncronas para pagamentos.
"""
import logging
from celery import shared_task
from django.utils import timezone
from datetime import timedelta
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.conf import settings

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def create_payment_preference(self, order_id: int):
    """Cria preferência de pagamento no Mercado Pago para um pedido."""
    from apps.orders.models import Order
    from apps.payments.services import PaymentService

    try:
        order = Order.objects.get(pk=order_id)
    except Order.DoesNotExist:
        logger.warning(f'Order {order_id} não encontrada para criar preferência')
        return

    if order.status != Order.Status.PENDING_PAYMENT:
        logger.info(f'Order {order_id} não está aguardando pagamento (status: {order.status})')
        return

    service = PaymentService()
    payment = service.create_payment_for_order(order)

    if not payment:
        logger.error(f'Falha ao criar preferência para order {order_id}')
        try:
            raise self.retry(exc=Exception('Falha ao criar preferência'))
        except self.MaxRetriesExceededError:
            logger.error(f'Max retries exceeded para create_payment_preference order {order_id}')


@shared_task(bind=True, max_retries=3, default_retry_delay=120)
def send_order_confirmation_email(self, order_id: int):
    """Envia e-mail de confirmação de pedido após pagamento aprovado."""
    from apps.orders.models import Order

    try:
        order = Order.objects.select_related('event').prefetch_related('items__photo').get(pk=order_id)
    except Order.DoesNotExist:
        logger.warning(f'Order {order_id} não encontrada para envio de e-mail')
        return

    if order.status not in [Order.Status.PAID, Order.Status.COMPLETED]:
        logger.info(f'Order {order_id} não está paga (status: {order.status})')
        return

    email = order.get_contact_email()
    if not email:
        logger.warning(f'Order {order_id} sem e-mail de contato')
        return

    try:
        context = {
            'order': order,
            'items': order.items.all(),
            'event': order.event,
            'site_name': getattr(settings, 'SITE_NAME', 'GhostWire Photo'),
            'download_url': order.get_absolute_url() if hasattr(order, 'get_absolute_url') else None,
        }

        # Render both text and HTML versions
        text_content = render_to_string('emails/order_confirmed.txt', context)
        html_content = render_to_string('emails/order_confirmed.html', context)

        subject = f'✅ Pedido #{order.pk} confirmado - {order.event.title}'
        from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@ghostwire.photo')

        msg = EmailMultiAlternatives(subject, text_content, from_email, [email])
        msg.attach_alternative(html_content, 'text/html')
        msg.send(fail_silently=False)

        logger.info(f'E-mail de confirmação enviado para {email} (order {order_id})')

    except Exception as e:
        logger.exception(f'Erro ao enviar e-mail de confirmação order {order_id}')
        try:
            raise self.retry(exc=e)
        except self.MaxRetriesExceededError:
            logger.error(f'Max retries exceeded para send_order_confirmation_email order {order_id}')


@shared_task
def check_pending_payments():
    """Verifica pagamentos pendentes há muito tempo (roda a cada 15 min via beat)."""
    from apps.orders.models import Order
    from apps.payments.models import Payment
    from apps.payments.services import PaymentService
    from django.utils import timezone
    from datetime import timedelta
    
    # Pagamentos pendentes há mais de 30 minutos
    cutoff = timezone.now() - timedelta(minutes=30)
    
    pending_payments = Payment.objects.filter(
        status=Payment.Status.PENDING,
        created_at__lt=cutoff,
    ).select_related('order')
    
    service = PaymentService()
    mp_service = service.mp
    
    for payment in pending_payments:
        # Consultar status no Mercado Pago se tem preference_id
        if payment.preference_id:
            # Na prática, consultaríamos o pagamento pelo ID real
            # Como não temos o payment_id do MP salvo até o webhook,
            # apenas logamos para monitoramento
            logger.info(f'Pagamento pendente há >30min: {payment.pk} (order {payment.order_id})')


@shared_task
def cleanup_expired_download_tokens():
    """Limpa tokens de download expirados (roda diariamente)."""
    from apps.payments.models import DownloadToken
    from django.utils import timezone
    
    deleted, _ = DownloadToken.objects.filter(
        expires_at__lt=timezone.now()
    ).delete()
    
    if deleted:
        logger.info(f'Limpeza: {deleted} tokens de download expirados removidos')


@shared_task
def retry_failed_webhooks():
    """Reprocessa webhooks que falharam (roda periodicamente)."""
    from apps.payments.models import PaymentWebhook
    from apps.payments.services import PaymentService
    
    failed_webhooks = PaymentWebhook.objects.filter(
        status=PaymentWebhook.Status.FAILED,
        created_at__gte=timezone.now() - timedelta(days=1),
    )[:50]
    
    service = PaymentService()
    
    for webhook in failed_webhooks:
        try:
            # Reprocessar
            signature = webhook.headers.get('x-signature', '')
            ip = webhook.headers.get('x-forwarded-for', '')
            service.process_webhook(webhook.payload, signature, ip)
            logger.info(f'Webhook {webhook.pk} reprocessado com sucesso')
        except Exception as e:
            logger.exception(f'Falha ao reprocessar webhook {webhook.pk}')
