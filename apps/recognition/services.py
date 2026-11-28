"""
GhostWire Photo - Recognition Services
======================================
Regras de negócio para reconhecimento facial.
"""
import hashlib
import logging
from typing import List, Optional, Tuple

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.events.models import Event
from apps.photos.models import Photo
from apps.recognition.models import FaceReference, BiometricConsent, FaceSearch, FaceMatch
from apps.recognition.providers import get_face_provider, FaceProviderError

logger = logging.getLogger(__name__)


class FaceIndexingService:
    """Serviço para indexação de faces nas fotos do evento."""
    
    def __init__(self, event: Event):
        self.event = event
        self.provider = get_face_provider()
        self.collection_id = self.provider._get_collection_id(event.pk)
    
    def ensure_collection(self) -> bool:
        """Garante que a collection existe."""
        return self.provider.create_collection(self.collection_id)
    
    def index_photo_faces(self, photo: Photo) -> Tuple[int, List[str]]:
        """
        Indexa faces de uma foto.
        Returns: (count_indexed, face_ids)
        """
        if photo.processing_status != Photo.ProcessingStatus.QUEUED:
            logger.warning(f'Foto {photo.pk} não está na fila para indexação')
            return 0, []
        
        # Marcar como processando
        photo.mark_processing()
        
        try:
            # Ler bytes da imagem original
            original_file = photo.original_file.open('rb')
            image_bytes = original_file.read()
            original_file.close()
            
            # Indexar no provedor
            result = self.provider.index_faces(
                collection_id=self.collection_id,
                image_bytes=image_bytes,
                external_image_id=str(photo.pk),
            )
            
            if not result.success:
                error = result.error or 'Erro desconhecido no provedor'
                photo.mark_failed(error)
                return 0, []
            
            # Salvar referências
            face_ids = []
            for detection in result.face_detections:
                face_ref = FaceReference.objects.create(
                    photo=photo,
                    event=self.event,
                    provider_face_id=detection.face_id,
                    provider=self.provider.provider_name,
                    bounding_box=detection.bounding_box,
                    confidence=detection.confidence,
                    processing_status=FaceReference.ProcessingStatus.INDEXED,
                    indexed_at=timezone.now(),
                )
                face_ids.append(detection.face_id)
            
            # Atualizar foto
            if face_ids:
                photo.mark_completed()
            else:
                # Nenhuma face detectada - ainda é "completado" mas sem faces
                photo.processing_status = Photo.ProcessingStatus.COMPLETED
                photo.processing_completed_at = timezone.now()
                photo.save(update_fields=['processing_status', 'processing_completed_at', 'updated_at'])
            
            logger.info(f'Foto {photo.pk}: {len(face_ids)} faces indexadas')
            return len(face_ids), face_ids
            
        except FaceProviderError as e:
            logger.exception(f'Erro do provedor ao indexar foto {photo.pk}')
            photo.mark_failed(str(e))
            return 0, []
        except Exception as e:
            logger.exception(f'Erro inesperado ao indexar foto {photo.pk}')
            photo.mark_failed(f'Erro interno: {str(e)}')
            return 0, []
    
    def index_event_photos(self) -> Tuple[int, int]:
        """Indexa todas as fotos do evento que estão na fila."""
        photos = self.event.photos.filter(
            processing_status=Photo.ProcessingStatus.QUEUED
        )
        
        total_faces = 0
        processed = 0
        
        for photo in photos:
            count, _ = self.index_photo_faces(photo)
            total_faces += count
            processed += 1
        
        # Atualizar status do evento
        if processed > 0:
            self._update_event_status()
        
        return processed, total_faces
    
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
            self.event.complete_processing(success=False, error='Todas as fotos falharam')
        
        self.event.save(update_fields=['processing_status', 'processing_completed_at', 'processing_error', 'updated_at'])


