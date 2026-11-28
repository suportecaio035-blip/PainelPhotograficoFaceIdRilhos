"""
Tests for Rilios Face Engine Core Components
=============================================
Unit tests for detectors, aligners, embedders, stores, and types.
"""
import pytest
import numpy as np
from unittest.mock import Mock, patch, MagicMock


# ==============================================================================
# Type Tests
# ==============================================================================

class TestDetectedFace:
    """Tests for DetectedFace dataclass."""

    def test_valid_creation(self):
        from apps.recognition.core.types import DetectedFace

        face = DetectedFace(
            bbox=np.array([10, 20, 110, 120], dtype=np.float32),
            confidence=0.95,
            landmarks=np.random.rand(5, 2).astype(np.float32),
            image_size=(640, 480),
        )

        assert face.confidence == 0.95
        assert face.bbox_xyxy.shape == (4,)
        assert face.bbox_xywh.shape == (4,)
        assert face.area > 0

    def test_invalid_bbox_shape(self):
        from apps.recognition.core.types import DetectedFace

        with pytest.raises(ValueError):
            DetectedFace(
                bbox=np.array([10, 20, 110]),  # Wrong shape
                confidence=0.95,
                landmarks=np.random.rand(5, 2).astype(np.float32),
                image_size=(640, 480),
            )

    def test_invalid_landmarks_shape(self):
        from apps.recognition.core.types import DetectedFace

        with pytest.raises(ValueError):
            DetectedFace(
                bbox=np.array([10, 20, 110, 120], dtype=np.float32),
                confidence=0.95,
                landmarks=np.random.rand(4, 2).astype(np.float32),  # Wrong shape
                image_size=(640, 480),
            )

    def test_invalid_confidence(self):
        from apps.recognition.core.types import DetectedFace

        with pytest.raises(ValueError):
            DetectedFace(
                bbox=np.array([10, 20, 110, 120], dtype=np.float32),
                confidence=1.5,  # Out of range
                landmarks=np.random.rand(5, 2).astype(np.float32),
                image_size=(640, 480),
            )

    def test_to_dict(self):
        from apps.recognition.core.types import DetectedFace

        face = DetectedFace(
            bbox=np.array([10, 20, 110, 120], dtype=np.float32),
            confidence=0.95,
            landmarks=np.array([[1,2],[3,4],[5,6],[7,8],[9,10]], dtype=np.float32),
            image_size=(640, 480),
        )

        d = face.to_dict()
        assert 'bbox' in d
        assert 'confidence' in d
        assert 'landmarks' in d
        assert 'image_size' in d


class TestAlignedFace:
    """Tests for AlignedFace dataclass."""

    def test_valid_creation(self):
        from apps.recognition.core.types import AlignedFace, DetectedFace

        source = DetectedFace(
            bbox=np.array([10, 20, 110, 120], dtype=np.float32),
            confidence=0.95,
            landmarks=np.random.rand(5, 2).astype(np.float32),
            image_size=(640, 480),
        )

        aligned = AlignedFace(
            image=np.zeros((112, 112, 3), dtype=np.uint8),
            transform_matrix=np.eye(2, 3, dtype=np.float32),
            source_face=source,
        )

        assert aligned.image.shape == (112, 112, 3)
        assert aligned.transform_matrix.shape == (2, 3)


