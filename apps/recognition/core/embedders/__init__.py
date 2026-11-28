"""
Rilios Face Engine - Face Embedding Protocol
=============================================
Abstract base classes for face embedding/recognition backends.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional
import numpy as np

from ..types import AlignedFace, FaceEmbedding

__all__ = ['BaseEmbedder', 'EmbedderConfig', 'EmbedderResult']


@dataclass(frozen=True)
class EmbedderConfig:
    """Configuration for face embedder.

    Attributes:
        input_size: Model input size as (width, height). Standard is (112, 112).
        normalize: Whether to L2-normalize output embeddings.
        batch_size: Batch size for inference.
    """
    input_size: tuple[int, int] = (112, 112)
    normalize: bool = True
    batch_size: int = 1


@dataclass(frozen=True)
class EmbedderResult:
    """Result of embedding extraction.

    Attributes:
        embedding: The extracted face embedding.
        inference_time_ms: Model inference time in milliseconds.
        preprocess_time_ms: Preprocessing time in milliseconds.
    """
    embedding: FaceEmbedding
    inference_time_ms: float
    preprocess_time_ms: float


class BaseEmbedder(ABC):
    """Abstract base class for face embedding models.

    All embedder implementations must inherit from this class. The interface
    expects aligned face crops (112x112) as input and produces 512-D
    L2-normalized embeddings.
    """

    def __init__(self, config: Optional[EmbedderConfig] = None):
        self.config = config or EmbedderConfig()
        self._initialized = False

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Human-readable model name (e.g., 'EdgeFace-XXS')."""
        pass

    @property
    @abstractmethod
    def embedding_dim(self) -> int:
        """Output embedding dimension (typically 512)."""
        pass

    @property
    @abstractmethod
    def input_shape(self) -> tuple[int, int, int]:
        """Expected input shape as (channels, height, width)."""
        pass

    @abstractmethod
    def initialize(self, model_path: str, providers: Optional[list[str]] = None) -> None:
        """Initialize the embedder with model weights.

        Args:
            model_path: Path to the model file (ONNX, TensorRT engine, etc.).
            providers: Execution providers (e.g., ['CPUExecutionProvider']).

        Raises:
            RuntimeError: If model fails to load.
            FileNotFoundError: If model file doesn't exist.
        """
        pass

    @abstractmethod
    def extract(self, aligned_face: AlignedFace) -> EmbedderResult:
        """Extract embedding from an aligned face.

        Args:
            aligned_face: Aligned face crop from BaseAligner.

        Returns:
            EmbedderResult with embedding and timing info.

        Raises:
            RuntimeError: If inference fails.
            ValueError: If input is invalid.
        """
        pass

    @abstractmethod
    def extract_batch(self, aligned_faces: list[AlignedFace]) -> list[EmbedderResult]:
        """Extract embeddings from multiple aligned faces.

        Args:
            aligned_faces: List of aligned face crops.

        Returns:
            List of EmbedderResult, one per face.
        """
        pass

    @abstractmethod
    def warmup(self, num_runs: int = 3) -> float:
        """Warm up the model with dummy inputs.

        Args:
            num_runs: Number of warmup iterations.

        Returns:
            Average inference time in milliseconds after warmup.
        """
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()

    @abstractmethod
    def release(self) -> None:
        """Release resources (model sessions, memory, etc.)."""
        pass

    def is_initialized(self) -> bool:
        """Check if embedder is initialized and ready."""
        return self._initialized