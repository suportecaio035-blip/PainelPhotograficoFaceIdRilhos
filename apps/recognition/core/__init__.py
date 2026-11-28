"""
Rilios Face Engine - Core Package
==================================
Local face recognition engine for GhostWire Photo.
Replaces AWS Rekognition with on-device inference.

Architecture:
- Detectors: RetinaFace (ONNX) for face detection + 5-point landmarks
- Aligners: ArcFace alignment to canonical 112x112 pose
- Embedders: EdgeFace (ONNX) for 512-D face embeddings
- Stores: PostgreSQL + pgvector for embedding storage & similarity search
- Pipeline: Orchestrates the full detection -> alignment -> embedding flow

All components use ONNX Runtime CPU for portability and LGPD compliance.
No external API calls - all processing stays on-device.
"""
from __future__ import annotations

from .types import (
    DetectedFace,
    AlignedFace,
    FaceEmbedding,
    SearchResult,
    QualityMetrics,
)

from .detectors import BaseDetector, DetectorConfig, DetectorResult
from .detectors.retinaface import RetinaFaceDetector

from .aligners import BaseAligner, AlignerConfig, ArcFaceTemplate
from .aligners.arcface import ArcFaceAligner

from .embedders import BaseEmbedder, EmbedderConfig, EmbedderResult
from .embedders.edgeface import EdgeFaceEmbedder

from .stores import BaseVectorStore, VectorStoreConfig, VectorStoreStats
from .stores.pgvector import PgVectorStore

__version__ = '1.0.0'

__all__ = [
    # Types
    'DetectedFace',
    'AlignedFace',
    'FaceEmbedding',
    'SearchResult',
    'QualityMetrics',

    # Detectors
    'BaseDetector',
    'DetectorConfig',
    'DetectorResult',
    'RetinaFaceDetector',

    # Aligners
    'BaseAligner',
    'AlignerConfig',
    'ArcFaceTemplate',
    'ArcFaceAligner',

    # Embedders
    'BaseEmbedder',
    'EmbedderConfig',
    'EmbedderResult',
    'EdgeFaceEmbedder',

    # Stores
    'BaseVectorStore',
    'VectorStoreConfig',
    'VectorStoreStats',
    'PgVectorStore',
]


