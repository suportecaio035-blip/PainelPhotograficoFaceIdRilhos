"""
GhostWire Photo - Privacy Models
================================
Solicitações de direitos do titular (LGPD Art. 18), logs de auditoria.
"""
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class DataRequest(models.Model):
    """Solicitação de exercício de direitos do titular (LGPD Art. 18)."""
    
    class RequestType(models.TextChoices):
        ACCESS = 'access', _('Confirmação e Acesso')
        CORRECTION = 'correction', _('Correção')
        ANONYMIZATION = 'anonymization', _('Anonimização')
        DELETION = 'deletion', _('Eliminação')
        PORTABILITY = 'portability', _('Portabilidade')
        INFO_SHARING = 'info_sharing', _('Informação sobre Compartilhamento')
        REVOKE_CONSENT = 'revoke_consent', _('Revogação de Consentimento')
        OPPOSE = 'oppose', _('Oposição')
    
    class Status(models.TextChoices):
        PENDING = 'pending', _('Pendente')
        IN_PROGRESS = 'in_progress', _('Em Andamento')
        COMPLETED = 'completed', _('Concluída')
        REJECTED = 'rejected', _('Rejeitada')
        CANCELLED = 'cancelled', _('Cancelada')
    
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='data_requests',
        verbose_name=_('usuário'),
    )
    request_type = models.CharField(
        _('tipo de solicitação'),
        max_length=20,
        choices=RequestType.choices,
    )
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    
    # Detalhes
    description = models.TextField(_('descrição'), blank=True)
    response = models.TextField(_('resposta'), blank=True)
    
    # Metadados
    ip_address = models.GenericIPAddressField(_('IP'), null=True, blank=True)
    user_agent = models.TextField(_('user agent'), blank=True)
    
    completed_at = models.DateTimeField(_('concluída em'), null=True, blank=True)
    created_at = models.DateTimeField(_('criada em'), auto_now_add=True)
    updated_at = models.DateTimeField(_('atualizada em'), auto_now=True)
    
    class Meta:
        verbose_name = _('solicitação de dados')
        verbose_name_plural = _('solicitações de dados')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'status']),
            models.Index(fields=['request_type']),
        ]
    
    def __str__(self):
        return f'{self.get_request_type_display()} - {self.user} ({self.get_status_display()})'
    
    def complete(self, response=''):
        self.status = self.Status.COMPLETED
        self.response = response
        self.completed_at = timezone.now()
        self.save(update_fields=['status', 'response', 'completed_at', 'updated_at'])


class AuditLog(models.Model):
    """Log de auditoria para ações sensíveis."""
    
    class Action(models.TextChoices):
        LOGIN = 'login', _('Login')
        LOGOUT = 'logout', _('Logout')
        PASSWORD_CHANGE = 'password_change', _('Alteração de Senha')
        PROFILE_UPDATE = 'profile_update', _('Atualização de Perfil')
        CONSENT_GIVEN = 'consent_given', _('Consentimento Concedido')
        CONSENT_WITHDRAWN = 'consent_withdrawn', _('Consentimento Retirado')
        FACE_SEARCH = 'face_search', _('Busca Facial')
        FACE_MATCH_FEEDBACK = 'face_match_feedback', _('Feedback de Correspondência')
        PHOTO_UPLOAD = 'photo_upload', _('Upload de Foto')
        PHOTO_DELETE = 'photo_delete', _('Exclusão de Foto')
        ORDER_CREATE = 'order_create', _('Criação de Pedido')
        PAYMENT_INITIATED = 'payment_initiated', _('Pagamento Iniciado')
        PAYMENT_APPROVED = 'payment_approved', _('Pagamento Aprovado')
        DOWNLOAD_INITIATED = 'download_initiated', _('Download Iniciado')
        DOWNLOAD_COMPLETED = 'download_completed', _('Download Concluído')
        DATA_REQUEST = 'data_request', _('Solicitação de Dados')
        DATA_DELETED = 'data_deleted', _('Dados Excluídos')
    
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
        verbose_name=_('usuário'),
    )
    action = models.CharField(_('ação'), max_length=30, choices=Action.choices)
    description = models.TextField(_('descrição'), blank=True)
    
    # Contexto
    ip_address = models.GenericIPAddressField(_('IP'), null=True, blank=True)
    user_agent = models.TextField(_('user agent'), blank=True)
    metadata = models.JSONField(_('metadados'), default=dict, blank=True)
    
    created_at = models.DateTimeField(_('criado em'), auto_now_add=True)
    
    class Meta:
        verbose_name = _('log de auditoria')
        verbose_name_plural = _('logs de auditoria')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'action']),
            models.Index(fields=['action', 'created_at']),
            models.Index(fields=['created_at']),
        ]
    
    def __str__(self):
        user_str = self.user.name if self.user else 'Anônimo'
        return f'{self.get_action_display()} - {user_str} ({self.created_at:%d/%m/%Y %H:%M})'


class DownloadLog(models.Model):
    """Log de downloads de arquivos originais."""
    
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='download_logs',
        verbose_name=_('usuário'),
    )
    order_item = models.ForeignKey(
        'orders.OrderItem',
        on_delete=models.CASCADE,
        related_name='download_logs',
        verbose_name=_('item do pedido'),
    )
    token = models.CharField(_('token'), max_length=64)
    ip_address = models.GenericIPAddressField(_('IP'), null=True, blank=True)
    user_agent = models.TextField(_('user agent'), blank=True)
    downloaded_at = models.DateTimeField(_('baixado em'), auto_now_add=True)
    
    class Meta:
        verbose_name = _('log de download')
        verbose_name_plural = _('logs de download')
        ordering = ['-downloaded_at']
        indexes = [
            models.Index(fields=['user', 'downloaded_at']),
            models.Index(fields=['order_item']),
        ]
    
    def __str__(self):
        return f'Download {self.order_item} por {self.user or "Anônimo"}'
