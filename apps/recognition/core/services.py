"""
Rilios Face Engine - Django Integration Services
=================================================
Services that bridge the core FaceEngine with Django models,
Celery tasks, and the existing provider abstraction.
"""
from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass
from typing import Optional, List, Tuple

import numpy as np
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.events.models import Event
from apps.photos.models import Photo
from apps.recognition.models import (
    FaceReference, BiometricConsent, FaceSearch, FaceMatch
)
from apps.recognition.providers import get_face_provider, FaceProviderError

from . import FaceEngine, FaceEmbedding, SearchResult
from .types import QualityMetrics
from .models import LocalFaceEmbedding, FaceSearchQuery, FaceMatchLocal

logger = logging.getLogger(__name__)


@dataclass
class IndexingResult:
    """Result of photo face indexing."""
    success: bool
    faces_indexed: int
    face_references: List[FaceReference]
    error: Optional[str] = None
    processing_time_ms: float = 0.0


@dataclass
class SearchResultWrapper:
    """Wrapper for search results with Django objects."""
    face_search: FaceSearch
    matches: List[FaceMatch]
    local_matches: List[FaceMatchLocal]
    processing_time_ms: float = 0.0


class LocalFaceIndexingService:
    """Service for indexing faces using the local Rilios Face Engine.

    Replaces FaceIndexingService for local processing.
    Integrates with existing FaceReference, Photo, and Event models.
    """

    def __init__(self, event: Event, engine: FaceEngine = None):
        self.event = event
        self.engine = engine or self._create_engine()
        self.provider = get_face_provider()  # Keep for fallback/comparison

    def _create_engine(self) -> FaceEngine:
        """Create engine from settings."""
        from . import create_engine
        return create_engine(
            detector_path=getattr(settings, 'RILIOS_DETECTOR_PATH', ''),
            embedder_path=getattr(settings, 'RILIOS_EMBEDDER_PATH', ''),
            db_url=getattr(settings, 'RILIOS_DB_URL', ''),
            providers=getattr(settings, 'RILIOS_PROVIDERS', None),
        )

    def ensure_engine_ready(self) -> bool:
        """Check if engine is initialized and models exist."""
        try:
            # Check model files exist
            detector_path = getattr(settings, 'RILIOS_DETECTOR_PATH', '')
            embedder_path = getattr(settings, 'RILIOS_EMBEDDER_PATH', '')

            import os
            if not os.path.exists(detector_path):
                logger.error(f'Detector model not found: {detector_path}')
                return False
            if not os.path.exists(embedder_path):
                logger.error(f'Embedder model not found: {embedder_path}')
                return False

            return True
        except Exception as e:
            logger.exception('Engine readiness check failed')
            return False

    def index_photo_faces(self, photo: Photo) -> IndexingResult:
        """
        Index faces from a photo using local engine.

        Process:
        1. Load image from storage
        2. Detect faces (RetinaFace)
        3. Align faces (ArcFace)
        4. Extract embeddings (EdgeFace)
        5. Store in pgvector + create FaceReference records
        6. Update Photo processing status

        Returns:
            IndexingResult with created FaceReferences
        """
        start_time = time.perf_counter()

        if photo.processing_status != Photo.ProcessingStatus.QUEUED:
            logger.warning(f'Photo {photo.pk} not queued for indexing')
            return IndexingResult(
                success=False,
                faces_indexed=0,
                face_references=[],
                error='Photo not in QUEUED status',
            )

        # Mark as processing
        photo.mark_processing()

        try:
            # Load image
            original_file = photo.original_file.open('rb')
            image_bytes = original_file.read()
            original_file.close()

            # Decode image
            import cv2
            nparr = np.frombuffer(image_bytes, np.uint8)
            image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

            if image is None:
                raise ValueError('Failed to decode image')

            # Run face engine pipeline
            engine_results = self.engine.index_photo(
                image=image,
                event_id=self.event.pk,
                photo_id=photo.pk,
                min_face_size=getattr(settings, 'RILIOS_MIN_FACE_SIZE', 64),
                quality_threshold=getattr(settings, 'RILIOS_QUALITY_THRESHOLD', 0.5),
            )

            # Create FaceReference records and update embeddings with real IDs
            face_refs = []
            with transaction.atomic():
                for i, result in enumerate(engine_results):
                    # Create FaceReference
                    face_ref = FaceReference.objects.create(
                        photo=photo,
                        event=self.event,
                        provider_face_id=f'local_{photo.pk}_{i}',  # Local ID format
                        provider='rilios_local',
                        bounding_box={
                            'x1': float(result['bbox'][0]),
                            'y1': float(result['bbox'][1]),
                            'x2': float(result['bbox'][2]),
                            'y2': float(result['bbox'][3]),
                        },
                        confidence=result['confidence'],
                        processing_status=FaceReference.ProcessingStatus.INDEXED,
                        indexed_at=timezone.now(),
                    )
                    face_refs.append(face_ref)

                    # Update vector store with real face_reference_id
                    # Delete placeholder and re-insert
                    self.engine.store.delete_by_face_reference(0)  # Remove placeholder
                    self.engine.store.add_embedding(
                        event_id=self.event.pk,
                        photo_id=photo.pk,
                        face_reference_id=face_ref.pk,
                        embedding=result['embedding'],
                        metadata=result.get('metadata', {}),
                    )

                    # Create LocalFaceEmbedding Django record
                    LocalFaceEmbedding.objects.create(
                        event=self.event,
                        photo=photo,
                        face_reference=face_ref,
                        model_name=result['embedding'].model_name,
                        embedding_dim=result['embedding'].vector.shape[0],
                        detection_confidence=result['confidence'],
                        face_area_px=int(result['bbox'][2] - result['bbox'][0]) * int(result['bbox'][3] - result['bbox'][1]),
                        detector_name=self.engine.detector.model_name,
                        aligner_name=self.engine.aligner.method_name,
                        processing_time_ms=result.get('processing_time_ms'),
                    )

            # Update photo status
            if face_refs:
                photo.mark_completed()
            else:
                photo.processing_status = Photo.ProcessingStatus.COMPLETED
                photo.processing_completed_at = timezone.now()
                photo.save(update_fields=['processing_status', 'processing_completed_at', 'updated_at'])

            processing_time = (time.perf_counter() - start_time) * 1000

            logger.info(
                f'Photo {photo.pk}: {len(face_refs)} faces indexed locally in {processing_time:.1f}ms'
            )

            return IndexingResult(
                success=True,
                faces_indexed=len(face_refs),
                face_references=face_refs,
                processing_time_ms=processing_time,
            )

        except Exception as e:
            logger.exception(f'Error indexing photo {photo.pk} locally')
            photo.mark_failed(str(e))
            return IndexingResult(
                success=False,
                faces_indexed=0,
                face_references=[],
                error=str(e),
                processing_time_ms=(time.perf_counter() - start_time) * 1000,
            )

    def index_event_photos(self) -> Tuple[int, int]:
        """Index all queued photos for the event."""
        photos = self.event.photos.filter(
            processing_status=Photo.ProcessingStatus.QUEUED
        )

        total_faces = 0
        processed = 0

        for photo in photos:
            result = self.index_photo_faces(photo)
            total_faces += result.faces_indexed
            processed += 1

        if processed > 0:
            self._update_event_status()

        return processed, total_faces

    def _update_event_status(self):
        """Update event processing status."""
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


