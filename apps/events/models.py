"""
GhostWire Photo - Events Models
===============================
Evento fotográfico com gestão de status e fotógrafo responsável.
"""
import hashlib
import secrets
import string
from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Event(models.Model):
    """Evento fotográfico (ex: casamento, formatura, show)."""

    class ProcessingStatus(models.TextChoices):
        PENDING = 'pending', _('Pendente')
        PROCESSING = 'processing', _('Processando')
        COMPLETED = 'completed', _('Concluído')
        FAILED = 'failed', _('Falhou')
        PARTIAL = 'partial', _('Parcial')

    photographer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='events',
        verbose_name=_('fotógrafo'),
    )
    title = models.CharField(_('título'), max_length=200)
    description = models.TextField(_('descrição'), blank=True)
    event_date = models.DateField(_('data do evento'))
    cover_image = models.ForeignKey(
        'photos.Photo',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='cover_for_event',
        verbose_name=_('imagem de capa'),
    )
    is_published = models.BooleanField(_('publicado'), default=False)
    published_at = models.DateTimeField(_('publicado em'), null=True, blank=True)

    # Reconhecimento facial
    facial_recognition_enabled = models.BooleanField(_('reconhecimento facial ativo'), default=True)
    facial_recognition_password_hash = models.CharField(_('hash da senha facial'), max_length=128, blank=True)

    # Status de processamento facial
    processing_status = models.CharField(
        _('status de processamento'),
        max_length=20,
        choices=ProcessingStatus.choices,
        default=ProcessingStatus.PENDING,
    )
    processing_started_at = models.DateTimeField(_('processamento iniciado em'), null=True, blank=True)
    processing_completed_at = models.DateTimeField(_('processamento concluído em'), null=True, blank=True)
    processing_error = models.TextField(_('erro de processamento'), blank=True)

    created_at = models.DateTimeField(_('criado em'), auto_now_add=True)
    updated_at = models.DateTimeField(_('atualizado em'), auto_now=True)
    
    class Meta:
        verbose_name = _('evento')
        verbose_name_plural = _('eventos')
        ordering = ['-event_date', '-created_at']
        indexes = [
            models.Index(fields=['photographer', 'is_published']),
            models.Index(fields=['event_date']),
            models.Index(fields=['is_published', 'processing_status']),
            models.Index(fields=['created_at']),
        ]
    
    def __str__(self):
        return f'{self.title} ({self.event_date:%d/%m/%Y})'
    
    def get_absolute_url(self):
        return reverse('events:event_detail', kwargs={'pk': self.pk})
    
    def get_public_url(self):
        """URL pública para participantes (requer evento publicado)."""
        if self.is_published:
            return reverse('events:event_public', kwargs={'pk': self.pk})
        return None
    
    @property
    def photo_count(self):
        return self.photos.count()
    
    @property
    def published_photo_count(self):
        return self.photos.filter(processing_status='completed').count()
    
    def can_be_published(self):
        """Verifica se evento pode ser publicado."""
        return (
            self.photo_count > 0 and
            self.published_photo_count > 0 and
            self.processing_status in [self.ProcessingStatus.COMPLETED, self.ProcessingStatus.PARTIAL]
        )
    
    def publish(self):
        """Publica o evento."""
        if self.can_be_published():
            self.is_published = True
            self.published_at = timezone.now()
            self.save(update_fields=['is_published', 'published_at', 'updated_at'])
            return True
        return False
    
    def unpublish(self):
        """Despublica o evento."""
        self.is_published = False
        self.published_at = None
        self.save(update_fields=['is_published', 'published_at', 'updated_at'])
    
    def start_processing(self):
        """Marca início do processamento facial."""
        self.processing_status = self.ProcessingStatus.PROCESSING
        self.processing_started_at = timezone.now()
        self.processing_error = ''
        self.save(update_fields=['processing_status', 'processing_started_at', 'processing_error', 'updated_at'])
    
    def complete_processing(self, success=True, error=''):
        """Marca conclusão do processamento."""
        if success:
            self.processing_status = self.ProcessingStatus.COMPLETED
            self.processing_completed_at = timezone.now()
        else:
            self.processing_status = self.ProcessingStatus.FAILED
            self.processing_error = error
        self.save(update_fields=['processing_status', 'processing_completed_at', 'processing_error', 'updated_at'])
    
    def mark_partial(self):
        """Marca como processamento parcial (algumas fotos falharam)."""
        self.processing_status = self.ProcessingStatus.PARTIAL
        self.processing_completed_at = timezone.now()
        self.save(update_fields=['processing_status', 'processing_completed_at', 'updated_at'])

    @staticmethod
    def generate_facial_password(length=12):
        """Gera senha aleatória segura para reconhecimento facial."""
        alphabet = string.ascii_letters + string.digits
        return ''.join(secrets.choice(alphabet) for _ in range(length))

    def set_facial_recognition_password(self, password):
        """Define a senha para ativar/desativar reconhecimento facial (hash SHA-256)."""
        if password:
            self.facial_recognition_password_hash = hashlib.sha256(password.encode()).hexdigest()
        else:
            self.facial_recognition_password_hash = ''

    def ensure_facial_password(self):
        """Garante que existe uma senha segura se não houver nenhuma."""
        if not self.facial_recognition_password_hash:
            password = self.generate_facial_password()
            self.set_facial_recognition_password(password)
            self.save(update_fields=['facial_recognition_password_hash', 'updated_at'])
            return password
        return None

    def check_facial_recognition_password(self, password):
        """Verifica se a senha está correta."""
        if not self.facial_recognition_password_hash:
            return False
        return self.facial_recognition_password_hash == hashlib.sha256(password.encode()).hexdigest()

    def toggle_facial_recognition(self, password):
        """Alterna o reconhecimento facial se a senha estiver correta."""
        if self.check_facial_recognition_password(password):
            self.facial_recognition_enabled = not self.facial_recognition_enabled
            self.save(update_fields=['facial_recognition_enabled', 'updated_at'])
            return True
        return False


class Gallery(models.Model):
    """Galeria dentro de um evento (opcional, para organizar fotos por sessão/momento)."""
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='galleries',
        verbose_name=_('evento'),
    )
    name = models.CharField(_('nome'), max_length=100)
    description = models.TextField(_('descrição'), blank=True)
    order = models.PositiveIntegerField(_('ordem'), default=0)
    is_public = models.BooleanField(_('pública'), default=True)
    created_at = models.DateTimeField(_('criada em'), auto_now_add=True)
    
    class Meta:
        verbose_name = _('galeria')
        verbose_name_plural = _('galerias')
        ordering = ['order', 'name']
        unique_together = ['event', 'name']
    
    def __str__(self):
        return f'{self.event.title} - {self.name}'
