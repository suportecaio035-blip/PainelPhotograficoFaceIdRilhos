"""
Rilios Face Engine - Local Provider Implementation
===================================================
Implements BaseFaceProvider interface using the local Rilios Face Engine.
Allows seamless switching between AWS Rekognition and local processing.
"""
from __future__ import annotations

import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

from django.conf import settings

from .base import (
    BaseFaceProvider,
    FaceDetection,
    FaceMatch,
    IndexFacesResult,
    SearchFacesResult,
    FaceProviderError,
    FaceProviderNotFoundError,
)

logger = logging.getLogger(__name__)


@dataclass
class LocalEngineConfig:
    """Configuration for local engine provider."""
    detector_path: str = ''
    embedder_path: str = ''
    db_url: str = ''
    providers: List[str] = None  # Defaults to ['CPUExecutionProvider'] in create_engine
    similarity_threshold: float = 0.4
    max_faces: int = 50
    min_face_size: int = 64
    quality_threshold: float = 0.5
    collection_prefix: str = 'ghostwire-event-'  # Same as AWS for compatibility

    def __post_init__(self):
        if self.providers is None:
            self.providers = ['CPUExecutionProvider']


class LocalEngineProvider(BaseFaceProvider):
    """Local face recognition provider using Rilios Face Engine.

    Implements the same interface as AWSRekognitionProvider but uses
    on-device inference with RetinaFace + EdgeFace + pgvector.
    """

    def __init__(self, config: LocalEngineConfig = None):
        self.config = config or LocalEngineConfig(
            detector_path=getattr(settings, 'RILIOS_DETECTOR_PATH', ''),
            embedder_path=getattr(settings, 'RILIOS_EMBEDDER_PATH', ''),
            db_url=getattr(settings, 'RILIOS_DB_URL', ''),
            providers=getattr(settings, 'RILIOS_PROVIDERS', None),
            similarity_threshold=getattr(settings, 'RILIOS_SIMILARITY_THRESHOLD', 0.4),
            max_faces=getattr(settings, 'FACE_MAX_FACES', 50),
            min_face_size=getattr(settings, 'RILIOS_MIN_FACE_SIZE', 64),
            quality_threshold=getattr(settings, 'RILIOS_QUALITY_THRESHOLD', 0.5),
            collection_prefix=getattr(settings, 'FACE_COLLECTION_PREFIX', 'ghostwire-event-'),
        )

        self._engine = None
        self._initialized = False
        self.collection_prefix = self.config.collection_prefix

    @property
    def provider_name(self) -> str:
        return 'rilios_local'

    def _get_collection_id(self, event_id: int) -> str:
        return f'{self.collection_prefix}{event_id}'

    def _ensure_engine(self):
        """Lazy initialize the face engine."""
        if self._initialized:
            return

        if not self.config.detector_path or not self.config.embedder_path or not self.config.db_url:
            raise FaceProviderError(
                'Local engine not configured. Set RILIOS_DETECTOR_PATH, '
                'RILIOS_EMBEDDER_PATH, and RILIOS_DB_URL in settings.'
            )

        from apps.recognition.core import create_engine

        self._engine = create_engine(
            detector_path=self.config.detector_path,
            embedder_path=self.config.embedder_path,
            db_url=self.config.db_url,
            providers=self.config.providers,
        )

        self._initialized = True
        logger.info('LocalEngineProvider initialized')

    def create_collection(self, collection_id: str) -> bool:
        """Create collection (no-op for local - handled by pgvector schema)."""
        # Schema is created via PgVectorStore.create_schema()
        # This is a no-op but kept for interface compatibility
        logger.info(f'Local collection ensured: {collection_id}')
        return True

    def delete_collection(self, collection_id: str) -> bool:
        """Delete collection (deletes all embeddings for event)."""
        try:
            # Extract event_id from collection_id
            if collection_id.startswith(self.collection_prefix):
                event_id = int(collection_id[len(self.collection_prefix):])
            else:
                event_id = int(collection_id)

            self._ensure_engine()
            deleted = self._engine.store.delete_by_event(event_id)
            logger.info(f'Deleted {deleted} embeddings for collection {collection_id}')
            return True
        except Exception as e:
            logger.exception(f'Error deleting local collection {collection_id}')
            return False

    def index_faces(
        self,
        collection_id: str,
        image_bytes: bytes,
        external_image_id: str,
        detection_attributes: List[str] = None
    ) -> IndexFacesResult:
        """Index faces from image bytes."""
        try:
            self._ensure_engine()

            # Extract event_id
            event_id = int(collection_id.replace(self.collection_prefix, ''))
            photo_id = int(external_image_id)

            # Decode image
            import cv2
            import numpy as np
            nparr = np.frombuffer(image_bytes, np.uint8)
            image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

            if image is None:
                raise ValueError('Failed to decode image')

            # Run pipeline
            results = self._engine.index_photo(
                image=image,
                event_id=event_id,
                photo_id=photo_id,
                min_face_size=self.config.min_face_size,
                quality_threshold=self.config.quality_threshold,
            )

            # Convert to FaceDetection objects
            detections = []
            for i, result in enumerate(results):
                detections.append(FaceDetection(
                    face_id=f'{external_image_id}_{i}',
                    bounding_box={
                        'Left': result['bbox'][0] / image.shape[1],
                        'Top': result['bbox'][1] / image.shape[0],
                        'Width': (result['bbox'][2] - result['bbox'][0]) / image.shape[1],
                        'Height': (result['bbox'][3] - result['bbox'][1]) / image.shape[0],
                    },
                    confidence=result['confidence'],
                    image_id=external_image_id,
                ))

            return IndexFacesResult(
                success=True,
                face_detections=detections,
            )

        except Exception as e:
            logger.exception(f'Error indexing faces locally')
            return IndexFacesResult(
                success=False,
                face_detections=[],
                error=str(e),
            )

    def search_faces_by_image(
        self,
        collection_id: str,
        image_bytes: bytes,
        max_faces: int = 50,
        face_match_threshold: float = 90.0
    ) -> SearchFacesResult:
        """Search for similar faces using local engine."""
        try:
            self._ensure_engine()

            # Convert threshold from 0-100 to 0-1
            threshold = face_match_threshold / 100.0 if face_match_threshold > 1 else face_match_threshold

            # Extract event_id
            event_id = int(collection_id.replace(self.collection_prefix, ''))

            # Decode image
            import cv2
            import numpy as np
            nparr = np.frombuffer(image_bytes, np.uint8)
            image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

            if image is None:
                raise ValueError('Failed to decode image')

            # Search
            results = self._engine.search(
                selfie_image=image,
                event_id=event_id,
                threshold=threshold,
                limit=max_faces,
            )

            # Convert to FaceMatch objects
            matches = []
            for result in results:
                matches.append(FaceMatch(
                    face_id=str(result.face_reference_id),
                    similarity=result.similarity * 100,  # Convert to 0-100
                    confidence=result.metadata.get('confidence', 0) * 100,
                    external_image_id=str(result.photo_id),
                ))

            return SearchFacesResult(
                success=True,
                matches=matches,
            )

        except Exception as e:
            logger.exception(f'Error searching faces locally')
            return SearchFacesResult(
                success=False,
                matches=[],
                error=str(e),
            )

    def delete_faces(self, collection_id: str, face_ids: List[str]) -> bool:
        """Delete specific faces from collection.

        face_ids are expected in format: "photo_id_index" (e.g., "123_0", "123_1")
        which maps to id via the FaceReference model.
        """
        if not face_ids:
            return True

        try:
            self._ensure_engine()

            # Extract event_id from collection_id
            if collection_id.startswith(self.collection_prefix):
                event_id = int(collection_id[len(self.collection_prefix):])
            else:
                event_id = int(collection_id)

            # Map face_ids to ids
            # face_id format: "photo_id_index" -> we need to find the FaceReference
            from apps.recognition.models import FaceReference
            face_refs = FaceReference.objects.filter(
                event_id=event_id,
                photo_id__in=[int(fid.split('_')[0]) for fid in face_ids if '_' in fid]
            )

            # Build a map of (photo_id, index) -> id
            face_ref_map = {}
            for ref in face_refs:
                # Find which index this face_reference corresponds to in the photo
                # We need to match by order - this is a limitation of the face_id format
                # For now, delete all face_references for the photos in face_ids
                face_ref_map.setdefault(ref.photo_id, []).append(ref.id)

            # Delete embeddings for each id
            deleted_count = 0
            for photo_id, ref_ids in face_ref_map.items():
                for ref_id in ref_ids:
                    deleted = self._engine.store.delete_by_face_reference(ref_id)
                    if deleted > 0:
                        deleted_count += 1

            # Also delete the FaceReference records
            if face_ref_map:
                all_ref_ids = [rid for refs in face_ref_map.values() for rid in refs]
                FaceReference.objects.filter(id__in=all_ref_ids).delete()

            logger.info(f'Deleted {deleted_count} faces from collection {collection_id}')
            return deleted_count > 0

        except Exception as e:
            logger.exception(f'Error deleting faces from collection {collection_id}: {e}')
            raise FaceProviderError(f'Failed to delete faces: {e}')

    def list_faces(self, collection_id: str, max_results: int = 100) -> List[FaceDetection]:
        """List faces in collection (event)."""
        try:
            self._ensure_engine()

            # Extract event_id
            if collection_id.startswith(self.collection_prefix):
                event_id = int(collection_id[len(self.collection_prefix):])
            else:
                event_id = int(collection_id)

            # Get all embeddings for this event
            embeddings = self._engine.store.get_embeddings_by_event(event_id)

            detections = []
            for face_ref_id, embedding in embeddings[:max_results]:
                # Get FaceReference for bounding box info
                from apps.recognition.models import FaceReference
                try:
                    face_ref = FaceReference.objects.select_related('photo').get(
                        id=face_ref_id
                    )
                    bbox = face_ref.bounding_box
                    detections.append(FaceDetection(
                        face_id=str(face_ref_id),
                        bounding_box={
                            'Left': bbox.get('left', 0),
                            'Top': bbox.get('top', 0),
                            'Width': bbox.get('width', 0),
                            'Height': bbox.get('height', 0),
                        },
                        confidence=float(face_ref.confidence or 0),
                        image_id=str(face_ref.photo_id),
                    ))
                except FaceReference.DoesNotExist:
                    # Embedding exists but FaceReference was deleted (orphan)
                    logger.warning(f'Orphan embedding for id={face_ref_id}')
                    continue

            return detections

        except Exception as e:
            logger.exception(f'Error listing faces in collection {collection_id}')
            raise FaceProviderError(f'Failed to list faces: {e}')

    def close(self):
        """Release engine resources."""
        if self._engine:
            self._engine.release()
            self._engine = None
            self._initialized = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()