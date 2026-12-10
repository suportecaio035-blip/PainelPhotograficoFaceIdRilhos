"""
GhostWire Photo - Orders Models
===============================
Pedidos e itens de fotografias.
"""
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Order(models.Model):
    """Pedido de fotografias."""

    class Status(models.TextChoices):
        DRAFT = 'draft', _('Rascunho')
        PENDING_PAYMENT = 'pending_payment', _('Aguardando Pagamento')
        PAID = 'paid', _('Pago')
        COMPLETED = 'completed', _('Concluído')
        CANCELLED = 'cancelled', _('Cancelado')
        REFUNDED = 'refunded', _('Reembolsado')

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='orders',
        verbose_name=_('cliente'),
    )
    guest_email = models.EmailField(_('e-mail do convidado'), blank=True)
    guest_token = models.CharField(_('token do convidado'), max_length=64, blank=True)
    event = models.ForeignKey(
        'events.Event',
        on_delete=models.PROTECT,
        related_name='orders',
        verbose_name=_('evento'),
    )
    
    total_amount = models.DecimalField(_('valor total'), max_digits=10, decimal_places=2, default=0)
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    
    # Metadados
    ip_address = models.GenericIPAddressField(_('IP'), null=True, blank=True)
    user_agent = models.TextField(_('user agent'), blank=True)
    
    paid_at = models.DateTimeField(_('pago em'), null=True, blank=True)
    completed_at = models.DateTimeField(_('concluído em'), null=True, blank=True)
    cancelled_at = models.DateTimeField(_('cancelado em'), null=True, blank=True)
    
    created_at = models.DateTimeField(_('criado em'), auto_now_add=True)
    updated_at = models.DateTimeField(_('atualizado em'), auto_now=True)
    
    class Meta:
        verbose_name = _('pedido')
        verbose_name_plural = _('pedidos')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['customer', 'status']),
            models.Index(fields=['event', 'status']),
            models.Index(fields=['status', 'created_at']),
        ]
    
    def __str__(self):
        return f'Pedido #{self.pk} - {self.customer.name} - {self.get_status_display()}'
    
    def get_status_badge_class(self):
        classes = {
            self.Status.DRAFT: 'secondary',
            self.Status.PENDING_PAYMENT: 'warning',
            self.Status.PAID: 'success',
            self.Status.COMPLETED: 'info',
            self.Status.CANCELLED: 'secondary',
            self.Status.REFUNDED: 'danger',
        }
        return classes.get(self.status, 'secondary')
    
    def calculate_total(self):
        """Recalcula total baseado nos itens."""
        total = sum(item.unit_price for item in self.items.all())
        self.total_amount = total
        self.save(update_fields=['total_amount', 'updated_at'])
        return total
    
    def mark_paid(self):
        self.status = self.Status.PAID
        self.paid_at = timezone.now()
        self.save(update_fields=['status', 'paid_at', 'updated_at'])
    
    def mark_completed(self):
        self.status = self.Status.COMPLETED
        self.completed_at = timezone.now()
        self.save(update_fields=['status', 'completed_at', 'updated_at'])
    
    def cancel(self):
        if self.status in [self.Status.DRAFT, self.Status.PENDING_PAYMENT]:
            self.status = self.Status.CANCELLED
            self.cancelled_at = timezone.now()
            self.save(update_fields=['status', 'cancelled_at', 'updated_at'])
            return True
        return False
    
    @property
    def can_download(self):
        return self.status in [self.Status.PAID, self.Status.COMPLETED]

    @property
    def is_guest_order(self):
        return self.customer is None

    def get_owner_identifier(self):
        """Retorna identificador único para verificação de propriedade."""
        if self.customer:
            return f'user:{self.customer.pk}'
        return f'guest:{self.guest_token}'

    def get_contact_email(self):
        """Retorna e-mail para notificações."""
        if self.customer:
            return self.customer.email
        return self.guest_email


class OrderItem(models.Model):
    """Item do pedido (uma fotografia)."""
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='items',
        verbose_name=_('pedido'),
    )
    photo = models.ForeignKey(
        'photos.Photo',
        on_delete=models.PROTECT,
        related_name='order_items',
        verbose_name=_('fotografia'),
    )
    unit_price = models.DecimalField(_('preço unitário'), max_digits=10, decimal_places=2)
    
    # Controle de download
    download_count = models.PositiveIntegerField(_('downloads realizados'), default=0)
    max_downloads = models.PositiveIntegerField(_('máximo de downloads'), default=5)
    last_downloaded_at = models.DateTimeField(_('último download'), null=True, blank=True)
    
    created_at = models.DateTimeField(_('criado em'), auto_now_add=True)
    
    class Meta:
        verbose_name = _('item do pedido')
        verbose_name_plural = _('itens do pedido')
        unique_together = ['order', 'photo']
        indexes = [
            models.Index(fields=['order']),
            models.Index(fields=['photo']),
        ]
    
    def __str__(self):
        return f'{self.photo.filename} (R$ {self.unit_price})'
    
    def can_download(self):
        return self.download_count < self.max_downloads
    
    def register_download(self):
        self.download_count += 1
        self.last_downloaded_at = timezone.now()
        self.save(update_fields=['download_count', 'last_downloaded_at'])


class Cart(models.Model):
    """Carrinho temporário (session-based, mas persistido para usuários logados)."""
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='cart',
        verbose_name=_('usuário'),
    )
    event = models.ForeignKey(
        'events.Event',
        on_delete=models.CASCADE,
        related_name='carts',
        verbose_name=_('evento'),
    )
    created_at = models.DateTimeField(_('criado em'), auto_now_add=True)
    updated_at = models.DateTimeField(_('atualizado em'), auto_now=True)
    
    class Meta:
        verbose_name = _('carrinho')
        verbose_name_plural = _('carrinhos')
    
    def __str__(self):
        return f'Carrinho de {self.user} - {self.event}'
    
    @property
    def total(self):
        return sum(item.photo.price for item in self.items.all())
    
    @property
    def count(self):
        return self.items.count()


class CartItem(models.Model):
    """Item do carrinho."""
    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name='items',
        verbose_name=_('carrinho'),
    )
    photo = models.ForeignKey(
        'photos.Photo',
        on_delete=models.CASCADE,
        related_name='cart_items',
        verbose_name=_('fotografia'),
    )
    added_at = models.DateTimeField(_('adicionado em'), auto_now_add=True)

    class Meta:
        verbose_name = _('item do carrinho')
        verbose_name_plural = _('itens do carrinho')
        unique_together = ['cart', 'photo']

    def __str__(self):
        return f'{self.photo.filename} no carrinho'
