"""
GhostWire Photo - Photos Celery Tasks
=====================================
Tarefas assíncronas para processamento de fotos.
"""
import logging
from celery import shared_task
from django.conf import settings

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def generate_photo_preview(self, photo_id: int):
    """Gera prévia com marca-d'água para uma foto."""
    from apps.photos.models import Photo
    from apps.photos.storage import generate_preview_with_watermark, save_preview_file, delete_photo_files
    from apps.photos.services import PhotoDeletionService
    
    try:
        photo = Photo.objects.get(pk=photo_id)
    except Photo.DoesNotExist:
        logger.warning(f'Photo {photo_id} não encontrada para gerar prévia')
        return
    
    try:
        photo.processing_status = Photo.ProcessingStatus.GENERATING_PREVIEW
        photo.save(update_fields=['processing_status', 'updated_at'])
        
        # Abrir arquivo original do storage
        original_file = photo.original_file.open('rb')
        
        # Gerar prévia
        preview_content = generate_preview_with_watermark(original_file)
        original_file.close()
        
        # Salvar prévia
        preview_key, _ = save_preview_file(photo.event_id, preview_content, photo.filename)
        
        photo.preview_file = preview_key
        photo.preview_storage_key = preview_key
        photo.processing_status = Photo.ProcessingStatus.QUEUED
        photo.save(update_fields=['preview_file', 'preview_storage_key', 'processing_status', 'updated_at'])
        
        logger.info(f'Prévia gerada para foto {photo_id}')
        
        # Disparar processamento facial
        from apps.recognition.tasks import process_photo_faces
        process_photo_faces.delay(photo_id)
        
    except Exception as exc:
        logger.exception(f'Erro ao gerar prévia para foto {photo_id}')
        photo.processing_status = Photo.ProcessingStatus.FAILED
        photo.processing_error = f'Erro na prévia: {str(exc)}'
        photo.save(update_fields=['processing_status', 'processing_error', 'updated_at'])
        
        # Tentar retry
        try:
            raise self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            logger.error(f'Max retries exceeded para foto {photo_id}')


@shared_task
def batch_generate_previews(event_id: int):
    """Gera prévias para todas as fotos de um evento que não têm."""
    from apps.photos.models import Photo
    from apps.events.models import Event
    
    try:
        event = Event.objects.get(pk=event_id)
    except Event.DoesNotExist:
        return
    
    photos = event.photos.filter(
        preview_file='',
        processing_status__in=[Photo.ProcessingStatus.UPLOADED, Photo.ProcessingStatus.VALIDATING]
    )
    
    for photo in photos:
        generate_photo_preview.delay(photo.pk)
    
    logger.info(f'Enfileiradas {photos.count()} prévias para evento {event_id}')


@shared_task
def cleanup_orphaned_files():
    """Limpeza de arquivos órfãos no storage (rodar periodicamente)."""
    # TODO: Implementar verificação de arquivos no storage vs DB
    logger.info('Limpeza de arquivos órfãos iniciada')
    pass
