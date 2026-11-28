"""
Rilios Face Engine - Core Types
================================
Immutable dataclasses for face detection, alignment, and embedding results.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
import numpy as np

__all__ = [
    'DetectedFace',
    'AlignedFace',
    'FaceEmbedding',
    'SearchResult',
    'QualityMetrics',
]


@dataclass(slots=True, frozen=True)
class DetectedFace:
    """Result of face detection.

    Attributes:
        bbox: Bounding box [x1, y1, x2, y2] in image coordinates.
        confidence: Detection confidence score [0, 1].
        landmarks: 5-point facial landmarks (left_eye, right_eye, nose, left_mouth, right_mouth)
                   in image coordinates, shape (5, 2).
        image_size: Original image size as (width, height).
    """
    bbox: np.ndarray
    confidence: float
    landmarks: np.ndarray
    image_size: tuple[int, int]

    def __post_init__(self):
        # Validate shapes
        if self.bbox.shape != (4,):
            raise ValueError(f'bbox must have shape (4,), got {self.bbox.shape}')
        if self.landmarks.shape != (5, 2):
            raise ValueError(f'landmarks must have shape (5, 2), got {self.landmarks.shape}')
        if not 0 <= self.confidence <= 1:
            raise ValueError(f'confidence must be in [0, 1], got {self.confidence}')

    @property
    def bbox_xyxy(self) -> np.ndarray:
        """Bounding box in (x1, y1, x2, y2) format."""
        return self.bbox.copy()

    @property
    def bbox_xywh(self) -> np.ndarray:
        """Bounding box in (x, y, w, h) format."""
        x1, y1, x2, y2 = self.bbox
        return np.array([x1, y1, x2 - x1, y2 - y1], dtype=np.float32)

    @property
    def area(self) -> float:
        """Face bounding box area in pixels."""
        x1, y1, x2, y2 = self.bbox
        return float((x2 - x1) * (y2 - y1))

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            'bbox': self.bbox.tolist(),
            'confidence': float(self.confidence),
            'landmarks': self.landmarks.tolist(),
            'image_size': self.image_size,
        }


@dataclass(slots=True, frozen=True)
class AlignedFace:
    """Result of face alignment (warped to 112x112).

    Attributes:
        image: Aligned face crop as BGR uint8 array, shape (112, 112, 3).
        transform_matrix: 2x3 affine transform matrix used for alignment.
        source_face: The original DetectedFace this was aligned from.
    """
    image: np.ndarray
    transform_matrix: np.ndarray
    source_face: DetectedFace

    def __post_init__(self):
        if self.image.shape != (112, 112, 3):
            raise ValueError(f'Aligned face must be 112x112x3, got {self.image.shape}')
        if self.transform_matrix.shape != (2, 3):
            raise ValueError(f'Transform matrix must be (2, 3), got {self.transform_matrix.shape}')
        if self.image.dtype != np.uint8:
            raise ValueError(f'Aligned face must be uint8, got {self.image.dtype}')

    def to_dict(self) -> dict:
        """Convert to dictionary (excludes image data)."""
        return {
            'transform_matrix': self.transform_matrix.tolist(),
            'source_face': self.source_face.to_dict(),
        }


@dataclass(slots=True, frozen=True)
class FaceEmbedding:
    """L2-normalized face embedding vector.

    Attributes:
        vector: 512-D L2-normalized embedding, shape (512,).
        model_name: Name of the embedding model used.
    """
    vector: np.ndarray
    model_name: str

    def __post_init__(self):
        if self.vector.ndim != 1:
            raise ValueError(f'Embedding vector must be 1D, got {self.vector.ndim}D')
        if self.vector.shape[0] != 512:
            raise ValueError(f'Embedding must be 512-D, got {self.vector.shape[0]}')
        if self.vector.dtype not in (np.float32, np.float64):
            raise ValueError(f'Embedding must be float32/float64, got {self.vector.dtype}')

        # Verify L2 normalization (allow small numerical error)
        norm = np.linalg.norm(self.vector)
        if not 0.99 <= norm <= 1.01:
            raise ValueError(f'Embedding must be L2-normalized (norm={norm:.4f})')

    def similarity(self, other: FaceEmbedding) -> float:
        """Compute cosine similarity with another embedding."""
        return float(np.dot(self.vector, other.vector))

    def to_bytes(self) -> bytes:
        """Serialize to bytes for database storage."""
        return self.vector.astype(np.float32).tobytes()

    @classmethod
    def from_bytes(cls, data: bytes, model_name: str) -> FaceEmbedding:
        """Deserialize from bytes."""
        vector = np.frombuffer(data, dtype=np.float32)
        return cls(vector=vector, model_name=model_name)

    def to_list(self) -> list[float]:
        """Convert to list for JSON serialization."""
        return self.vector.tolist()


@dataclass(slots=True, frozen=True)
class SearchResult:
    """Result of a face similarity search.

    Attributes:
        face_reference_id: Database ID of the matched FaceReference.
        photo_id: Database ID of the matched Photo.
        event_id: Database ID of the Event.
        similarity: Cosine similarity score [0, 1].
        embedding: The stored embedding that matched.
        metadata: Additional metadata (bbox, confidence, etc.).
    """
    face_reference_id: int
    photo_id: int
    event_id: int
    similarity: float
    embedding: FaceEmbedding
    metadata: dict

    def __post_init__(self):
        if not 0 <= self.similarity <= 1:
            raise ValueError(f'similarity must be in [0, 1], got {self.similarity}')


@dataclass(slots=True, frozen=True)
class QualityMetrics:
    """Face image quality assessment metrics.

    Attributes:
        score: Overall quality score [0, 1]. Higher = better.
        brightness: Mean pixel brightness [0, 255].
        sharpness: Laplacian variance (higher = sharper).
        pose_yaw: Estimated yaw angle in degrees.
        pose_pitch: Estimated pitch angle in degrees.
        pose_roll: Estimated roll angle in degrees.
        occlusion_score: Occlusion probability [0, 1].
    """
    score: float
    brightness: float
    sharpness: float
    pose_yaw: float
    pose_pitch: float
    pose_roll: float
    occlusion_score: float

    def __post_init__(self):
        if not 0 <= self.score <= 1:
            raise ValueError(f'score must be in [0, 1], got {self.score}')
        if not 0 <= self.occlusion_score <= 1:
            raise ValueError(f'occlusion_score must be in [0, 1], got {self.occlusion_score}')

    def is_suitable(self, min_score: float = 0.5, max_pose: float = 30.0) -> bool:
        """Check if face quality is suitable for recognition."""
        if self.score < min_score:
            return False
        if abs(self.pose_yaw) > max_pose or abs(self.pose_pitch) > max_pose:
            return False
        if self.occlusion_score > 0.5:
            return False
        return True