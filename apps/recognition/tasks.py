"""
GhostWire Photo - Recognition Celery Tasks
==========================================
Tarefas assíncronas para reconhecimento facial (AWS Rekognition + Rilios Local).
"""
import logging
from celery import shared_task
from django.utils import timezone
from django.conf import settings

logger = logging.getLogger(__name__)


# ==============================================================================
# AWS Rekognition Tasks (Existing)
# ==============================================================================

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def process_photo_faces(self, photo_id: int):
    """Processa faces de uma foto (indexação no Rekognition)."""
    from apps.photos.models import Photo
    from apps.recognition.services import FaceIndexingService

    try:
        photo = Photo.objects.select_related('event').get(pk=photo_id)
    except Photo.DoesNotExist:
        logger.warning(f'Photo {photo_id} não encontrada para processamento facial')
        return

    if photo.face_references.exists():
        logger.info(f'Photo {photo_id} já tem faces indexadas')
        return

    service = FaceIndexingService(photo.event)

    if not service.ensure_collection():
        logger.error(f'Falha ao criar/verificar collection para evento {photo.event_id}')
        photo.mark_failed('Falha ao acessar serviço de reconhecimento facial')
        return

    count, face_ids = service.index_photo_faces(photo)

    if count == 0 and photo.processing_status == Photo.ProcessingStatus.FAILED:
        try:
            raise self.retry(exc=Exception(photo.processing_error))
        except self.MaxRetriesExceededError:
            logger.error(f'Max retries exceeded para indexação facial da foto {photo_id}')


@shared_task
def process_event_faces(event_id: int):
    """Processa faces de todas as fotos de um evento (AWS)."""
    from apps.events.models import Event
    from apps.recognition.services import FaceIndexingService

    try:
        event = Event.objects.get(pk=event_id)
    except Event.DoesNotExist:
        logger.warning(f'Event {event_id} não encontrado para processamento facial')
        return

    service = FaceIndexingService(event)

    if not service.ensure_collection():
        logger.error(f'Falha ao criar collection para evento {event_id}')
        event.complete_processing(success=False, error='Falha ao acessar serviço facial')
        return

    processed, total_faces = service.index_event_photos()
    logger.info(f'Evento {event_id}: {processed} fotos processadas, {total_faces} faces indexadas')


# ==============================================================================
# Rilios Local Engine Tasks (New)
# ==============================================================================

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def process_photo_faces_local(self, photo_id: int):
    """Processa faces de uma foto usando engine local Rilios."""
    from apps.photos.models import Photo
    from apps.recognition.core.services import LocalFaceIndexingService

    try:
        photo = Photo.objects.select_related('event').get(pk=photo_id)
    except Photo.DoesNotExist:
        logger.warning(f'Photo {photo_id} não encontrada para processamento facial local')
        return

    if photo.face_references.exists():
        logger.info(f'Photo {photo_id} já tem faces indexadas localmente')
        return

    service = LocalFaceIndexingService(photo.event)

    # Check engine readiness
    if not service.ensure_engine_ready():
        logger.error(f'Engine local não pronto para evento {photo.event_id}')
        photo.mark_failed('Engine de reconhecimento local não disponível')
        return

    result = service.index_photo_faces(photo)

    if not result.success and photo.processing_status == Photo.ProcessingStatus.FAILED:
        try:
            raise self.retry(exc=Exception(result.error or 'Erro desconhecido'))
        except self.MaxRetriesExceededError:
            logger.error(f'Max retries exceeded para indexação local da foto {photo_id}')


@shared_task
def process_event_faces_local(event_id: int):
    """Processa faces de todas as fotos de um evento usando engine local."""
    from apps.events.models import Event
    from apps.recognition.core.services import LocalFaceIndexingService

    try:
        event = Event.objects.get(pk=event_id)
    except Event.DoesNotExist:
        logger.warning(f'Event {event_id} não encontrado para processamento facial local')
        return

    service = LocalFaceIndexingService(event)

    if not service.ensure_engine_ready():
        logger.error(f'Engine local não pronto para evento {event_id}')
        event.complete_processing(success=False, error='Engine de reconhecimento local não disponível')
        return

    processed, total_faces = service.index_event_photos()
    logger.info(f'Evento {event_id} (local): {processed} fotos processadas, {total_faces} faces indexadas')


@shared_task
def warmup_local_engine():
    """Warm up the local face engine models."""
    from apps.recognition.core import create_engine

    try:
        engine = create_engine(
            detector_path=getattr(settings, 'RILIOS_DETECTOR_PATH', ''),
            embedder_path=getattr(settings, 'RILIOS_EMBEDDER_PATH', ''),
            db_url=getattr(settings, 'RILIOS_DB_URL', ''),
            providers=getattr(settings, 'RILIOS_PROVIDERS', None),
        )

        times = engine.warmup()
        engine.release()

        logger.info(f'Engine local warmup: detector={times["detector_ms"]:.1f}ms, embedder={times["embedder_ms"]:.1f}ms')
        return times

    except Exception as e:
        logger.exception('Erro no warmup do engine local')
        raise


