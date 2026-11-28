"""
Rilios Face Engine - Face Alignment Protocol
=============================================
Abstract base classes for face alignment (warping to canonical pose).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional
import numpy as np

from ..types import DetectedFace, AlignedFace

__all__ = ['BaseAligner', 'AlignerConfig', 'ArcFaceTemplate']


# ArcFace 5-point reference landmarks (normalized to 112x112)
# Order: left_eye, right_eye, nose, left_mouth, right_mouth
ARC_FACE_TEMPLATE = np.array([
    [38.2946, 51.6963],   # left eye
    [73.5318, 51.5014],   # right eye
    [56.0252, 71.7366],   # nose
    [41.5493, 92.3655],   # left mouth
    [70.7299, 92.2041],   # right mouth
], dtype=np.float32)


def _default_template() -> np.ndarray:
    """Default factory for ArcFace template."""
    return ARC_FACE_TEMPLATE.copy()


@dataclass(frozen=True)
class AlignerConfig:
    """Configuration for face aligner.

    Attributes:
        output_size: Output image size as (width, height). Standard is (112, 112).
        template: Reference landmarks for alignment. Default is ArcFace template.
        use_affine: Whether to use affine (True) or similarity (False) transform.
    """
    output_size: tuple[int, int] = (112, 112)
    template: np.ndarray = field(default_factory=_default_template)
    use_affine: bool = True


class BaseAligner(ABC):
    """Abstract base class for face aligners.

    Face alignment warps detected faces to a canonical pose using 5-point
    landmarks and a reference template (ArcFace standard). This is essential
    for consistent embedding extraction across different poses.
    """

    def __init__(self, config: Optional[AlignerConfig] = None):
        self.config = config or AlignerConfig()
        self._validate_template()

    def _validate_template(self):
        """Validate the reference template."""
        if self.config.template.shape != (5, 2):
            raise ValueError(f'Template must be (5, 2), got {self.config.template.shape}')
        if self.config.template.dtype != np.float32:
            raise ValueError(f'Template must be float32, got {self.config.template.dtype}')

    @property
    @abstractmethod
    def method_name(self) -> str:
        """Alignment method name (e.g., 'arcface_affine')."""
        pass

    @abstractmethod
    def align(self, image: np.ndarray, detected_face: DetectedFace) -> AlignedFace:
        """Align a detected face to canonical pose.

        Args:
            image: Original BGR image, shape (H, W, 3).
            detected_face: DetectedFace with 5-point landmarks.

        Returns:
            AlignedFace with warped crop and transform matrix.

        Raises:
            ValueError: If landmarks are missing or invalid.
            RuntimeError: If warping fails.
        """
        pass

    @abstractmethod
    def align_batch(self, image: np.ndarray, detected_faces: list[DetectedFace]) -> list[AlignedFace]:
        """Align multiple faces from the same image.

        Args:
            image: Original BGR image.
            detected_faces: List of detected faces.

        Returns:
            List of AlignedFace objects.
        """
        pass

    def estimate_transform(self, landmarks: np.ndarray) -> np.ndarray:
        """Estimate affine/similarity transform from landmarks to template.

        Args:
            landmarks: Source landmarks, shape (5, 2).

        Returns:
            2x3 transformation matrix.
        """
        from cv2 import estimateAffinePartial2D, estimateAffine2D

        src = landmarks.astype(np.float32)
        dst = self.config.template.astype(np.float32)

        if self.config.use_affine:
            # Full affine (6 DOF) - allows scaling, rotation, translation, shear
            M, _ = estimateAffine2D(src, dst)
        else:
            # Similarity transform (4 DOF) - scale, rotation, translation only
            M, _ = estimateAffinePartial2D(src, dst)

        if M is None:
            raise RuntimeError('Failed to estimate alignment transform')

        return M.astype(np.float32)

    def warp_face(self, image: np.ndarray, transform: np.ndarray, output_size: tuple[int, int]) -> np.ndarray:
        """Apply warp transform to extract aligned face crop.

        Args:
            image: Source BGR image.
            transform: 2x3 transformation matrix.
            output_size: Output size as (width, height).

        Returns:
            Warped face crop as BGR uint8 array.
        """
        import cv2
        return cv2.warpAffine(
            image,
            transform,
            output_size,
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0),
        )


# Export the template constant
class ArcFaceTemplate:
    """ArcFace 5-point alignment template constants."""

    # Standard 112x112 template
    POINTS_112 = ARC_FACE_TEMPLATE.copy()

    # Scaled template for different output sizes
    @classmethod
    def get_template(cls, output_size: tuple[int, int]) -> np.ndarray:
        """Get template scaled to output size."""
        scale_x = output_size[0] / 112.0
        scale_y = output_size[1] / 112.0
        template = cls.POINTS_112.copy()
        template[:, 0] *= scale_x
        template[:, 1] *= scale_y
        return template.astype(np.float32)

    # Landmark indices for reference
    LEFT_EYE = 0
    RIGHT_EYE = 1
    NOSE = 2
    LEFT_MOUTH = 3
    RIGHT_MOUTH = 4

    # Eye center (for pose estimation)
    @classmethod
    def eye_center(cls, landmarks: np.ndarray) -> np.ndarray:
        """Compute eye center from 5-point landmarks."""
        return (landmarks[cls.LEFT_EYE] + landmarks[cls.RIGHT_EYE]) / 2.0