"""
Rilios Face Engine - EdgeFace Embedder (ONNX Runtime)
======================================================
ONNX Runtime implementation of EdgeFace face recognition model.
EdgeFace XXS: 1.24M params, ~5 MB, 512-D embeddings, MIT licensed.

Reference: "EdgeFace: Efficient Face Recognition Model for Edge Devices"
https://arxiv.org/abs/2307.01838
ONNX: https://github.com/yakhyo/edgeface-onnx (MIT)
"""
from __future__ import annotations

import time
from typing import Optional
import numpy as np
import cv2

try:
    import onnxruntime as ort
except ImportError:
    ort = None

from . import BaseEmbedder, EmbedderConfig, EmbedderResult
from ..types import AlignedFace, FaceEmbedding

__all__ = ['EdgeFaceEmbedder']


class EdgeFaceEmbedder(BaseEmbedder):
    """EdgeFace face embedding extractor (XXS variant by default).

    Produces 512-D L2-normalized embeddings from 112x112 aligned faces.
    Optimized for CPU inference with ONNX Runtime.

    Model variants:
    - XXS: 1.24M params, ~5 MB (default, fastest)
    - XS_GAMMA_06: 1.77M params, ~7 MB
    - S_GAMMA_05: 3.65M params, ~14 MB
    - BASE: 18.2M params, ~70 MB (most accurate)

    All variants output 512-D embeddings.
    """

    model_name = 'EdgeFace-XXS'
    embedding_dim = 512
    input_shape = (3, 112, 112)  # CHW

    def __init__(self, config: Optional[EmbedderConfig] = None, model_variant: str = 'XXS'):
        super().__init__(config)
        self.model_variant = model_variant
        self.session: Optional[ort.InferenceSession] = None
        self.input_name: Optional[str] = None
        self.output_name: Optional[str] = None

    @property
    def model_name(self) -> str:
        return f'EdgeFace-{self.model_variant}'

    def initialize(self, model_path: str, providers: Optional[list[str]] = None) -> None:
        """Initialize EdgeFace ONNX model.

        Args:
            model_path: Path to EdgeFace ONNX model file.
            providers: ONNX Runtime providers. Default: CPUExecutionProvider.
        """
        if ort is None:
            raise RuntimeError('onnxruntime not installed. Run: pip install onnxruntime')

        if providers is None:
            providers = ['CPUExecutionProvider']

        # Create session
        self.session = ort.InferenceSession(model_path, providers=providers)

        # Get input/output names
        inputs = self.session.get_inputs()
        outputs = self.session.get_outputs()

        if len(inputs) != 1:
            raise ValueError(f'Expected 1 input, got {len(inputs)}')
        if len(outputs) != 1:
            raise ValueError(f'Expected 1 output, got {len(outputs)}')

        self.input_name = inputs[0].name
        self.output_name = outputs[0].name

        # Verify input shape
        input_shape = inputs[0].shape
        # ONNX shape: [batch, channels, height, width] or [batch, height, width, channels]
        if len(input_shape) == 4:
            # Check if NCHW or NHWC
            if input_shape[1] == 3:
                # NCHW
                model_h, model_w = input_shape[2], input_shape[3]
            else:
                # NHWC
                model_h, model_w = input_shape[1], input_shape[2]
        else:
            raise ValueError(f'Unexpected input shape: {input_shape}')

        config_w, config_h = self.config.input_size
        if (model_w, model_h) != (config_w, config_h):
            raise ValueError(
                f'Model input size ({model_w}x{model_h}) '
                f'does not match config ({config_w}x{config_h})'
            )

        # Verify output dimension
        output_shape = outputs[0].shape
        if len(output_shape) >= 2 and output_shape[-1] != self.embedding_dim:
            raise ValueError(
                f'Model output dim ({output_shape[-1]}) '
                f'does not match expected ({self.embedding_dim})'
            )

        self._initialized = True

    def extract(self, aligned_face: AlignedFace) -> EmbedderResult:
        """Extract embedding from a single aligned face."""
        if not self._initialized:
            raise RuntimeError('Embedder not initialized. Call initialize() first.')

        # Preprocess
        preprocess_start = time.perf_counter()
        input_tensor = self._preprocess(aligned_face.image)
        preprocess_time_ms = (time.perf_counter() - preprocess_start) * 1000

        # Inference
        inference_start = time.perf_counter()
        outputs = self.session.run([self.output_name], {self.input_name: input_tensor})
        inference_time_ms = (time.perf_counter() - inference_start) * 1000

        # Postprocess
        embedding_vec = outputs[0].ravel()  # Remove batch dim

        # L2 normalize
        norm = np.linalg.norm(embedding_vec)
        if norm > 0:
            embedding_vec = embedding_vec / norm

        embedding = FaceEmbedding(
            vector=embedding_vec.astype(np.float32),
            model_name=self.model_name,
        )

        return EmbedderResult(
            embedding=embedding,
            inference_time_ms=inference_time_ms,
            preprocess_time_ms=preprocess_time_ms,
        )

    def extract_batch(self, aligned_faces: list[AlignedFace]) -> list[EmbedderResult]:
        """Extract embeddings from multiple aligned faces (batched)."""
        if not aligned_faces:
            return []

        if not self._initialized:
            raise RuntimeError('Embedder not initialized')

        # Preprocess all
        preprocess_start = time.perf_counter()
        batch = np.stack([self._preprocess_single(f.image) for f in aligned_faces], axis=0)
        preprocess_time_ms = (time.perf_counter() - preprocess_start) * 1000

        # Inference
        inference_start = time.perf_counter()
        outputs = self.session.run([self.output_name], {self.input_name: batch})
        inference_time_ms = (time.perf_counter() - inference_start) * 1000

        # Postprocess
        embeddings = outputs[0]  # (batch, 512)
        results = []

        for i in range(len(aligned_faces)):
            vec = embeddings[i]
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec = vec / norm

            embedding = FaceEmbedding(
                vector=vec.astype(np.float32),
                model_name=self.model_name,
            )

            results.append(EmbedderResult(
                embedding=embedding,
                inference_time_ms=inference_time_ms / len(aligned_faces),  # Per-face average
                preprocess_time_ms=preprocess_time_ms / len(aligned_faces),
            ))

        return results

    def _preprocess(self, image: np.ndarray) -> np.ndarray:
        """Preprocess single aligned face to NCHW tensor."""
        return self._preprocess_single(image)[np.newaxis, ...]  # Add batch dim

    def _preprocess_single(self, image: np.ndarray) -> np.ndarray:
        """Preprocess single aligned face: BGR uint8 -> RGB float32 CHW normalized."""
        # EdgeFace expects RGB input normalized to [-1, 1] with mean=127.5, std=127.5
        # Input is already 112x112 BGR from aligner

        # BGR to RGB
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

        # Normalize to [-1, 1]
        normalized = (rgb.astype(np.float32) - 127.5) / 127.5

        # HWC -> CHW
        chw = np.transpose(normalized, (2, 0, 1))

        return chw

    def warmup(self, num_runs: int = 3) -> float:
        """Warm up the model."""
        if not self._initialized:
            raise RuntimeError('Embedder not initialized')

        dummy = np.zeros((112, 112, 3), dtype=np.uint8)
        times = []

        for _ in range(num_runs):
            start = time.perf_counter()
            _ = self.extract(dummy)
            times.append((time.perf_counter() - start) * 1000)

        return float(np.mean(times))

    def release(self) -> None:
        """Release ONNX Runtime session."""
        self.session = None
        self._initialized = False