# ==============================================================================
# Shared Tasks (Consent, Cleanup, etc.)
# ==============================================================================

@shared_task
def schedule_selfie_deletion(search_id: int):
    """Agenda exclusão da selfie após retenção configurada."""
    from apps.recognition.models import FaceSearch
    from datetime import timedelta

    try:
        search = FaceSearch.objects.get(pk=search_id)
    except FaceSearch.DoesNotExist:
        return

    retention_days = getattr(settings, 'SELFIE_RETENTION_DAYS', 7)
    delete_at = timezone.now() + timedelta(days=retention_days)

    delete_selfie_task.apply_async(args=[search_id], eta=delete_at)


@shared_task
def delete_selfie_task(search_id: int):
    """Deleta selfie (marca como deletada no registro)."""
    from apps.recognition.models import FaceSearch

    try:
        search = FaceSearch.objects.get(pk=search_id)
        search.selfie_deleted = True
        search.save(update_fields=['selfie_deleted'])
        logger.info(f'Selfie da busca {search_id} marcada como deletada')
    except FaceSearch.DoesNotExist:
        pass


@shared_task
def delete_user_biometric_data(user_id: int, event_id: int):
    """Deleta dados biométricos do participante para um evento (LGPD).

    Participant's biometric data = FaceSearch, FaceMatch, BiometricConsent, selfie hash.
    LocalFaceEmbedding/pgvector embeddings belong to the EVENT PHOTOGRAPHER, not the participant.
    This task does NOT delete embeddings from pgvector.
    """
    from apps.recognition.models import FaceSearch, FaceMatch, BiometricConsent
    from apps.events.models import Event
    from django.contrib.auth import get_user_model

    User = get_user_model()

    try:
        user = User.objects.get(pk=user_id)
        event = Event.objects.get(pk=event_id)
    except (User.DoesNotExist, Event.DoesNotExist):
        return

    # Delete participant's FaceSearch and FaceMatch records
    # (their selfie hash, search history, and match results)
    deleted_searches = FaceSearch.objects.filter(user=user, event=event).delete()
    logger.info(f'Deleted {deleted_searches[0]} FaceSearch records for user {user_id} in event {event_id}')

    # Update consent status to WITHDRAWN (LGPD compliance)
    BiometricConsent.objects.filter(user=user, event=event).update(
        consent_status=BiometricConsent.ConsentStatus.WITHDRAWN,
        withdrawn_at=timezone.now(),
    )

    logger.info(f'Dados biométricos do participante {user_id} no evento {event_id} processados para exclusão (LGPD)')


@shared_task
def cleanup_expired_biometric_data():
    """Limpeza periódica de dados biométricos expirados (LGPD compliance)."""
    from apps.recognition.models import BiometricConsent, FaceSearch
    from datetime import timedelta
    from apps.recognition.core.stores.pgvector import PgVectorStore

    retention_days = getattr(settings, 'BIOMETRIC_RETENTION_DAYS', 365)
    cutoff = timezone.now() - timedelta(days=retention_days)

    # Consentimentos expirados (retirados há muito tempo)
    expired_consents = BiometricConsent.objects.filter(
        consent_status=BiometricConsent.ConsentStatus.WITHDRAWN,
        withdrawn_at__lt=cutoff,
    )

    for consent in expired_consents:
        # Delete associated searches
        FaceSearch.objects.filter(consent=consent).delete()
        # Delete consent
        consent.delete()

    logger.info(f'Limpeza biométrica: {expired_consents.count()} consentimentos expirados removidos')


@shared_task
def delete_event_collection(event_id: int):
    """Deleta collection do Rekognition e embeddings locais quando evento é excluído (administrativo).

    WARNING: This deletes ALL embeddings for the event.
    Use delete_photographer_embeddings for photographer-scoped deletion.
    """
    from apps.recognition.providers import get_face_provider
    from apps.recognition.core.stores.pgvector import PgVectorStore
    from django.conf import settings

    # Delete AWS collection
    provider = get_face_provider()
    collection_id = provider._get_collection_id(event_id)

    try:
        provider.delete_collection(collection_id)
        logger.info(f'Collection AWS {collection_id} deletada para evento {event_id}')
    except Exception as e:
        logger.exception(f'Erro ao deletar collection AWS {collection_id}')

    # Delete local embeddings (administrative - all embeddings for event)
    try:
        store = PgVectorStore()
        store.initialize(getattr(settings, 'RILIOS_DB_URL', ''))
        deleted = store.delete_by_event(event_id)
        store.close()
        logger.info(f'Deleted {deleted} local embeddings for event {event_id} (administrative)')
    except Exception as e:
        logger.warning(f'Could not delete local embeddings for event {event_id}: {e}')