class FaceEngine:
    """High-level face recognition pipeline.

    Combines detector, aligner, embedder, and vector store
    into a simple interface for indexing and searching faces.

    Example:
        >>> engine = FaceEngine()
        >>> engine.initialize(
        ...     detector_path='models/retinaface.onnx',
        ...     embedder_path='models/edgeface_xxs.onnx',
        ...     db_url='postgresql://user:pass@localhost/db'
        ... )
        >>>
        >>> # Index faces from photo
        >>> face_refs = engine.index_photo(image_bytes, event_id=1, photo_id=1)
        >>>
        >>> # Search by selfie
        >>> results = engine.search(selfie_bytes, event_id=1, threshold=0.4)
    """

    def __init__(
        self,
        detector: BaseDetector = None,
        aligner: BaseAligner = None,
        embedder: BaseEmbedder = None,
        store: BaseVectorStore = None,
    ):
        self.detector = detector or RetinaFaceDetector()
        self.aligner = aligner or ArcFaceAligner()
        self.embedder = embedder or EdgeFaceEmbedder()
        self.store = store or PgVectorStore()

        self._initialized = False

    def initialize(
        self,
        detector_path: str,
        embedder_path: str,
        db_url: str,
        providers: list[str] = None,
        store_config: VectorStoreConfig = None,
    ) -> None:
        """Initialize all components.

        Args:
            detector_path: Path to RetinaFace ONNX model.
            embedder_path: Path to EdgeFace ONNX model.
            db_url: PostgreSQL connection string.
            providers: ONNX Runtime providers (default: CPU).
            store_config: Optional vector store configuration.
        """
        if providers is None:
            providers = ['CPUExecutionProvider']

        # Initialize detector
        self.detector.initialize(detector_path, providers)

        # Initialize aligner (no model needed)
        # Aligner is stateless, just uses the template

        # Initialize embedder
        self.embedder.initialize(embedder_path, providers)

        # Initialize store
        if store_config:
            self.store = PgVectorStore(store_config)
        self.store.initialize(db_url)
        self.store.create_schema()

        self._initialized = True

    def index_photo(
        self,
        image: np.ndarray,
        event_id: int,
        photo_id: int,
        min_face_size: int = 64,
        quality_threshold: float = 0.5,
    ) -> list[dict]:
        """Detect, align, embed, and store faces from a photo.

        Args:
            image: BGR image as numpy array.
            event_id: Event database ID (for isolation).
            photo_id: Photo database ID.
            min_face_size: Minimum face bbox size in pixels.
            quality_threshold: Minimum detection confidence.

        Returns:
            List of dicts with face_reference_id, embedding, bbox, confidence.
        """
        if not self._initialized:
            raise RuntimeError('Engine not initialized. Call initialize() first.')

        # Detect faces
        det_result = self.detector.detect(image)

        # Filter by size and confidence
        faces = [
            f for f in det_result.faces
            if f.confidence >= quality_threshold
            and max(f.bbox_xywh[2], f.bbox_xywh[3]) >= min_face_size
        ]

        if not faces:
            return []

        # Align faces
        aligned_faces = self.aligner.align_batch(image, faces)

        # Extract embeddings
        embed_results = self.embedder.extract_batch(aligned_faces)

        # Store embeddings
        results = []
        for i, (face, aligned, emb_result) in enumerate(zip(faces, aligned_faces, embed_results)):
            # Create face reference in DB (caller handles this)
            # For now, return data needed to create FaceReference
            face_ref_id = None  # Will be set by caller after DB insert

            metadata = {
                'bbox': face.bbox.tolist(),
                'confidence': face.confidence,
                'landmarks': face.landmarks.tolist(),
                'detector': self.detector.model_name,
                'embedder': self.embedder.model_name,
                'aligner': self.aligner.method_name,
            }

            # Store in vector DB
            # Note: face_reference_id should be the DB ID from FaceReference model
            # This is a design decision - store expects the FK to exist
            # For now, we use a placeholder that caller must replace
            store_id = self.store.add_embedding(
                event_id=event_id,
                photo_id=photo_id,
                face_reference_id=face_ref_id or 0,  # Placeholder
                embedding=emb_result.embedding,
                metadata=metadata,
            )

            results.append({
                'face_reference_id': face_ref_id,
                'store_id': store_id,
                'embedding': emb_result.embedding,
                'bbox': face.bbox,
                'confidence': face.confidence,
                'landmarks': face.landmarks,
                'aligned_face': aligned,
            })

        return results

    def search(
        self,
        selfie_image: np.ndarray,
        event_id: int,
        threshold: float = 0.4,
        limit: int = 50,
    ) -> list[SearchResult]:
        """Search for faces matching a selfie within an event.

        Args:
            selfie_image: BGR selfie image.
            event_id: Event ID to search within.
            threshold: Minimum cosine similarity [0, 1].
            limit: Maximum results.

        Returns:
            List of SearchResult sorted by similarity.
        """
        if not self._initialized:
            raise RuntimeError('Engine not initialized')

        # Detect face in selfie (should be single face)
        det_result = self.detector.detect(selfie_image)

        if not det_result.faces:
            raise ValueError('No face detected in selfie')

        # Use highest confidence face
        selfie_face = max(det_result.faces, key=lambda f: f.confidence)

        # Align and embed
        aligned = self.aligner.align(selfie_image, selfie_face)
        emb_result = self.embedder.extract(aligned)

        # Search
        return self.store.search(
            query_embedding=emb_result.embedding,
            event_id=event_id,
            threshold=threshold,
            limit=limit,
        )

    def warmup(self) -> dict[str, float]:
        """Warm up all models."""
        return {
            'detector_ms': self.detector.warmup(),
            'embedder_ms': self.embedder.warmup(),
        }

    def release(self) -> None:
        """Release all resources."""
        self.detector.release()
        self.embedder.release()
        self.store.close()
        self._initialized = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()


# Convenience function for quick setup
def create_engine(
    detector_path: str,
    embedder_path: str,
    db_url: str,
    providers: list[str] = None,
) -> FaceEngine:
    """Create and initialize a FaceEngine instance.

    Args:
        detector_path: Path to RetinaFace ONNX model.
        embedder_path: Path to EdgeFace ONNX model.
        db_url: PostgreSQL connection string.
        providers: ONNX Runtime providers.

    Returns:
        Initialized FaceEngine ready for use.
    """
    engine = FaceEngine()
    engine.initialize(detector_path, embedder_path, db_url, providers)
    return engine