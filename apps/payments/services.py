"""
GhostWire Photo - Payments Services
===================================
Integração com Mercado Pago, validação de webhooks, gestão de pagamentos.
"""
import hashlib
import hmac
import json
import logging
from decimal import Decimal
from typing import Optional, Dict, Any

import mercadopago
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.orders.models import Order
from apps.payments.models import Payment, PaymentWebhook, DownloadToken

logger = logging.getLogger(__name__)


class MercadoPagoService:
    """Serviço para integração com Mercado Pago."""
    
    def __init__(self):
        self.access_token = getattr(settings, 'MERCADO_PAGO_ACCESS_TOKEN', '')
        self.public_key = getattr(settings, 'MERCADO_PAGO_PUBLIC_KEY', '')
        self.webhook_secret = getattr(settings, 'MERCADO_PAGO_WEBHOOK_SECRET', '')
        self.sandbox = getattr(settings, 'MERCADO_PAGO_SANDBOX', True)
        
        if not self.access_token:
            raise ValueError('MERCADO_PAGO_ACCESS_TOKEN não configurado')
        
        self.sdk = mercadopago.SDK(self.access_token)
    
    def create_preference(self, order: Order, back_urls: Dict[str, str] = None) -> Dict[str, Any]:
        """
        Cria preferência de pagamento no Mercado Pago.
        Returns: dict com preference_id, init_point, etc.
        """
        items = []
        for order_item in order.items.select_related('photo').all():
            items.append({
                'id': str(order_item.photo.pk),
                'title': order_item.photo.filename[:100],
                'description': f'Foto do evento {order.event.title}',
                'quantity': 1,
                'currency_id': 'BRL',
                'unit_price': float(order_item.unit_price),
            })
        
        preference_data = {
            'items': items,
            'payer': {
                'email': order.customer.email,
                'name': order.customer.name,
            },
            'back_urls': back_urls or {
                'success': f'{settings.SITE_URL}/payments/success/',
                'failure': f'{settings.SITE_URL}/payments/failure/',
                'pending': f'{settings.SITE_URL}/payments/pending/',
            },
            'auto_return': 'approved',
            'external_reference': str(order.pk),
            'notification_url': f'{settings.SITE_URL}/payments/webhook/',
            'statement_descriptor': 'GHOSTWIRE PHOTO',
            'expires': False,
        }
        
        if self.sandbox:
            preference_data['binary_mode'] = False
        
        result = self.sdk.preference().create(preference_data)
        
        if result['status'] in (200, 201):
            preference = result['response']
            logger.info(f'Preferência criada para pedido {order.pk}: {preference["id"]}')
            return {
                'success': True,
                'preference_id': preference['id'],
                'init_point': preference['init_point'],
                'sandbox_init_point': preference.get('sandbox_init_point'),
            }
        else:
            logger.error(f'Erro ao criar preferência: {result}')
            return {'success': False, 'error': result.get('response', {}).get('message', 'Erro desconhecido')}
    
    def get_payment_info(self, payment_id: str) -> Dict[str, Any]:
        """Obtém informações de um pagamento pelo ID do Mercado Pago."""
        result = self.sdk.payment().get(payment_id)
        
        if result['status'] == 200:
            return {'success': True, 'payment': result['response']}
        else:
            return {'success': False, 'error': 'Pagamento não encontrado'}
    
    def validate_webhook_signature(self, payload: bytes, signature: str) -> bool:
        """
        Valida assinatura do webhook do Mercado Pago.
        A assinatura é HMAC-SHA256 do payload com o webhook_secret.
        """
        if not self.webhook_secret:
            logger.warning('WEBHOOK_SECRET não configurado - pulando validação')
            return True  # Em desenvolvimento, aceita sem validação
        
        expected_signature = hmac.new(
            self.webhook_secret.encode('utf-8'),
            payload,
            hashlib.sha256
        ).hexdigest()
        
        # Mercado Pago envia como "sha256=<hash>"
        if signature.startswith('sha256='):
            signature = signature[7:]
        
        return hmac.compare_digest(expected_signature, signature)