class LocalFaceSearchService:
    """Service for face search using local Rilios Face Engine."""

    def __init__(self, event: Event, engine: FaceEngine = None):
        self.event = event
        self.engine = engine or self._create_engine()

    def _create_engine(self) -> FaceEngine:
        from . import create_engine
        return create_engine(
            detector_path=getattr(settings, 'RILIOS_DETECTOR_PATH', ''),
            embedder_path=getattr(settings, 'RILIOS_EMBEDDER_PATH', ''),
            db_url=getattr(settings, 'RILIOS_DB_URL', ''),
            providers=getattr(settings, 'RILIOS_PROVIDERS', None),
        )

    def search(
        self,
        user,
        selfie_bytes: bytes,
        consent: BiometricConsent,
        similarity_threshold: float = None,
        max_faces: int = None,
    ) -> SearchResultWrapper:
        """
        Search for matching faces using local engine.

        Process:
        1. Validate consent
        2. Decode selfie image
        3. Detect, align, embed selfie
        4. Search pgvector within event
        5. Create FaceSearch and FaceMatch records
        6. Schedule selfie deletion

        Returns:
            SearchResultWrapper with FaceSearch and matches
        """
        start_time = time.perf_counter()

        if similarity_threshold is None:
            similarity_threshold = getattr(settings, 'RILIOS_SIMILARITY_THRESHOLD', 0.4)
        if max_faces is None:
            max_faces = getattr(settings, 'FACE_MAX_FACES', 50)

        # Hash selfie for audit
        selfie_hash = hashlib.sha256(selfie_bytes).hexdigest()

        # Create FaceSearch record
        search = FaceSearch.objects.create(
            user=user,
            event=self.event,
            consent=consent,
            selfie_hash=selfie_hash,
            similarity_threshold=int(similarity_threshold * 100),  # Store as 0-100 for compat
            max_faces=max_faces,
            status=FaceSearch.Status.PENDING,
        )

        # Create local query extension
        local_query = FaceSearchQuery.objects.create(
            face_search=search,
            detector_name=self.engine.detector.model_name,
            embedder_name=self.engine.embedder.model_name,
            aligner_name=self.engine.aligner.method_name,
        )

        try:
            # Decode selfie
            import cv2
            nparr = np.frombuffer(selfie_bytes, np.uint8)
            selfie_image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

            if selfie_image is None:
                raise ValueError('Failed to decode selfie image')

            # Run search
            search_start = time.perf_counter()
            results = self.engine.search(
                selfie_image=selfie_image,
                event_id=self.event.pk,
                threshold=similarity_threshold,
                limit=max_faces,
            )
            search_time_ms = (time.perf_counter() - search_start) * 1000

            # Create matches
            matches_created = 0
            max_similarity = 0.0
            local_matches = []

            for result in results:
                try:
                    face_ref = FaceReference.objects.get(
                        event=self.event,
                        pk=result.face_reference_id,
                    )

                    # Create FaceMatch (compatibility with existing model)
                    # Convert 0-1 similarity to 0-100 for Rekognition compatibility
                    similarity_100 = result.similarity * 100

                    match = FaceMatch.objects.create(
                        search=search,
                        face_reference=face_ref,
                        photo=face_ref.photo,
                        similarity=similarity_100,
                        confidence=face_ref.confidence * 100,  # Store as 0-100
                    )

                    # Create local match extension
                    local_match = FaceMatchLocal.objects.create(
                        face_match=match,
                        cosine_similarity=result.similarity,
                        embedding_model=result.embedding.model_name,
                    )
                    local_matches.append(local_match)

                    matches_created += 1
                    max_similarity = max(max_similarity, similarity_100)

                except FaceReference.DoesNotExist:
                    logger.warning(f'FaceReference {result.face_reference_id} not found')

            # Update search record
            total_time_ms = (time.perf_counter() - start_time) * 1000

            search.matches_found = matches_created
            search.max_similarity = max_similarity if max_similarity > 0 else None
            search.status = (
                FaceSearch.Status.COMPLETED if matches_created > 0
                else FaceSearch.Status.NO_MATCHES
            )
            search.completed_at = timezone.now()
            search.save(update_fields=['matches_found', 'max_similarity', 'status', 'completed_at'])

            # Update local query
            local_query.search_time_ms = search_time_ms
            local_query.total_time_ms = total_time_ms
            local_query.save(update_fields=['search_time_ms', 'total_time_ms'])

            # Schedule selfie deletion
            from apps.recognition.tasks import schedule_selfie_deletion
            schedule_selfie_deletion.delay(search.pk)

            logger.info(f'Local search {search.pk}: {matches_created} matches in {total_time_ms:.1f}ms')

            return SearchResultWrapper(
                face_search=search,
                matches=list(search.matches.all()),
                local_matches=local_matches,
                processing_time_ms=total_time_ms,
            )

        except Exception as e:
            logger.exception(f'Error in local search {search.pk}')
            search.status = FaceSearch.Status.FAILED
            search.error_message = str(e)
            search.save(update_fields=['status', 'error_message'])

            local_query.total_time_ms = (time.perf_counter() - start_time) * 1000
            local_query.save(update_fields=['total_time_ms'])

            return SearchResultWrapper(
                face_search=search,
                matches=[],
                local_matches=[],
                processing_time_ms=(time.perf_counter() - start_time) * 1000,
            )


