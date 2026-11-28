"""
GhostWire Photo - Recognition Models
====================================
Referências faciais, consentimento biométrico, buscas.
"""
import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class FaceReference(models.Model):
    """Referência de rosto indexado no serviço facial (Amazon Rekognition)."""
    
    class ProcessingStatus(models.TextChoices):
        PENDING = 'pending', _('Pendente')
        INDEXING = 'indexing', _('Indexando')
        INDEXED = 'indexed', _('Indexado')
        FAILED = 'failed', _('Falhou')
        DELETED = 'deleted', _('Deletado')
    
    photo = models.ForeignKey(
        'photos.Photo',
        on_delete=models.CASCADE,
        related_name='face_references',
        verbose_name=_('fotografia'),
    )
    event = models.ForeignKey(
        'events.Event',
        on_delete=models.CASCADE,
        related_name='face_references',
        verbose_name=_('evento'),
    )
    
    # Identificador do provedor (Rekognition FaceId)
    provider_face_id = models.CharField(_('ID do provedor'), max_length=100, unique=True)
    provider = models.CharField(_('provedor'), max_length=50, default='aws_rekognition')
    
    # Metadados da detecção
    bounding_box = models.JSONField(_('bounding box'), default=dict)  # {left, top, width, height}
    confidence = models.DecimalField(_('confiança detecção'), max_digits=5, decimal_places=2, null=True, blank=True)
    
    # Status
    processing_status = models.CharField(
        _('status de processamento'),
        max_length=20,
        choices=ProcessingStatus.choices,
        default=ProcessingStatus.PENDING,
    )
    processing_error = models.TextField(_('erro'), blank=True)
    indexed_at = models.DateTimeField(_('indexado em'), null=True, blank=True)
    
    created_at = models.DateTimeField(_('criado em'), auto_now_add=True)
    updated_at = models.DateTimeField(_('atualizado em'), auto_now=True)
    
    class Meta:
        verbose_name = _('referência facial')
        verbose_name_plural = _('referências faciais')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['event', 'processing_status']),
            models.Index(fields=['provider_face_id']),
            models.Index(fields=['photo']),
        ]
    
    def __str__(self):
        return f'Face {self.provider_face_id[:8]}... ({self.photo.filename})'
    
    def mark_indexing(self):
        self.processing_status = self.ProcessingStatus.INDEXING
        self.save(update_fields=['processing_status', 'updated_at'])
    
    def mark_indexed(self):
        self.processing_status = self.ProcessingStatus.INDEXED
        self.indexed_at = timezone.now()
        self.save(update_fields=['processing_status', 'indexed_at', 'updated_at'])
    
    def mark_failed(self, error):
        self.processing_status = self.ProcessingStatus.FAILED
        self.processing_error = error
        self.save(update_fields=['processing_status', 'processing_error', 'updated_at'])
    
    def mark_deleted(self):
        self.processing_status = self.ProcessingStatus.DELETED
        self.save(update_fields=['processing_status', 'updated_at'])


class BiometricConsent(models.Model):
    """Registro de consentimento para tratamento de dados biométricos."""
    
    class ConsentStatus(models.TextChoices):
        PENDING = 'pending', _('Pendente')
        GIVEN = 'given', _('Concedido')
        WITHDRAWN = 'withdrawn', _('Retirado')
        EXPIRED = 'expired', _('Expirado')
    
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='biometric_consents',
        verbose_name=_('usuário'),
    )
    event = models.ForeignKey(
        'events.Event',
        on_delete=models.CASCADE,
        related_name='biometric_consents',
        verbose_name=_('evento'),
    )
    
    purpose = models.TextField(_('finalidade'), default='Busca de fotografias do participante no evento via reconhecimento facial')
    notice_version = models.CharField(_('versão do aviso'), max_length=20)
    consent_status = models.CharField(
        _('status do consentimento'),
        max_length=20,
        choices=ConsentStatus.choices,
        default=ConsentStatus.PENDING,
    )
    
    consented_at = models.DateTimeField(_('consentido em'), null=True, blank=True)
    withdrawn_at = models.DateTimeField(_('retirado em'), null=True, blank=True)
    
    # Dados da selfie (metadados, não a imagem)
    selfie_hash = models.CharField(_('hash da selfie'), max_length=64, blank=True)  # SHA256
    selfie_stored = models.BooleanField(_('selfie armazenada'), default=False)
    selfie_deleted_at = models.DateTimeField(_('selfie deletada em'), null=True, blank=True)
    
    # IP e User-Agent para auditoria
    ip_address = models.GenericIPAddressField(_('IP'), null=True, blank=True)
    user_agent = models.TextField(_('user agent'), blank=True)
    
    created_at = models.DateTimeField(_('criado em'), auto_now_add=True)
    updated_at = models.DateTimeField(_('atualizado em'), auto_now=True)
    
    class Meta:
        verbose_name = _('consentimento biométrico')
        verbose_name_plural = _('consentimentos biométricos')
        ordering = ['-created_at']
        unique_together = ['user', 'event']
        indexes = [
            models.Index(fields=['user', 'event']),
            models.Index(fields=['consent_status']),
        ]
    
    def __str__(self):
        return f'{self.user} - {self.event} ({self.get_consent_status_display()})'
    
    def give_consent(self, notice_version, ip=None, ua=None):
        self.consent_status = self.ConsentStatus.GIVEN
        self.consented_at = timezone.now()
        self.notice_version = notice_version
        if ip:
            self.ip_address = ip
        if ua:
            self.user_agent = ua
        self.save(update_fields=['consent_status', 'consented_at', 'notice_version', 'ip_address', 'user_agent', 'updated_at'])
    
    def withdraw_consent(self):
        self.consent_status = self.ConsentStatus.WITHDRAWN
        self.withdrawn_at = timezone.now()
        self.save(update_fields=['consent_status', 'withdrawn_at', 'updated_at'])
    
    def is_valid(self):
        return self.consent_status == self.ConsentStatus.GIVEN


