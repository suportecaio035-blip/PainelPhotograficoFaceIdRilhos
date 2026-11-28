"""
GhostWire Photo - Payments Models
=================================
Transações financeiras, webhooks, integração Mercado Pago.
"""
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Payment(models.Model):
    """Transação de pagamento."""
    
    class Provider(models.TextChoices):
        MERCADO_PAGO = 'mercado_pago', _('Mercado Pago')
        STRIPE = 'stripe', _('Stripe')
        MANUAL = 'manual', _('Manual')
    
    class Status(models.TextChoices):
        PENDING = 'pending', _('Pendente')
        PROCESSING = 'processing', _('Processando')
        APPROVED = 'approved', _('Aprovado')
        REJECTED = 'rejected', _('Recusado')
        CANCELLED = 'cancelled', _('Cancelado')
        REFUNDED = 'refunded', _('Reembolsado')
        CHARGED_BACK = 'charged_back', _('Estornado')
    
    class Method(models.TextChoices):
        PIX = 'pix', _('PIX')
        CREDIT_CARD = 'credit_card', _('Cartão de Crédito')
        DEBIT_CARD = 'debit_card', _('Cartão de Débito')
        BOLETO = 'boleto', _('Boleto')
        WALLET = 'wallet', _('Saldo Mercado Pago')
    
    order = models.ForeignKey(
        'orders.Order',
        on_delete=models.PROTECT,
        related_name='payments',
        verbose_name=_('pedido'),
    )
    
    provider = models.CharField(
        _('provedor'),
        max_length=20,
        choices=Provider.choices,
        default=Provider.MERCADO_PAGO,
    )
    provider_transaction_id = models.CharField(_('ID da transação no provedor'), max_length=100, unique=True)
    
    amount = models.DecimalField(_('valor'), max_digits=10, decimal_places=2)
    currency = models.CharField(_('moeda'), max_length=3, default='BRL')
    
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    method = models.CharField(_('método'), max_length=20, choices=Method.choices, blank=True)
    
    # Dados do Mercado Pago
    preference_id = models.CharField(_('ID da preferência'), max_length=100, blank=True)
    payment_method_id = models.CharField(_('ID do método de pagamento'), max_length=50, blank=True)
    payer_email = models.EmailField(_('e-mail do pagador'), blank=True)
    
    # Webhook
    webhook_received_at = models.DateTimeField(_('webhook recebido em'), null=True, blank=True)
    webhook_payload = models.JSONField(_('payload do webhook'), default=dict, blank=True)
    webhook_signature_valid = models.BooleanField(_('assinatura válida'), default=False)
    
    paid_at = models.DateTimeField(_('pago em'), null=True, blank=True)
    created_at = models.DateTimeField(_('criado em'), auto_now_add=True)
    updated_at = models.DateTimeField(_('atualizado em'), auto_now=True)
    
    class Meta:
        verbose_name = _('pagamento')
        verbose_name_plural = _('pagamentos')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['order', 'status']),
            models.Index(fields=['provider_transaction_id']),
            models.Index(fields=['preference_id']),
            models.Index(fields=['status', 'created_at']),
        ]
    
    def __str__(self):
        return f'Pagamento #{self.pk} - {self.provider_transaction_id} ({self.get_status_display()})'
    
    def get_status_badge_class(self):
        classes = {
            self.Status.PENDING: 'warning',
            self.Status.PROCESSING: 'info',
            self.Status.APPROVED: 'success',
            self.Status.REJECTED: 'danger',
            self.Status.CANCELLED: 'secondary',
            self.Status.REFUNDED: 'info',
            self.Status.CHARGED_BACK: 'danger',
        }
        return classes.get(self.status, 'secondary')
    
    def mark_approved(self, paid_at=None, method=None):
        self.status = self.Status.APPROVED
        self.paid_at = paid_at or timezone.now()
        if method:
            self.method = method
        self.save(update_fields=['status', 'paid_at', 'method', 'updated_at'])
        
        # Atualizar pedido
        self.order.mark_paid()
    
    def mark_rejected(self):
        self.status = self.Status.REJECTED
        self.save(update_fields=['status', 'updated_at'])
    
    def mark_pending(self):
        self.status = self.Status.PENDING
        self.save(update_fields=['status', 'updated_at'])


class PaymentWebhook(models.Model):
    """Log de webhooks recebidos para auditoria e idempotência."""
    
    class Status(models.TextChoices):
        RECEIVED = 'received', _('Recebido')
        PROCESSED = 'processed', _('Processado')
        FAILED = 'failed', _('Falhou')
        DUPLICATE = 'duplicate', _('Duplicado')
    
    provider = models.CharField(_('provedor'), max_length=20, choices=Payment.Provider.choices)
    event_type = models.CharField(_('tipo de evento'), max_length=100)
    resource_id = models.CharField(_('ID do recurso'), max_length=100)
    
    payload = models.JSONField(_('payload completo'))
    headers = models.JSONField(_('headers'), default=dict, blank=True)
    
    signature_valid = models.BooleanField(_('assinatura válida'), default=False)
    status = models.CharField(_('status'), max_length=20, choices=Status.choices, default=Status.RECEIVED)
    
    error_message = models.TextField(_('erro'), blank=True)
    processed_at = models.DateTimeField(_('processado em'), null=True, blank=True)
    created_at = models.DateTimeField(_('recebido em'), auto_now_add=True)
    
    class Meta:
        verbose_name = _('webhook de pagamento')
        verbose_name_plural = _('webhooks de pagamento')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['provider', 'resource_id']),
            models.Index(fields=['status']),
        ]
    
    def __str__(self):
        return f'Webhook {self.provider} - {self.event_type} - {self.resource_id}'


class DownloadToken(models.Model):
    """Token temporário para download seguro de arquivos originais."""
    
    order_item = models.ForeignKey(
        'orders.OrderItem',
        on_delete=models.CASCADE,
        related_name='download_tokens',
        verbose_name=_('item do pedido'),
    )
    token = models.CharField(_('token'), max_length=64, unique=True)
    expires_at = models.DateTimeField(_('expira em'))
    used_at = models.DateTimeField(_('usado em'), null=True, blank=True)
    ip_address = models.GenericIPAddressField(_('IP'), null=True, blank=True)
    created_at = models.DateTimeField(_('criado em'), auto_now_add=True)
    
    class Meta:
        verbose_name = _('token de download')
        verbose_name_plural = _('tokens de download')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['token']),
            models.Index(fields=['order_item']),
        ]
    
    def __str__(self):
        return f'Token para {self.order_item} (expira {self.expires_at:%d/%m/%Y %H:%M})'
    
    def is_valid(self):
        return not self.used_at and self.expires_at > timezone.now()
    
    def mark_used(self, ip=None):
        self.used_at = timezone.now()
        if ip:
            self.ip_address = ip
        self.save(update_fields=['used_at', 'ip_address'])