@shared_task
def delete_photographer_embeddings(user_id: int, event_id: int):
    """Deleta embeddings do fotógrafo para um evento (escopo do proprietário).

    Only the event photographer can delete their event's embeddings.
    This is for photographer-initiated deletion, not LGPD participant deletion.
    """
    from apps.events.models import Event
    from django.contrib.auth import get_user_model
    from apps.recognition.core.stores.pgvector import PgVectorStore
    from django.conf import settings

    User = get_user_model()

    try:
        user = User.objects.get(pk=user_id)
        event = Event.objects.get(pk=event_id)
    except (User.DoesNotExist, Event.DoesNotExist):
        logger.warning(f'User {user_id} or Event {event_id} not found for photographer deletion')
        return

    # Verify ownership
    if event.photographer_id != user_id:
        logger.error(f'User {user_id} is not photographer of event {event_id} - deletion denied')
        raise PermissionError('Only the event photographer can delete event embeddings')

    try:
        store = PgVectorStore()
        store.initialize(getattr(settings, 'RILIOS_DB_URL', ''))
        deleted = store.delete_by_user_event(user_id, event_id)
        store.close()
        logger.info(f'Photographer {user_id} deleted {deleted} embeddings for event {event_id}')
    except Exception as e:
        logger.exception(f'Error deleting photographer embeddings: {e}')
        raise


@shared_task
def reindex_event_faces(event_id: int, use_local: bool = True):
    """Reindexa todas as faces de um evento (útil após mudança de modelo/threshold)."""
    from apps.events.models import Event
    from apps.photos.models import Photo

    try:
        event = Event.objects.get(pk=event_id)
    except Event.DoesNotExist:
        logger.warning(f'Event {event_id} não encontrado para reindexação')
        return

    # Reset photo processing status
    Photo.objects.filter(event=event).update(
        processing_status=Photo.ProcessingStatus.QUEUED,
        processing_error='',
        processing_completed_at=None,
    )

    # Delete existing face references
    from apps.recognition.models import FaceReference
    FaceReference.objects.filter(event=event).delete()

    # Delete local embeddings (administrative - full event reindex)
    from apps.recognition.core.stores.pgvector import PgVectorStore
    try:
        store = PgVectorStore()
        store.initialize(getattr(settings, 'RILIOS_DB_URL', ''))
        store.delete_by_event(event_id)
        store.close()
    except Exception as e:
        logger.warning(f'Could not clear local embeddings: {e}')

    # Trigger reindexing
    if use_local:
        process_event_faces_local.delay(event_id)
    else:
        process_event_faces.delay(event_id)

    logger.info(f'Reindexação iniciada para evento {event_id} (local={use_local})')


@shared_task
def benchmark_local_vs_aws(event_id: int, sample_size: int = 10):
    """Benchmark comparativo entre engine local e AWS Rekognition."""
    from apps.events.models import Event
    from apps.photos.models import Photo
    from apps.recognition.core.services import HybridFaceSearchService
    from apps.recognition.models import BiometricConsent
    from django.contrib.auth import get_user_model
    import random

    User = get_user_model()

    try:
        event = Event.objects.get(pk=event_id)
    except Event.DoesNotExist:
        return {'error': 'Event not found'}

    # Get sample photos with faces
    photos = list(event.photos.filter(
        processing_status=Photo.ProcessingStatus.COMPLETED,
        face_references__isnull=False
    ).distinct()[:sample_size])

    if not photos:
        return {'error': 'No photos with faces found'}

    # Get a test user with consent
    try:
        user = User.objects.filter(
            biometric_consents__event=event,
            biometric_consents__consent_status=BiometricConsent.ConsentStatus.GIVEN
        ).first()

        if not user:
            return {'error': 'No user with valid consent'}

        consent = BiometricConsent.objects.get(user=user, event=event)
    except BiometricConsent.DoesNotExist:
        return {'error': 'No valid consent'}

    hybrid = HybridFaceSearchService(event)
    results = []

    for photo in photos:
        # Use first face reference as "selfie" for testing
        face_ref = photo.face_references.first()
        if not face_ref:
            continue

        # Create synthetic selfie from face crop (in practice, use real selfie)
        # For benchmark, we'll use the photo itself
        try:
            original_file = photo.original_file.open('rb')
            selfie_bytes = original_file.read()
            original_file.close()

            # Run both backends
            comparison = hybrid.compare_backends(user, selfie_bytes, consent)
            comparison['photo_id'] = photo.pk
            results.append(comparison)

        except Exception as e:
            logger.warning(f'Benchmark failed for photo {photo.pk}: {e}')

    # Aggregate results
    if results:
        local_matches = sum(r['local']['matches'] for r in results)
        aws_matches = sum(r['aws']['matches'] for r in results)
        local_time = sum(r['local']['time_ms'] for r in results if r['local']['time_ms']) / len(results)

        summary = {
            'total_photos_tested': len(results),
            'local_total_matches': local_matches,
            'aws_total_matches': aws_matches,
            'local_avg_time_ms': local_time,
            'match_agreement_rate': 0,  # Would need detailed comparison
            'details': results,
        }
    else:
        summary = {'error': 'No successful comparisons'}

    logger.info(f'Benchmark event {event_id}: {summary}')
    return summary