class PaymentService:
    """Serviço de alto nível para gestão de pagamentos."""
    
    def __init__(self):
        self.mp = MercadoPagoService()
    
    def create_payment_for_order(self, order: Order) -> Optional[Payment]:
        """Cria preferência de pagamento e registra Payment pendente."""
        back_urls = {
            'success': f'{settings.SITE_URL}/payments/success/?order={order.pk}',
            'failure': f'{settings.SITE_URL}/payments/failure/?order={order.pk}',
            'pending': f'{settings.SITE_URL}/payments/pending/?order={order.pk}',
        }
        
        result = self.mp.create_preference(order, back_urls)
        
        if not result['success']:
            logger.error(f'Falha ao criar preferência para pedido {order.pk}: {result.get("error")}')
            return None
        
        payment = Payment.objects.create(
            order=order,
            provider=Payment.Provider.MERCADO_PAGO,
            provider_transaction_id='',  # Será preenchido no webhook
            amount=order.total_amount,
            status=Payment.Status.PENDING,
            preference_id=result['preference_id'],
        )
        
        return payment
    
    @transaction.atomic
    def process_webhook(self, payload: Dict[str, Any], signature: str = '', ip: str = '') -> PaymentWebhook:
        """
        Processa webhook do Mercado Pago.
        Garante idempotência via PaymentWebhook log.
        """
        # Log do webhook
        webhook_log = PaymentWebhook.objects.create(
            provider=Payment.Provider.MERCADO_PAGO,
            event_type=payload.get('type', 'unknown'),
            resource_id=str(payload.get('data', {}).get('id', '')),
            payload=payload,
            headers={'x-signature': signature, 'x-forwarded-for': ip},
        )
        
        # Validar assinatura
        payload_bytes = json.dumps(payload, separators=(',', ':')).encode('utf-8')
        webhook_log.signature_valid = self.mp.validate_webhook_signature(payload_bytes, signature)
        
        if not webhook_log.signature_valid:
            webhook_log.status = PaymentWebhook.Status.FAILED
            webhook_log.error_message = 'Assinatura inválida'
            webhook_log.save(update_fields=['signature_valid', 'status', 'error_message'])
            logger.warning(f'Webhook com assinatura inválida: {webhook_log.resource_id}')
            return webhook_log
        
        # Verificar duplicata (idempotência)
        if PaymentWebhook.objects.filter(
            provider=Payment.Provider.MERCADO_PAGO,
            resource_id=webhook_log.resource_id,
            status=PaymentWebhook.Status.PROCESSED,
        ).exists():
            webhook_log.status = PaymentWebhook.Status.DUPLICATE
            webhook_log.save(update_fields=['status'])
            logger.info(f'Webhook duplicado ignorado: {webhook_log.resource_id}')
            return webhook_log
        
        # Processar baseado no tipo
        event_type = payload.get('type', '')
        resource_id = payload.get('data', {}).get('id')
        
        if event_type == 'payment' and resource_id:
            self._process_payment_notification(resource_id)
        
        webhook_log.status = PaymentWebhook.Status.PROCESSED
        webhook_log.processed_at = timezone.now()
        webhook_log.save(update_fields=['status', 'processed_at'])
        
        return webhook_log
    
    def _process_payment_notification(self, mp_payment_id: str):
        """Processa notificação de pagamento do Mercado Pago."""
        result = self.mp.get_payment_info(mp_payment_id)
        
        if not result['success']:
            logger.error(f'Falha ao obter info do pagamento {mp_payment_id}')
            return
        
        mp_payment = result['payment']
        external_reference = mp_payment.get('external_reference')
        
        if not external_reference:
            logger.warning(f'Pagamento {mp_payment_id} sem external_reference')
            return
        
        try:
            order = Order.objects.get(pk=external_reference)
        except Order.DoesNotExist:
            logger.warning(f'Pedido {external_reference} não encontrado para pagamento {mp_payment_id}')
            return
        
        # Buscar ou criar Payment
        payment, created = Payment.objects.get_or_create(
            provider=Payment.Provider.MERCADO_PAGO,
            provider_transaction_id=mp_payment_id,
            defaults={
                'order': order,
                'amount': Decimal(str(mp_payment.get('transaction_amount', 0))),
                'currency': mp_payment.get('currency_id', 'BRL'),
                'status': self._map_mp_status(mp_payment.get('status')),
                'method': self._map_mp_method(mp_payment.get('payment_method_id')),
                'payer_email': mp_payment.get('payer', {}).get('email', ''),
                'payment_method_id': mp_payment.get('payment_method_id', ''),
                'webhook_payload': mp_payment,
                'webhook_signature_valid': True,
            }
        )
        
        if not created:
            # Atualizar payment existente
            payment.status = self._map_mp_status(mp_payment.get('status'))
            payment.method = self._map_mp_method(mp_payment.get('payment_method_id'))
            payment.payer_email = mp_payment.get('payer', {}).get('email', '')
            payment.payment_method_id = mp_payment.get('payment_method_id', '')
            payment.webhook_payload = mp_payment
            payment.webhook_received_at = timezone.now()
            payment.save(update_fields=[
                'status', 'method', 'payer_email', 'payment_method_id',
                'webhook_payload', 'webhook_received_at', 'updated_at',
            ])
        
        # Sincronizar status do pedido
        self._sync_order_status(order, payment)
        
        logger.info(f'Pagamento {mp_payment_id} processado: {payment.get_status_display()}')
    
    def _map_mp_status(self, mp_status: str) -> str:
        """Mapeia status do Mercado Pago para nosso modelo."""
        mapping = {
            'pending': Payment.Status.PENDING,
            'in_process': Payment.Status.PROCESSING,
            'approved': Payment.Status.APPROVED,
            'rejected': Payment.Status.REJECTED,
            'cancelled': Payment.Status.CANCELLED,
            'refunded': Payment.Status.REFUNDED,
            'charged_back': Payment.Status.CHARGED_BACK,
        }
        return mapping.get(mp_status, Payment.Status.PENDING)
    
    def _map_mp_method(self, mp_method: str) -> str:
        """Mapeia método do Mercado Pago."""
        if not mp_method:
            return ''
        mapping = {
            'pix': Payment.Method.PIX,
            'credit_card': Payment.Method.CREDIT_CARD,
            'debit_card': Payment.Method.DEBIT_CARD,
            'bolbradesco': Payment.Method.BOLETO,
            'bolbanco24hs': Payment.Method.BOLETO,
            'wallet': Payment.Method.WALLET,
        }
        return mapping.get(mp_method, mp_method)
    
    def _sync_order_status(self, order: Order, payment: Payment):
        """Sincroniza status do pedido com pagamento."""
        if payment.status == Payment.Status.APPROVED:
            if order.status != Order.Status.PAID:
                payment.mark_approved()
                order.mark_paid()
                # Enviar e-mail de confirmação assíncrono
                from apps.payments.tasks import send_order_confirmation_email
                send_order_confirmation_email.delay(order.pk)
        elif payment.status == Payment.Status.REJECTED:
            if order.status == Order.Status.PENDING_PAYMENT:
                order.status = Order.Status.CANCELLED
                order.cancelled_at = timezone.now()
                order.save(update_fields=['status', 'cancelled_at', 'updated_at'])