class TestFaceEmbedding:
    """Tests for FaceEmbedding dataclass."""

    def test_valid_creation(self):
        from apps.recognition.core.types import FaceEmbedding

        vec = np.random.rand(512).astype(np.float32)
        vec = vec / np.linalg.norm(vec)  # Normalize

        emb = FaceEmbedding(vector=vec, model_name='EdgeFace-XXS')

        assert emb.vector.shape == (512,)
        assert emb.model_name == 'EdgeFace-XXS'

    def test_invalid_dimension(self):
        from apps.recognition.core.types import FaceEmbedding

        with pytest.raises(ValueError):
            FaceEmbedding(vector=np.random.rand(256).astype(np.float32), model_name='Test')

    def test_not_normalized(self):
        from apps.recognition.core.types import FaceEmbedding

        vec = np.random.rand(512).astype(np.float32) * 10  # Not normalized

        with pytest.raises(ValueError):
            FaceEmbedding(vector=vec, model_name='Test')

    def test_similarity(self):
        from apps.recognition.core.types import FaceEmbedding

        vec1 = np.random.rand(512).astype(np.float32)
        vec1 = vec1 / np.linalg.norm(vec1)

        vec2 = vec1.copy()  # Identical
        emb1 = FaceEmbedding(vector=vec1, model_name='Test')
        emb2 = FaceEmbedding(vector=vec2, model_name='Test')

        sim = emb1.similarity(emb2)
        assert abs(sim - 1.0) < 1e-5

    def test_serialization(self):
        from apps.recognition.core.types import FaceEmbedding

        vec = np.random.rand(512).astype(np.float32)
        vec = vec / np.linalg.norm(vec)

        emb = FaceEmbedding(vector=vec, model_name='Test')

        # Test to_bytes/from_bytes
        data = emb.to_bytes()
        emb2 = FaceEmbedding.from_bytes(data, 'Test')

        assert np.allclose(emb.vector, emb2.vector)

        # Test to_list
        lst = emb.to_list()
        assert len(lst) == 512
        assert all(isinstance(x, float) for x in lst)


class TestSearchResult:
    """Tests for SearchResult dataclass."""

    def test_valid_creation(self):
        from apps.recognition.core.types import SearchResult, FaceEmbedding

        vec = np.random.rand(512).astype(np.float32)
        vec = vec / np.linalg.norm(vec)
        emb = FaceEmbedding(vector=vec, model_name='Test')

        result = SearchResult(
            face_reference_id=1,
            photo_id=10,
            event_id=5,
            similarity=0.85,
            embedding=emb,
            metadata={'bbox': [10, 20, 110, 120]},
        )

        assert result.similarity == 0.85
        assert result.face_reference_id == 1


class TestQualityMetrics:
    """Tests for QualityMetrics dataclass."""

    def test_is_suitable(self):
        from apps.recognition.core.types import QualityMetrics

        # Good quality
        q = QualityMetrics(
            score=0.8, brightness=128, sharpness=100,
            pose_yaw=5, pose_pitch=2, pose_roll=1,
            occlusion_score=0.1,
        )
        assert q.is_suitable() is True

        # Low quality
        q2 = QualityMetrics(
            score=0.3, brightness=128, sharpness=100,
            pose_yaw=5, pose_pitch=2, pose_roll=1,
            occlusion_score=0.1,
        )
        assert q2.is_suitable() is False

        # High pose
        q3 = QualityMetrics(
            score=0.8, brightness=128, sharpness=100,
            pose_yaw=45, pose_pitch=2, pose_roll=1,
            occlusion_score=0.1,
        )
        assert q3.is_suitable() is False


# ==============================================================================
# Aligner Tests
# ==============================================================================

