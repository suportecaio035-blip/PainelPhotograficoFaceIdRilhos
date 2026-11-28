"""
Rilios Face Engine - ArcFace Aligner
=====================================
Face alignment using 5-point landmarks and ArcFace reference template.
Warps detected faces to canonical 112x112 pose for consistent embeddings.
"""
from __future__ import annotations

import cv2
import numpy as np

from . import BaseAligner, AlignerConfig, ArcFaceTemplate
from ..types import DetectedFace, AlignedFace

__all__ = ['ArcFaceAligner']


class ArcFaceAligner(BaseAligner):
    """ArcFace standard face alignment using affine/similarity transform.

    Aligns detected faces to the canonical ArcFace 5-point template.
    This normalization is critical for consistent embedding extraction
    across different poses, expressions, and camera angles.

    Reference: ArcFace paper (Deng et al., CVPR 2019)
    Template: 5-point landmarks normalized to 112x112
    """

    method_name = 'arcface_affine'

    def __init__(self, config: Optional[AlignerConfig] = None):
        super().__init__(config)
        # Ensure template matches output size
        if self.config.output_size != (112, 112):
            self.config = AlignerConfig(
                output_size=self.config.output_size,
                template=ArcFaceTemplate.get_template(self.config.output_size),
                use_affine=self.config.use_affine,
            )

    def align(self, image: np.ndarray, detected_face: DetectedFace) -> AlignedFace:
        """Align a single detected face.

        Args:
            image: Original BGR image, shape (H, W, 3).
            detected_face: DetectedFace with 5-point landmarks.

        Returns:
            AlignedFace with warped 112x112 crop and transform matrix.
        """
        # Validate landmarks
        if detected_face.landmarks.shape != (5, 2):
            raise ValueError(f'Expected 5 landmarks, got {detected_face.landmarks.shape}')

        # Estimate transform from detected landmarks to template
        transform = self.estimate_transform(detected_face.landmarks)

        # Warp face
        aligned_img = self.warp_face(image, transform, self.config.output_size)

        return AlignedFace(
            image=aligned_img,
            transform_matrix=transform,
            source_face=detected_face,
        )

    def align_batch(self, image: np.ndarray, detected_faces: list[DetectedFace]) -> list[AlignedFace]:
        """Align multiple faces from the same image."""
        return [self.align(image, face) for face in detected_faces]

    def estimate_transform(self, landmarks: np.ndarray) -> np.ndarray:
        """Estimate affine transform from landmarks to ArcFace template.

        Uses OpenCV's estimateAffinePartial2D (similarity transform)
        or estimateAffine2D (full affine) based on config.

        Args:
            landmarks: Source 5-point landmarks, shape (5, 2).

        Returns:
            2x3 transformation matrix.
        """
        src = landmarks.astype(np.float32)
        dst = self.config.template.astype(np.float32)

        if self.config.use_affine:
            # Full affine (6 DOF) - scale, rotation, translation, shear
            M, inliers = cv2.estimateAffine2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=3.0)
        else:
            # Similarity transform (4 DOF) - scale, rotation, translation only
            M, inliers = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=3.0)

        if M is None:
            # Fallback: compute using least squares (no RANSAC)
            if self.config.use_affine:
                M = self._estimate_affine_lstsq(src, dst)
            else:
                M = self._estimate_similarity_lstsq(src, dst)

        return M.astype(np.float32)

    def _estimate_affine_lstsq(self, src: np.ndarray, dst: np.ndarray) -> np.ndarray:
        """Estimate affine transform using least squares."""
        # Solve for 6 DOF affine: [a b c; d e f]
        # [x']   [a b c] [x]
        # [y'] = [d e f] [y]
        # [1 ]   [0 0 1] [1]

        n = src.shape[0]
        A = np.zeros((2 * n, 6), dtype=np.float32)
        b = np.zeros((2 * n,), dtype=np.float32)

        for i in range(n):
            x, y = src[i]
            x_, y_ = dst[i]

            A[2*i] = [x, y, 1, 0, 0, 0]
            A[2*i + 1] = [0, 0, 0, x, y, 1]
            b[2*i] = x_
            b[2*i + 1] = y_

        params, *_ = np.linalg.lstsq(A, b, rcond=None)
        M = np.array([
            [params[0], params[1], params[2]],
            [params[3], params[4], params[5]],
        ], dtype=np.float32)

        return M

    def _estimate_similarity_lstsq(self, src: np.ndarray, dst: np.ndarray) -> np.ndarray:
        """Estimate similarity transform using least squares (Umeyama)."""
        # Similarity: s * R * x + t
        # R = [[cos, -sin], [sin, cos]]

        src_mean = src.mean(axis=0)
        dst_mean = dst.mean(axis=0)

        src_centered = src - src_mean
        dst_centered = dst - dst_mean

        # Scale
        src_var = np.sum(src_centered ** 2)
        dst_var = np.sum(dst_centered ** 2)
        scale = np.sqrt(dst_var / src_var) if src_var > 0 else 1.0

        # Rotation using SVD
        H = src_centered.T @ dst_centered
        U, _, Vt = np.linalg.svd(H)
        R = Vt.T @ U.T

        # Ensure proper rotation (det = 1)
        if np.linalg.det(R) < 0:
            Vt[-1, :] *= -1
            R = Vt.T @ U.T

        # Translation
        t = dst_mean - scale * R @ src_mean

        # Build 2x3 matrix
        M = np.zeros((2, 3), dtype=np.float32)
        M[:2, :2] = scale * R
        M[:2, 2] = t

        return M

    def warp_face(self, image: np.ndarray, transform: np.ndarray, output_size: tuple[int, int]) -> np.ndarray:
        """Apply affine warp to extract aligned face crop.

        Args:
            image: Source BGR image.
            transform: 2x3 affine transformation matrix.
            output_size: Output size as (width, height).

        Returns:
            Warped face crop as BGR uint8 array.
        """
        return cv2.warpAffine(
            image,
            transform,
            output_size,
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0),
        )

    def visualize_alignment(
        self,
        image: np.ndarray,
        detected_face: DetectedFace,
        aligned_face: AlignedFace,
    ) -> np.ndarray:
        """Create visualization of alignment for debugging.

        Returns:
            Side-by-side comparison image.
        """
        vis = image.copy()

        # Draw bbox
        x1, y1, x2, y2 = detected_face.bbox.astype(int)
        cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 255, 0), 2)

        # Draw landmarks
        for i, (x, y) in enumerate(detected_face.landmarks.astype(int)):
            cv2.circle(vis, (x, y), 3, (0, 0, 255), -1)
            cv2.putText(vis, str(i), (x + 5, y - 5),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        # Combine with aligned face
        h, w = vis.shape[:2]
        ah, aw = aligned_face.image.shape[:2]

        canvas = np.zeros((max(h, ah), w + aw + 10, 3), dtype=np.uint8)
        canvas[:h, :w] = vis
        canvas[:ah, w + 10:w + 10 + aw] = aligned_face.image

        return canvas