class FaceSearchService:
    """Serviço para busca facial por selfie."""
    
    def __init__(self, event: Event):
        self.event = event
        self.provider = get_face_provider()
        self.collection_id = self.provider._get_collection_id(event.pk)
    
    def search(
        self,
        user,
        selfie_bytes: bytes,
        consent: BiometricConsent,
        similarity_threshold: int = None,
        max_faces: int = None,
    ) -> FaceSearch:
        """
        Realiza busca facial.
        Returns: FaceSearch object com resultados.
        """
        if similarity_threshold is None:
            similarity_threshold = getattr(settings, 'FACE_SIMILARITY_THRESHOLD', 90)
        if max_faces is None:
            max_faces = getattr(settings, 'FACE_MAX_FACES', 50)
        
        # Hash da selfie para auditoria
        selfie_hash = hashlib.sha256(selfie_bytes).hexdigest()
        
        # Criar registro de busca
        search = FaceSearch.objects.create(
            user=user,
            event=self.event,
            consent=consent,
            selfie_hash=selfie_hash,
            similarity_threshold=similarity_threshold,
            max_faces=max_faces,
            status=FaceSearch.Status.PENDING,
        )
        
        try:
            # Buscar no provedor
            result = self.provider.search_faces_by_image(
                collection_id=self.collection_id,
                image_bytes=selfie_bytes,
                max_faces=max_faces,
                face_match_threshold=similarity_threshold,
            )
            
            if not result.success:
                search.status = FaceSearch.Status.FAILED
                search.error_message = result.error or 'Erro no provedor facial'
                search.save(update_fields=['status', 'error_message'])
                return search
            
            # Salvar matches
            matches_created = 0
            max_similarity = 0
            
            for match in result.matches:
                try:
                    # Encontrar FaceReference correspondente
                    face_ref = FaceReference.objects.get(
                        event=self.event,
                        provider_face_id=match.face_id,
                    )
                    
                    FaceMatch.objects.create(
                        search=search,
                        face_reference=face_ref,
                        photo=face_ref.photo,
                        similarity=match.similarity,
                        confidence=match.confidence,
                    )
                    matches_created += 1
                    max_similarity = max(max_similarity, float(match.similarity))
                except FaceReference.DoesNotExist:
                    logger.warning(f'FaceReference não encontrada: {match.face_id}')
            
            # Atualizar busca
            search.matches_found = matches_created
            search.max_similarity = max_similarity if max_similarity > 0 else None
            search.status = (
                FaceSearch.Status.COMPLETED if matches_created > 0 
                else FaceSearch.Status.NO_MATCHES
            )
            search.completed_at = timezone.now()
            search.save(update_fields=['matches_found', 'max_similarity', 'status', 'completed_at'])
            
            # Agendar exclusão da selfie (via task)
            from apps.recognition.tasks import schedule_selfie_deletion
            schedule_selfie_deletion.delay(search.pk)
            
            logger.info(f'Busca {search.pk}: {matches_created} matches encontrados')
            return search
            
        except FaceProviderError as e:
            logger.exception(f'Erro do provedor na busca {search.pk}')
            search.status = FaceSearch.Status.FAILED
            search.error_message = str(e)
            search.save(update_fields=['status', 'error_message'])
            return search
        except Exception as e:
            logger.exception(f'Erro inesperado na busca {search.pk}')
            search.status = FaceSearch.Status.FAILED
            search.error_message = f'Erro interno: {str(e)}'
            search.save(update_fields=['status', 'error_message'])
            return search


class ConsentService:
    """Serviço para gestão de consentimentos biométricos."""
    
    @staticmethod
    def get_or_create_consent(user, event, notice_version=None) -> BiometricConsent:
        """Obtém ou cria consentimento para usuário/evento."""
        if notice_version is None:
            notice_version = getattr(settings, 'PRIVACY_NOTICE_VERSION', '1.0')
        
        consent, created = BiometricConsent.objects.get_or_create(
            user=user,
            event=event,
            defaults={
                'notice_version': notice_version,
                'consent_status': BiometricConsent.ConsentStatus.PENDING,
            }
        )
        
        # Atualizar versão se mudou
        if not created and consent.notice_version != notice_version:
            consent.notice_version = notice_version
            consent.consent_status = BiometricConsent.ConsentStatus.PENDING
            consent.save(update_fields=['notice_version', 'consent_status', 'updated_at'])
        
        return consent
    
    @staticmethod
    def give_consent(user, event, ip=None, ua=None, notice_version=None) -> BiometricConsent:
        """Registra consentimento do usuário."""
        consent = ConsentService.get_or_create_consent(user, event, notice_version)
        consent.give_consent(notice_version or consent.notice_version, ip, ua)
        return consent
    
    @staticmethod
    def withdraw_consent(user, event) -> bool:
        """Retira consentimento e agenda limpeza de dados."""
        try:
            consent = BiometricConsent.objects.get(user=user, event=event)
            consent.withdraw_consent()
            
            # Agendar exclusão de dados biométricos
            from apps.recognition.tasks import delete_user_biometric_data
            delete_user_biometric_data.delay(user.pk, event.pk)
            
            return True
        except BiometricConsent.DoesNotExist:
            return False
    
    @staticmethod
    def user_has_valid_consent(user, event) -> bool:
        """Verifica se usuário tem consentimento válido para o evento."""
        try:
            consent = BiometricConsent.objects.get(user=user, event=event)
            return consent.is_valid()
        except BiometricConsent.DoesNotExist:
            return False