class TestArcFaceAligner:
    """Tests for ArcFaceAligner."""

    @pytest.fixture
    def aligner(self):
        from apps.recognition.core.aligners.arcface import ArcFaceAligner
        from apps.recognition.core.aligners import AlignerConfig

        return ArcFaceAligner(AlignerConfig(output_size=(112, 112)))

    @pytest.fixture
    def sample_face(self):
        from apps.recognition.core.types import DetectedFace

        # Create a face with landmarks roughly at ArcFace template positions
        landmarks = np.array([
            [40, 52],   # left eye
            [74, 52],   # right eye
            [56, 72],   # nose
            [42, 92],   # left mouth
            [71, 92],   # right mouth
        ], dtype=np.float32)

        return DetectedFace(
            bbox=np.array([30, 40, 90, 110], dtype=np.float32),
            confidence=0.9,
            landmarks=landmarks,
            image_size=(200, 200),
        )

    def test_align(self, aligner, sample_face):
        # Create a dummy image
        image = np.random.randint(0, 255, (200, 200, 3), dtype=np.uint8)

        aligned = aligner.align(image, sample_face)

        assert aligned.image.shape == (112, 112, 3)
        assert aligned.transform_matrix.shape == (2, 3)
        assert aligned.source_face == sample_face

    def test_align_batch(self, aligner, sample_face):
        image = np.random.randint(0, 255, (200, 200, 3), dtype=np.uint8)
        faces = [sample_face, sample_face]

        aligned = aligner.align_batch(image, faces)

        assert len(aligned) == 2
        assert all(a.image.shape == (112, 112, 3) for a in aligned)

    def test_estimate_transform(self, aligner, sample_face):
        transform = aligner.estimate_transform(sample_face.landmarks)

        assert transform.shape == (2, 3)
        # Transform should map landmarks close to template
        from apps.recognition.core.aligners import ArcFaceTemplate
        src = sample_face.landmarks.astype(np.float32)
        dst = ArcFaceTemplate.POINTS_112.astype(np.float32)

        # Apply transform
        src_h = np.hstack([src, np.ones((5, 1))])
        transformed = (transform @ src_h.T).T

        # Should be close to template (within a few pixels)
        error = np.mean(np.abs(transformed - dst))
        assert error < 5.0  # pixels


# ==============================================================================
# Detector Config Tests
# ==============================================================================

class TestDetectorConfig:
    """Tests for DetectorConfig."""

    def test_defaults(self):
        from apps.recognition.core.detectors import DetectorConfig

        config = DetectorConfig()

        assert config.input_size == (640, 640)
        assert config.score_threshold == 0.5
        assert config.nms_threshold == 0.4
        assert config.max_faces == 50
        assert config.use_landmarks is True

    def test_custom(self):
        from apps.recognition.core.detectors import DetectorConfig

        config = DetectorConfig(
            input_size=(320, 320),
            score_threshold=0.7,
            max_faces=10,
        )

        assert config.input_size == (320, 320)
        assert config.score_threshold == 0.7
        assert config.max_faces == 10


# ==============================================================================
# Embedder Config Tests
# ==============================================================================

class TestEmbedderConfig:
    """Tests for EmbedderConfig."""

    def test_defaults(self):
        from apps.recognition.core.embedders import EmbedderConfig

        config = EmbedderConfig()

        assert config.input_size == (112, 112)
        assert config.normalize is True
        assert config.batch_size == 1


# ==============================================================================
# Vector Store Config Tests
# ==============================================================================

class TestVectorStoreConfig:
    """Tests for VectorStoreConfig."""

    def test_defaults(self):
        from apps.recognition.core.stores import VectorStoreConfig

        config = VectorStoreConfig()

        assert config.embedding_dim == 512
        assert config.index_type == 'ivfflat'
        assert config.similarity_metric == 'cosine'

    def test_invalid_metric(self):
        from apps.recognition.core.stores import VectorStoreConfig

        with pytest.raises(ValueError):
            VectorStoreConfig(similarity_metric='invalid')

    def test_invalid_dim(self):
        from apps.recognition.core.stores import VectorStoreConfig

        with pytest.raises(ValueError):
            VectorStoreConfig(embedding_dim=0)


# ==============================================================================
# ArcFace Template Tests
# ==============================================================================

