"""
Rilios Face Engine - RetinaFace Detector (ONNX Runtime)
========================================================
ONNX Runtime implementation of RetinaFace with MobileNetV2 backbone.
Based on UniFace RetinaFace implementation (MIT licensed).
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

from . import BaseDetector, DetectorConfig, DetectorResult
from ..types import DetectedFace

__all__ = ['RetinaFaceDetector']


class RetinaFaceDetector(BaseDetector):
    """RetinaFace detector with MobileNetV2 backbone.

    Detects faces and 5-point landmarks in a single forward pass.
    Optimized for CPU inference with ONNX Runtime.

    Model: RetinaFace-MNetV2 (MobileNetV2 backbone)
    Input: 640x640 RGB
    Output: BBoxes, scores, landmarks

    Reference: https://github.com/biubug6/Pytorch_Retinaface
    ONNX export: https://github.com/yakhyo/retinaface-onnx
    """

    model_name = 'RetinaFace-MNetV2'
    input_shape = (3, 640, 640)  # CHW

    # Anchor configuration (matches RetinaFace default)
    _FEATURE_MAPS = [[160, 160], [80, 80], [40, 40]]  # For 640x640 input
    _STEPS = [4, 8, 16]
    _MIN_SIZES = [[16, 32], [64, 128], [256, 512]]
    _VARIANCE = [0.1, 0.2]

    def __init__(self, config: Optional[DetectorConfig] = None):
        super().__init__(config)
        self.session: Optional[ort.InferenceSession] = None
        self.input_name: Optional[str] = None
        self.output_names: list[str] = []
        self._anchors: Optional[np.ndarray] = None
        self._anchor_cache: dict = {}

    def initialize(self, model_path: str, providers: Optional[list[str]] = None) -> None:
        """Initialize RetinaFace ONNX model.

        Args:
            model_path: Path to RetinaFace ONNX model file.
            providers: ONNX Runtime providers. Default: CPUExecutionProvider.
        """
        if ort is None:
            raise RuntimeError('onnxruntime not installed. Run: pip install onnxruntime')

        if providers is None:
            providers = ['CPUExecutionProvider']

        # Create session
        self.session = ort.InferenceSession(model_path, providers=providers)

        # Get input/output names
        self.input_name = self.session.get_inputs()[0].name
        self.output_names = [o.name for o in self.session.get_outputs()]

        # Verify output count (boxes, scores, landmarks)
        if len(self.output_names) != 3:
            raise ValueError(f'Expected 3 outputs, got {len(self.output_names)}: {self.output_names}')

        # Pre-generate anchors for configured input size
        self._generate_anchors()

        self._initialized = True

    def _generate_anchors(self) -> None:
        """Generate prior anchors for the configured input size."""
        input_h, input_w = self.config.input_size
        anchors = []

        for i, (fm_h, fm_w) in enumerate(self._FEATURE_MAPS):
            step = self._STEPS[i]
            min_sizes = self._MIN_SIZES[i]

            # Adjust feature map size for actual input
            scale_h = input_h / 640.0
            scale_w = input_w / 640.0
            fm_h = int(fm_h * scale_h)
            fm_w = int(fm_w * scale_w)

            for h in range(fm_h):
                for w in range(fm_w):
                    cx = (w + 0.5) * step / input_w
                    cy = (h + 0.5) * step / input_h

                    for min_size in min_sizes:
                        s_kx = min_size / input_w
                        s_ky = min_size / input_h
                        anchors.append([cx, cy, s_kx, s_ky])

        self._anchors = np.array(anchors, dtype=np.float32)

    def detect(self, image: np.ndarray) -> DetectorResult:
        """Detect faces in a single image."""
        if not self._initialized:
            raise RuntimeError('Detector not initialized. Call initialize() first.')

        # Preprocess
        preprocess_start = time.perf_counter()
        input_tensor, scale = self._preprocess(image)
        preprocess_time_ms = (time.perf_counter() - preprocess_start) * 1000

        # Inference
        inference_start = time.perf_counter()
        outputs = self.session.run(self.output_names, {self.input_name: input_tensor})
        inference_time_ms = (time.perf_counter() - inference_start) * 1000

        # Postprocess
        faces = self._postprocess(outputs, image.shape[:2], scale)

        return DetectorResult(
            faces=faces,
            inference_time_ms=inference_time_ms,
            preprocess_time_ms=preprocess_time_ms,
        )

    def detect_batch(self, images: list[np.ndarray]) -> list[DetectorResult]:
        """Detect faces in multiple images."""
        # For simplicity, process sequentially
        # Could be optimized with true batching if model supports it
        return [self.detect(img) for img in images]

    def _preprocess(self, image: np.ndarray) -> tuple[np.ndarray, tuple[float, float]]:
        """Preprocess image: resize, normalize, convert to CHW tensor."""
        input_h, input_w = self.config.input_size
        img_h, img_w = image.shape[:2]

        # Resize with letterbox to preserve aspect ratio
        scale = min(input_w / img_w, input_h / img_h)
        new_w = int(img_w * scale)
        new_h = int(img_h * scale)

        resized = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_LINEAR)

        # Create padded canvas
        canvas = np.zeros((input_h, input_w, 3), dtype=np.uint8)
        canvas[:new_h, :new_w] = resized

        # BGR to RGB, normalize to [0, 1], CHW
        canvas = canvas[:, :, ::-1].astype(np.float32) / 255.0
        canvas = np.transpose(canvas, (2, 0, 1))  # HWC -> CHW
        canvas = np.expand_dims(canvas, axis=0)  # Add batch dim

        return canvas, (scale, scale)

    def _postprocess(
        self,
        outputs: list[np.ndarray],
        orig_shape: tuple[int, int],
        scale: tuple[float, float],
    ) -> list[DetectedFace]:
        """Postprocess model outputs to DetectedFace objects."""
        # Outputs: [boxes, scores, landmarks]
        # boxes: (1, N, 4) - normalized [x1, y1, x2, y2]
        # scores: (1, N, 2) - [bg_score, face_score]
        # landmarks: (1, N, 10) - 5 points * 2 coords

        boxes = outputs[0][0]  # (N, 4)
        scores = outputs[1][0, :, 1]  # (N,) - face class score
        landmarks = outputs[2][0]  # (N, 10)

        # Filter by score threshold
        mask = scores > self.config.score_threshold
        boxes = boxes[mask]
        scores = scores[mask]
        landmarks = landmarks[mask]

        if len(boxes) == 0:
            return []

        # Denormalize boxes to original image coordinates
        scale_x, scale_y = scale
        boxes[:, [0, 2]] /= scale_x
        boxes[:, [1, 3]] /= scale_y

        # Denormalize landmarks
        landmarks = landmarks.reshape(-1, 5, 2)
        landmarks[:, :, 0] /= scale_x
        landmarks[:, :, 1] /= scale_y

        # Apply NMS
        keep = self._nms(boxes, scores, self.config.nms_threshold)
        boxes = boxes[keep]
        scores = scores[keep]
        landmarks = landmarks[keep]

        # Limit max faces
        if len(boxes) > self.config.max_faces:
            boxes = boxes[:self.config.max_faces]
            scores = scores[:self.config.max_faces]
            landmarks = landmarks[:self.config.max_faces]

        # Convert to DetectedFace objects
        faces = []
        img_h, img_w = orig_shape

        for box, score, lmks in zip(boxes, scores, landmarks):
            # Clip to image bounds
            x1 = max(0, min(box[0], img_w - 1))
            y1 = max(0, min(box[1], img_h - 1))
            x2 = max(0, min(box[2], img_w - 1))
            y2 = max(0, min(box[3], img_h - 1))

            if x2 <= x1 or y2 <= y1:
                continue

            face = DetectedFace(
                bbox=np.array([x1, y1, x2, y2], dtype=np.float32),
                confidence=float(score),
                landmarks=lmks.astype(np.float32),
                image_size=(img_w, img_h),
            )
            faces.append(face)

        return faces

    def _nms(self, boxes: np.ndarray, scores: np.ndarray, iou_threshold: float) -> np.ndarray:
        """Non-maximum suppression."""
        if len(boxes) == 0:
            return np.array([], dtype=np.int32)

        x1 = boxes[:, 0]
        y1 = boxes[:, 1]
        x2 = boxes[:, 2]
        y2 = boxes[:, 3]

        areas = (x2 - x1) * (y2 - y1)
        order = scores.argsort()[::-1]

        keep = []
        while order.size > 0:
            i = order[0]
            keep.append(i)

            xx1 = np.maximum(x1[i], x1[order[1:]])
            yy1 = np.maximum(y1[i], y1[order[1:]])
            xx2 = np.minimum(x2[i], x2[order[1:]])
            yy2 = np.minimum(y2[i], y2[order[1:]])

            w = np.maximum(0.0, xx2 - xx1)
            h = np.maximum(0.0, yy2 - yy1)
            inter = w * h

            iou = inter / (areas[i] + areas[order[1:]] - inter)
            inds = np.where(iou <= iou_threshold)[0]
            order = order[inds + 1]

        return np.array(keep, dtype=np.int32)

    def warmup(self, num_runs: int = 3) -> float:
        """Warm up the model."""
        if not self._initialized:
            raise RuntimeError('Detector not initialized')

        dummy = np.zeros((self.config.input_size[1], self.config.input_size[0], 3), dtype=np.uint8)
        times = []

        for _ in range(num_runs):
            start = time.perf_counter()
            _ = self.detect(dummy)
            times.append((time.perf_counter() - start) * 1000)

        return float(np.mean(times))

    def release(self) -> None:
        """Release ONNX Runtime session."""
        self.session = None
        self._initialized = False