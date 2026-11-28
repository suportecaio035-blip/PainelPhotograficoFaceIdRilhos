"""
GhostWire Photo - Photos Services
=================================
Regras de negócio para upload, processamento, validação de fotos.
"""
import logging
from typing import List, Tuple, Optional

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.events.models import Event
from apps.photos.models import Photo, PhotoBatch
from apps.photos.storage import (
    validate_image_file,
    get_image_dimensions,
    generate_preview_with_watermark,
    save_original_file,
    save_preview_file,
    delete_photo_files,
)

logger = logging.getLogger(__name__)


class PhotoUploadService:
    """Serviço para upload e processamento de fotos."""
    
    def __init__(self, event: Event, uploaded_by=None):
        self.event = event
        self.uploaded_by = uploaded_by
        self.batch = None
    
    def create_batch(self, total_files: int) -> PhotoBatch:
        """Cria lote de upload."""
        self.batch = PhotoBatch.objects.create(
            event=self.event,
            uploaded_by=self.uploaded_by,
            total_files=total_files,
            status='processing',
        )
        # Atualizar status do evento
        self.event.start_processing()
        return self.batch
    
    @transaction.atomic
    def process_uploaded_files(self, files: List) -> Tuple[int, int, List[dict]]:
        """
        Processa lista de arquivos enviados.
        Returns: (success_count, failed_count, errors_list)
        """
        if not self.batch:
            self.create_batch(len(files))
        
        success_count = 0
        failed_count = 0
        errors = []
        
        for idx, file in enumerate(files):
            try:
                photo = self._process_single_file(file)
                if photo:
                    success_count += 1
                else:
                    failed_count += 1
                    errors.append({'file': file.name, 'error': 'Falha no processamento'})
            except Exception as e:
                failed_count += 1
                errors.append({'file': file.name, 'error': str(e)})
                logger.exception(f'Erro ao processar {file.name}')
            
            # Atualizar progresso do batch
            self.batch.processed_files = success_count
            self.batch.failed_files = failed_count
            self.batch.save(update_fields=['processed_files', 'failed_files'])
        
        # Finalizar batch
        if failed_count == 0:
            self.batch.status = 'completed'
        elif success_count == 0:
            self.batch.status = 'failed'
        else:
            self.batch.status = 'partial'
        self.batch.completed_at = timezone.now()
        self.batch.save(update_fields=['status', 'completed_at'])
        
        # Atualizar status do evento
        self._update_event_status()
        
        return success_count, failed_count, errors
    
    def _process_single_file(self, file) -> Optional[Photo]:
        """Processa um único arquivo."""
        # Validar
        is_valid, error, mime_type = validate_image_file(file)
        if not is_valid:
            raise ValueError(error)
        
        # Dimensões
        width, height = get_image_dimensions(file)
        
        # Salvar original
        original_key, saved_name = save_original_file(self.event.pk, file, file.name)
        
        # Criar registro Photo
        photo = Photo.objects.create(
            event=self.event,
            original_file=original_key,
            original_storage_key=original_key,
            filename=saved_name,
            mime_type=mime_type,
            file_size=file.size,
            width=width,
            height=height,
            processing_status=Photo.ProcessingStatus.GENERATING_PREVIEW,
        )
        
        # Gerar prévia com marca-d'água
        try:
            file.seek(0)
            preview_content = generate_preview_with_watermark(file)
            preview_key, _ = save_preview_file(self.event.pk, preview_content, file.name)
            
            photo.preview_file = preview_key
            photo.preview_storage_key = preview_key
            photo.processing_status = Photo.ProcessingStatus.QUEUED
            photo.save(update_fields=['preview_file', 'preview_storage_key', 'processing_status', 'updated_at'])
        except Exception as e:
            logger.exception(f'Erro ao gerar prévia para {photo.pk}')
            photo.processing_status = Photo.ProcessingStatus.FAILED
            photo.processing_error = f'Erro na prévia: {str(e)}'
            photo.save(update_fields=['processing_status', 'processing_error', 'updated_at'])
            # Tentar deletar original
            delete_photo_files(original_key)
            return None
        
        return photo
    
    def _update_event_status(self):
        """Atualiza status do evento baseado nas fotos."""
        total = self.event.photos.count()
        completed = self.event.photos.filter(processing_status=Photo.ProcessingStatus.COMPLETED).count()
        failed = self.event.photos.filter(processing_status=Photo.ProcessingStatus.FAILED).count()
        processing = self.event.photos.exclude(
            processing_status__in=[Photo.ProcessingStatus.COMPLETED, Photo.ProcessingStatus.FAILED]
        ).count()
        
        if processing > 0:
            self.event.processing_status = Event.ProcessingStatus.PROCESSING
        elif failed == 0 and completed == total and total > 0:
            self.event.complete_processing(success=True)
        elif completed > 0:
            self.event.mark_partial()
        else:
            self.event.complete_processing(success=False, error='Todas as fotos falharam no processamento')
        
        self.event.save(update_fields=['processing_status', 'processing_completed_at', 'processing_error', 'updated_at'])


class PhotoProcessingService:
    """Serviço para disparar processamento facial (chamado via Celery)."""
    
    @staticmethod
    def queue_facial_processing(event_id: int):
        """Enfileira processamento facial para todas as fotos do evento."""
        from apps.recognition.tasks import process_event_faces
        process_event_faces.delay(event_id)
    
    @staticmethod
    def queue_single_photo(photo_id: int):
        """Enfileira processamento facial para uma foto."""
        from apps.recognition.tasks import process_photo_faces
        process_photo_faces.delay(photo_id)


class PhotoDeletionService:
    """Serviço para exclusão segura de fotos."""
    
    @staticmethod
    @transaction.atomic
    def delete_photo(photo: Photo) -> bool:
        """Deleta foto e seus arquivos."""
        try:
            # Deletar do storage
            delete_photo_files(photo.original_storage_key, photo.preview_storage_key)
            
            # Deletar referências faciais (CASCADE via FK)
            # FaceReference será deletado automaticamente
            
            # Deletar registro
            photo.delete()
            return True
        except Exception as e:
            logger.exception(f'Erro ao deletar foto {photo.pk}')
            return False
    
    @staticmethod
    @transaction.atomic
    def delete_event_photos(event: Event) -> int:
        """Deleta todas as fotos de um evento."""
        count = 0
        for photo in event.photos.all():
            if PhotoDeletionService.delete_photo(photo):
                count += 1
        return count