class TestArcFaceTemplate:
    """Tests for ArcFaceTemplate constants."""

    def test_template_shape(self):
        from apps.recognition.core.aligners import ArcFaceTemplate

        assert ArcFaceTemplate.POINTS_112.shape == (5, 2)
        assert ArcFaceTemplate.POINTS_112.dtype == np.float32

    def test_landmark_indices(self):
        from apps.recognition.core.aligners import ArcFaceTemplate

        assert ArcFaceTemplate.LEFT_EYE == 0
        assert ArcFaceTemplate.RIGHT_EYE == 1
        assert ArcFaceTemplate.NOSE == 2
        assert ArcFaceTemplate.LEFT_MOUTH == 3
        assert ArcFaceTemplate.RIGHT_MOUTH == 4

    def test_get_template_scaled(self):
        from apps.recognition.core.aligners import ArcFaceTemplate

        template_224 = ArcFaceTemplate.get_template((224, 224))
        assert template_224.shape == (5, 2)
        # Should be 2x the 112 template
        assert np.allclose(template_224, ArcFaceTemplate.POINTS_112 * 2)

    def test_eye_center(self):
        from apps.recognition.core.aligners import ArcFaceTemplate

        landmarks = np.array([
            [10, 20],  # left eye
            [30, 20],  # right eye
            [20, 40],  # nose
            [15, 50],  # left mouth
            [25, 50],  # right mouth
        ], dtype=np.float32)

        center = ArcFaceTemplate.eye_center(landmarks)
        expected = np.array([20, 20], dtype=np.float32)

        assert np.allclose(center, expected)


# ==============================================================================
# FaceEngine Integration Tests (Mocked)
# ==============================================================================

class TestFaceEngine:
    """Integration tests for FaceEngine (with mocked models)."""

    @patch('apps.recognition.core.detectors.retinaface.ort')
    @patch('apps.recognition.core.embedders.edgeface.ort')
    @patch('apps.recognition.core.stores.pgvector.psycopg')
    @patch('apps.recognition.core.stores.pgvector.ConnectionPool')
    def test_engine_initialization(self, mock_connection_pool, mock_psycopg, mock_embedder_ort, mock_detector_ort):
        from apps.recognition.core import FaceEngine
        from apps.recognition.core.detectors import DetectorConfig
        from apps.recognition.core.embedders import EmbedderConfig
        from apps.recognition.core.stores import VectorStoreConfig

        # Mock ONNX Runtime
        mock_detector_session = MagicMock()
        mock_detector_session.get_inputs.return_value = [Mock(name='input', shape=[1, 3, 640, 640])]
        mock_detector_session.get_outputs.return_value = [
            Mock(name='boxes', shape=[1, 100, 4]),
            Mock(name='scores', shape=[1, 100, 2]),
            Mock(name='landmarks', shape=[1, 100, 10]),
        ]
        mock_detector_session.run.return_value = [
            np.zeros((1, 100, 4), dtype=np.float32),
            np.zeros((1, 100, 2), dtype=np.float32),
            np.zeros((1, 100, 10), dtype=np.float32),
        ]
        mock_detector_ort.InferenceSession.return_value = mock_detector_session

        mock_embedder_session = MagicMock()
        mock_embedder_session.get_inputs.return_value = [Mock(name='input', shape=[1, 3, 112, 112])]
        mock_embedder_session.get_outputs.return_value = [Mock(name='output', shape=[1, 512])]
        mock_embedder_session.run.return_value = [np.random.rand(1, 512).astype(np.float32)]
        mock_embedder_ort.InferenceSession.return_value = mock_embedder_session

        # Mock psycopg
        mock_pool = MagicMock()
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_pool.connection.return_value.__enter__.return_value = mock_conn
        mock_conn.cursor.return_value.__enter__.return_value = mock_cur
        mock_cur.fetchone.return_value = {'id': 1}
        mock_connection_pool.return_value = mock_pool
        mock_psycopg.rows.dict_row = 'dict_row_mock'

        # Create engine
        engine = FaceEngine()
        engine.initialize(
            detector_path='fake_detector.onnx',
            embedder_path='fake_embedder.onnx',
            db_url='postgresql://fake',
        )

        assert engine._initialized is True

        engine.release()


# ==============================================================================
# Run with pytest
# ==============================================================================

if __name__ == '__main__':
    pytest.main([__file__, '-v'])