class DownloadService:
    """Serviço para geração de tokens de download seguro."""
    
    TOKEN_EXPIRY_HOURS = 1
    TOKEN_LENGTH = 32
    
    @staticmethod
    def generate_download_token(order_item: 'OrderItem', request) -> Optional[DownloadToken]:
        """
        Gera token temporário para download do arquivo original.
        Verifica se pedido está pago e item pertence ao pedido.
        """
        from apps.orders.models import Order
        
        # Verificações de segurança
        if not order_item.order.can_download:
            logger.warning(f'Tentativa de download sem pagamento: order {order_item.order.pk}')
            return None
        
        if not order_item.can_download():
            logger.warning(f'Limite de downloads atingido: item {order_item.pk}')
            return None
        
        # Verificar ownership
        if order_item.order.customer != request.user:
            logger.warning(f'Tentativa de download não autorizado: user {request.user.pk}, order {order_item.order.pk}')
            return None
        
        # Gerar token único
        import secrets
        token = secrets.token_urlsafe(DownloadService.TOKEN_LENGTH)
        expires_at = timezone.now() + timezone.timedelta(hours=DownloadService.TOKEN_EXPIRY_HOURS)
        
        download_token = DownloadToken.objects.create(
            order_item=order_item,
            token=token,
            expires_at=expires_at,
            ip_address=request.META.get('REMOTE_ADDR'),
        )
        
        # Registrar download
        order_item.register_download()
        
        logger.info(f'Token de download gerado: {token[:8]}... para item {order_item.pk}')
        return download_token
    
    @staticmethod
    def validate_and_consume_token(token: str, request) -> Optional['OrderItem']:
        """
        Valida token e marca como usado.
        Returns: OrderItem se válido, None caso contrário.
        """
        try:
            download_token = DownloadToken.objects.select_related(
                'order_item__order', 'order_item__photo'
            ).get(token=token)
        except DownloadToken.DoesNotExist:
            logger.warning(f'Token de download inválido: {token[:8]}...')
            return None
        
        if not download_token.is_valid():
            logger.warning(f'Token expirado ou já usado: {token[:8]}...')
            return None
        
        # Verificar se pedido ainda pode fazer download
        if not download_token.order_item.order.can_download:
            logger.warning(f'Pedido não permite mais downloads: {download_token.order_item.order.pk}')
            return None
        
        # Marcar token como usado
        download_token.mark_used(request.META.get('REMOTE_ADDR'))
        
        return download_token.order_item
