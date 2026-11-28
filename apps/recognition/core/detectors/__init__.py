"""
Rilios Face Engine - Face Detection Protocol
=============================================
Abstract base classes for face detection backends.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional
import numpy as np

from ..types import DetectedFace

__all__ = ['BaseDetector', 'DetectorConfig', 'DetectorResult']


@dataclass(frozen=True)
class DetectorConfig:
    """Configuration for face detector.

    Attributes:
        input_size: Model input size as (width, height).
        score_threshold: Minimum detection confidence [0, 1].
        nms_threshold: Non-maximum suppression IoU threshold [0, 1].
        max_faces: Maximum number of faces to detect per image.
        use_landmarks: Whether to predict 5-point landmarks.
    """
    input_size: tuple[int, int] = (640, 640)
    score_threshold: float = 0.5
    nms_threshold: float = 0.4
    max_faces: int = 50
    use_landmarks: bool = True


@dataclass(frozen=True)
class DetectorResult:
    """Result of face detection on a single image.

    Attributes:
        faces: List of detected faces.
        inference_time_ms: Model inference time in milliseconds.
        preprocess_time_ms: Preprocessing time in milliseconds.
    """
    faces: list[DetectedFace]
    inference_time_ms: float
    preprocess_time_ms: float


class BaseDetector(ABC):
    """Abstract base class for face detectors.

    All detector implementations must inherit from this class and implement
    the required methods. The interface is designed to be backend-agnostic
    (ONNX Runtime, TensorRT, OpenVINO, etc.).
    """

    def __init__(self, config: Optional[DetectorConfig] = None):
        self.config = config or DetectorConfig()
        self._initialized = False

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Human-readable model name (e.g., 'RetinaFace-MNetV2')."""
        pass

    @property
    @abstractmethod
    def input_shape(self) -> tuple[int, int, int]:
        """Expected input shape as (channels, height, width)."""
        pass

    @abstractmethod
    def initialize(self, model_path: str, providers: Optional[list[str]] = None) -> None:
        """Initialize the detector with model weights.

        Args:
            model_path: Path to the model file (ONNX, TensorRT engine, etc.).
            providers: Execution providers (e.g., ['CPUExecutionProvider']).

        Raises:
            RuntimeError: If model fails to load.
            FileNotFoundError: If model file doesn't exist.
        """
        pass

    @abstractmethod
    def detect(self, image: np.ndarray) -> DetectorResult:
        """Detect faces in an image.

        Args:
            image: Input image as BGR uint8 array, shape (H, W, 3).

        Returns:
            DetectorResult with detected faces and timing info.

        Raises:
            RuntimeError: If inference fails.
            ValueError: If input image is invalid.
        """
        pass

    @abstractmethod
    def detect_batch(self, images: list[np.ndarray]) -> list[DetectorResult]:
        """Detect faces in multiple images (batch processing).

        Args:
            images: List of BGR uint8 images.

        Returns:
            List of DetectorResult, one per image.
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
        """Check if detector is initialized and ready."""
        return self._initialized