class HybridFaceSearchService:
    """Hybrid service that can use either local engine or AWS Rekognition.

    Allows gradual migration and fallback.
    """

    def __init__(self, event: Event):
        self.event = event
        self.local_service = LocalFaceSearchService(event)
        self.aws_service = None  # Lazy init

    def _get_aws_service(self):
        if self.aws_service is None:
            from apps.recognition.services import FaceSearchService
            self.aws_service = FaceSearchService(self.event)
        return self.aws_service

    def search(
        self,
        user,
        selfie_bytes: bytes,
        consent: BiometricConsent,
        use_local: bool = True,
        **kwargs
    ) -> SearchResultWrapper:
        """Search using local or AWS backend."""
        if use_local:
            return self.local_service.search(user, selfie_bytes, consent, **kwargs)
        else:
            # Use AWS service (returns FaceSearch, need to wrap)
            aws_result = self._get_aws_service().search(user, selfie_bytes, consent, **kwargs)
            return SearchResultWrapper(
                face_search=aws_result,
                matches=list(aws_result.matches.all()),
                local_matches=[],
            )

    def compare_backends(
        self,
        user,
        selfie_bytes: bytes,
        consent: BiometricConsent,
        **kwargs
    ) -> dict:
        """Run search on both backends and compare results."""
        local_result = self.local_service.search(user, selfie_bytes, consent, **kwargs)
        aws_result = self._get_aws_service().search(user, selfie_bytes, consent, **kwargs)

        return {
            'local': {
                'matches': local_result.matches_created,
                'max_similarity': local_result.face_search.max_similarity,
                'time_ms': local_result.processing_time_ms,
            },
            'aws': {
                'matches': aws_result.matches_found,
                'max_similarity': aws_result.max_similarity,
                'time_ms': None,  # Not tracked in AWS service
            },
        }