class FaceSearch(models.Model):
    """Registro de buscas faciais realizadas."""
    
    class Status(models.TextChoices):
        PENDING = 'pending', _('Pendente')
        COMPLETED = 'completed', _('Concluída')
        FAILED = 'failed', _('Falhou')
        NO_MATCHES = 'no_matches', _('Sem Correspondências')
    
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='face_searches',
        verbose_name=_('usuário'),
    )
    event = models.ForeignKey(
        'events.Event',
        on_delete=models.CASCADE,
        related_name='face_searches',
        verbose_name=_('evento'),
    )
    consent = models.ForeignKey(
        BiometricConsent,
        on_delete=models.PROTECT,
        related_name='searches',
        verbose_name=_('consentimento'),
    )
    
    # Selfie usada na busca (metadados)
    selfie_hash = models.CharField(_('hash da selfie'), max_length=64)
    selfie_deleted = models.BooleanField(_('selfie deletada'), default=False)
    
    # Resultados
    status = models.CharField(_('status'), max_length=20, choices=Status.choices, default=Status.PENDING)
    matches_found = models.PositiveIntegerField(_('correspondências encontradas'), default=0)
    max_similarity = models.DecimalField(_('similaridade máxima'), max_digits=5, decimal_places=2, null=True, blank=True)
    
    # Configuração usada
    similarity_threshold = models.PositiveIntegerField(_('limiar similaridade'), default=90)
    max_faces = models.PositiveIntegerField(_('máx faces'), default=50)
    
    error_message = models.TextField(_('erro'), blank=True)
    completed_at = models.DateTimeField(_('concluída em'), null=True, blank=True)
    created_at = models.DateTimeField(_('criada em'), auto_now_add=True)
    
    class Meta:
        verbose_name = _('busca facial')
        verbose_name_plural = _('buscas faciais')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'event']),
            models.Index(fields=['status']),
        ]
    
    def __str__(self):
        return f'Busca #{self.pk} - {self.user} em {self.event} ({self.matches_found} resultados)'


class FaceMatch(models.Model):
    """Correspondência encontrada em uma busca facial."""
    search = models.ForeignKey(
        FaceSearch,
        on_delete=models.CASCADE,
        related_name='matches',
        verbose_name=_('busca'),
    )
    face_reference = models.ForeignKey(
        FaceReference,
        on_delete=models.CASCADE,
        related_name='matches',
        verbose_name=_('referência facial'),
    )
    photo = models.ForeignKey(
        'photos.Photo',
        on_delete=models.CASCADE,
        related_name='face_matches',
        verbose_name=_('fotografia'),
    )
    
    similarity = models.DecimalField(_('similaridade'), max_digits=5, decimal_places=2)
    confidence = models.DecimalField(_('confiança'), max_digits=5, decimal_places=2, null=True, blank=True)
    
    # Feedback do usuário
    user_feedback = models.CharField(_('feedback'), max_length=20, choices=[
        ('pending', _('Pendente')),
        ('correct', _('Correto')),
        ('incorrect', _('Incorreto')),
    ], default='pending')
    feedback_at = models.DateTimeField(_('feedback em'), null=True, blank=True)
    
    created_at = models.DateTimeField(_('criado em'), auto_now_add=True)
    
    class Meta:
        verbose_name = _('correspondência facial')
        verbose_name_plural = _('correspondências faciais')
        ordering = ['-similarity']
        unique_together = ['search', 'face_reference']
    
    def __str__(self):
        return f'{self.similarity}% - {self.photo.filename}'
    
    def mark_correct(self):
        self.user_feedback = 'correct'
        self.feedback_at = timezone.now()
        self.save(update_fields=['user_feedback', 'feedback_at'])
    
    def mark_incorrect(self):
        self.user_feedback = 'incorrect'
        self.feedback_at = timezone.now()
        self.save(update_fields=['user_feedback', 'feedback_at'])
