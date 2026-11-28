"""
GhostWire Photo - Photos Models
===============================
Fotografias com armazenamento privado, prévias, marca-d'água e status.
"""
import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


def photo_original_path(instance, filename):
    """Caminho para arquivo original no storage privado."""
    ext = filename.split('.')[-1].lower()
    return f'{settings.GHOSTWIRE_ORIGINALS_PREFIX}{instance.event_id}/{uuid.uuid4()}.{ext}'


def photo_preview_path(instance, filename):
    """Caminho para prévia no storage (pode ser público para CDN)."""
    ext = filename.split('.')[-1].lower()
    return f'{settings.GHOSTWIRE_PREVIEWS_PREFIX}{instance.event_id}/{uuid.uuid4()}.{ext}'


class Photo(models.Model):
    """Fotografia pertencente a um evento."""
    
    class ProcessingStatus(models.TextChoices):
        UPLOADED = 'uploaded', _('Enviada')
        VALIDATING = 'validating', _('Validando')
        GENERATING_PREVIEW = 'generating_preview', _('Gerando Prévia')
        QUEUED = 'queued', _('Na Fila')
        PROCESSING = 'processing', _('Processando Facial')
        COMPLETED = 'completed', _('Concluída')
        FAILED = 'failed', _('Falhou')
    
    class MimeType(models.TextChoices):
        JPEG = 'image/jpeg', _('JPEG')
        PNG = 'image/png', _('PNG')
        WEBP = 'image/webp', _('WebP')
        HEIC = 'image/heic', _('HEIC')
        HEIF = 'image/heif', _('HEIF')
    
    event = models.ForeignKey(
        'events.Event',
        on_delete=models.CASCADE,
        related_name='photos',
        verbose_name=_('evento'),
    )
    gallery = models.ForeignKey(
        'events.Gallery',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='photos',
        verbose_name=_('galeria'),
    )
    
    # Arquivo original (privado)
    original_file = models.FileField(
        _('arquivo original'),
        upload_to=photo_original_path,
        storage=None,  # Usa DEFAULT_FILE_STORAGE configurado
    )
    original_storage_key = models.CharField(_('chave de storage original'), max_length=500)
    
    # Prévia com marca-d'água (pode ser pública)
    preview_file = models.FileField(
        _('arquivo de prévia'),
        upload_to=photo_preview_path,
        storage=None,
        null=True,
        blank=True,
    )
    preview_storage_key = models.CharField(_('chave de storage prévia'), max_length=500, blank=True)
    
    # Metadados
    filename = models.CharField(_('nome do arquivo'), max_length=255)
    mime_type = models.CharField(_('tipo MIME'), max_length=50, choices=MimeType.choices)
    file_size = models.PositiveIntegerField(_('tamanho (bytes)'))
    width = models.PositiveIntegerField(_('largura'), null=True, blank=True)
    height = models.PositiveIntegerField(_('altura'), null=True, blank=True)
    
    # Processamento
    processing_status = models.CharField(
        _('status de processamento'),
        max_length=30,
        choices=ProcessingStatus.choices,
        default=ProcessingStatus.UPLOADED,
    )
    processing_error = models.TextField(_('erro de processamento'), blank=True)
    processing_started_at = models.DateTimeField(_('processamento iniciado em'), null=True, blank=True)
    processing_completed_at = models.DateTimeField(_('processamento concluído em'), null=True, blank=True)
    
    # Comercial
    price = models.DecimalField(_('preço'), max_digits=10, decimal_places=2, default=0)
    is_available = models.BooleanField(_('disponível para venda'), default=True)
    
    created_at = models.DateTimeField(_('criado em'), auto_now_add=True)
    updated_at = models.DateTimeField(_('atualizado em'), auto_now=True)
    
    class Meta:
        verbose_name = _('fotografia')
        verbose_name_plural = _('fotografias')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['event', 'processing_status']),
            models.Index(fields=['event', 'is_available']),
            models.Index(fields=['processing_status']),
            models.Index(fields=['created_at']),
        ]
    
    def __str__(self):
        return f'{self.filename} ({self.event.title})'
    
    @property
    def preview_url(self):
        """URL da prévia (pode ser pública ou assinada)."""
        if self.preview_file:
            return self.preview_file.url
        return None
    
    @property
    def original_url(self):
        """URL do original (sempre assinada/temporária - não usar diretamente)."""
        if self.original_file:
            return self.original_file.url
        return None
    
    def get_signed_download_url(self, expiry=3600):
        """Gera URL assinada para download do original."""
        if self.original_file and hasattr(self.original_file.storage, 'url'):
            # Para S3Boto3Storage, o url() já gera URL assinada se AWS_QUERYSTRING_AUTH=True
            return self.original_file.url
        return None
    
    def mark_processing(self):
        self.processing_status = self.ProcessingStatus.PROCESSING
        self.processing_started_at = timezone.now()
        self.processing_error = ''
        self.save(update_fields=['processing_status', 'processing_started_at', 'processing_error', 'updated_at'])
    
    def mark_completed(self):
        self.processing_status = self.ProcessingStatus.COMPLETED
        self.processing_completed_at = timezone.now()
        self.save(update_fields=['processing_status', 'processing_completed_at', 'updated_at'])
    
    def mark_failed(self, error):
        self.processing_status = self.ProcessingStatus.FAILED
        self.processing_error = error
        self.processing_completed_at = timezone.now()
        self.save(update_fields=['processing_status', 'processing_error', 'processing_completed_at', 'updated_at'])


class PhotoBatch(models.Model):
    """Lote de upload para rastreamento de uploads em massa."""
    event = models.ForeignKey(
        'events.Event',
        on_delete=models.CASCADE,
        related_name='upload_batches',
        verbose_name=_('evento'),
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='upload_batches',
        verbose_name=_('enviado por'),
    )
    total_files = models.PositiveIntegerField(_('total de arquivos'), default=0)
    processed_files = models.PositiveIntegerField(_('arquivos processados'), default=0)
    failed_files = models.PositiveIntegerField(_('arquivos com falha'), default=0)
    status = models.CharField(_('status'), max_length=20, choices=[
        ('pending', _('Pendente')),
        ('processing', _('Processando')),
        ('completed', _('Concluído')),
        ('partial', _('Parcial')),
        ('failed', _('Falhou')),
    ], default='pending')
    created_at = models.DateTimeField(_('criado em'), auto_now_add=True)
    completed_at = models.DateTimeField(_('concluído em'), null=True, blank=True)
    
    class Meta:
        verbose_name = _('lote de upload')
        verbose_name_plural = _('lotes de upload')
        ordering = ['-created_at']
    
    def __str__(self):
        return f'Lote #{self.pk} - {self.event.title} ({self.processed_files}/{self.total_files})'
