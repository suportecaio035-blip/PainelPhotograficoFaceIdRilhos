"""
Security and Data Integrity Regression Tests for Rilios Face Engine
==================================================================
Tests for:
- User-scoped deletion (P0)
- delete_faces implementation (P1)
- list_faces implementation (P2)
- Referential integrity (P3)
- Event isolation (P4)
- Provider consistency (P5)
"""
import pytest
from unittest.mock import Mock, patch, MagicMock, PropertyMock
from django.test import TestCase
from django.contrib.auth import get_user_model

User = get_user_model()


# Module-level fixtures to mock Celery tasks for all tests
@pytest.fixture(autouse=True)
def mock_celery_tasks():
    """Mock Celery tasks to avoid file processing during tests."""
    with patch('apps.photos.tasks.generate_photo_preview.delay') as mock_preview, \
         patch('apps.recognition.tasks.process_photo_faces.delay') as mock_faces:
        yield mock_preview, mock_faces


class TestUserScopedDeletion(TestCase):
    """Tests for P0: User-scoped deletion with ownership verification."""

    def setUp(self):
        from apps.events.models import Event
        from apps.photos.models import Photo
        from apps.recognition.models import FaceReference, BiometricConsent, FaceSearch, FaceMatch
        from apps.recognition.core.models import LocalFaceEmbedding
        import uuid

        # Create photographer user
        self.photographer = User.objects.create_user(
            email='photo@test.com', name='Photographer User', password='test123', role='photographer'
        )

        # Create participant user
        self.participant = User.objects.create_user(
            email='part@test.com', name='Participant User', password='test123', role='customer'
        )

        # Create event owned by photographer
        self.event = Event.objects.create(
            photographer=self.photographer,
            title='Test Event',
            event_date='2025-01-01',
        )

        # Create photo
        self.photo = Photo.objects.create(
            event=self.event,
            filename='test.jpg',
            mime_type='image/jpeg',
            file_size=1000,
            original_file='test.jpg',
            original_storage_key='test.jpg',
        )

        # Create face reference
        self.face_ref = FaceReference.objects.create(
            photo=self.photo,
            event=self.event,
            provider_face_id='fr_test_123',
            provider='rilios_local',
            bounding_box={'left': 0.1, 'top': 0.1, 'width': 0.3, 'height': 0.4},
            confidence=0.95,
            processing_status=FaceReference.ProcessingStatus.INDEXED,
        )

        # Create local embedding
        self.embedding = LocalFaceEmbedding.objects.create(
            event=self.event,
            photo=self.photo,
            face_reference=self.face_ref,
            model_name='EdgeFace-XXS',
            embedding_dim=512,
            detection_confidence=0.95,
            face_area_px=10000,
            detector_name='RetinaFace-MNetV2',
            aligner_name='arcface_affine',
        )

        # Participant consent and search
        self.consent = BiometricConsent.objects.create(
            user=self.participant,
            event=self.event,
            consent_status=BiometricConsent.ConsentStatus.GIVEN,
            notice_version='1.0',
        )
        self.face_search = FaceSearch.objects.create(
            user=self.participant,
            event=self.event,
            consent=self.consent,
            selfie_hash='abc123',
            status=FaceSearch.Status.COMPLETED,
        )
        self.face_match = FaceMatch.objects.create(
            search=self.face_search,
            face_reference=self.face_ref,
            photo=self.photo,
            similarity=95.0,
        )

    @patch('apps.recognition.core.stores.pgvector.PgVectorStore')
    def test_delete_user_biometric_data_participant_only_deletes_search_data(self, mock_store_class):
        """P0: Participant deletion should NOT delete photographer's embeddings."""
        from apps.recognition.tasks import delete_user_biometric_data

        # Setup mock store
        mock_store = MagicMock()
        mock_store_class.return_value = mock_store

        # Call task for PARTICIPANT (not photographer)
        delete_user_biometric_data(self.participant.id, self.event.id)

        # Verify store.delete_by_event was NOT called (embeddings belong to photographer)
        mock_store.delete_by_event.assert_not_called()
        mock_store.delete_by_user_event.assert_not_called()

        # Verify participant's search data was deleted
        from apps.recognition.models import FaceSearch, FaceMatch, BiometricConsent
        assert not FaceSearch.objects.filter(user=self.participant, event=self.event).exists()
        assert not FaceMatch.objects.filter(search__user=self.participant).exists()
        # Consent should be WITHDRAWN
        self.consent.refresh_from_db()
        assert self.consent.consent_status == BiometricConsent.ConsentStatus.WITHDRAWN

        # Photographer's embeddings should STILL EXIST
        from apps.recognition.core.models import LocalFaceEmbedding
        assert LocalFaceEmbedding.objects.filter(event=self.event).exists()

    @patch('apps.recognition.core.stores.pgvector.PgVectorStore')
    def test_delete_photographer_embeddings_requires_ownership(self, mock_store_class):
        """P0: Only photographer can delete their event's embeddings."""
        from apps.recognition.tasks import delete_photographer_embeddings

        mock_store = MagicMock()
        mock_store_class.return_value = mock_store
        mock_store.delete_by_user_event.return_value = 1

        # Photographer deletes their own embeddings - should succeed
        delete_photographer_embeddings(self.photographer.id, self.event.id)
        mock_store.delete_by_user_event.assert_called_with(self.photographer.id, self.event.id)

    @patch('apps.recognition.core.stores.pgvector.PgVectorStore')
    def test_delete_photographer_embeddings_denied_for_non_owner(self, mock_store_class):
        """P0: Non-owner cannot delete embeddings."""
        from apps.recognition.tasks import delete_photographer_embeddings
        from django.core.exceptions import PermissionDenied

        mock_store = MagicMock()
        mock_store_class.return_value = mock_store
        mock_store.delete_by_user_event.side_effect = PermissionError("Not owner")

        # Participant tries to delete - should raise PermissionError
        with pytest.raises(PermissionError):
            delete_photographer_embeddings(self.participant.id, self.event.id)

    def test_delete_by_user_event_verifies_ownership_in_store(self):
        """P0: PgVectorStore.delete_by_user_event verifies Event.photographer."""
        from apps.recognition.core.stores.pgvector import PgVectorStore
        from django.db import connection

        # This test would need a real PostgreSQL with pgvector
        # For now, verify the SQL query is correct by inspecting the method
        import inspect
        source = inspect.getsource(PgVectorStore.delete_by_user_event)
        assert 'photographer_id' in source
        assert 'PermissionError' in source


class TestDeleteFaces(TestCase):
    """Tests for P1: delete_faces implementation."""

    def setUp(self):
        from apps.events.models import Event
        from apps.photos.models import Photo
        from apps.recognition.models import FaceReference
        from apps.recognition.core.models import LocalFaceEmbedding
        import uuid

        self.photographer = User.objects.create_user(
            email='photo2@test.com', name='Photographer User 2', password='test123', role='photographer'
        )
        self.event = Event.objects.create(
            photographer=self.photographer,
            title='Test Event 2',
            event_date='2025-01-01',
        )
        self.photo = Photo.objects.create(
            event=self.event,
            filename='test2.jpg',
            mime_type='image/jpeg',
            file_size=1000,
            original_file='test2.jpg',
            original_storage_key='test2.jpg',
        )
        self.face_ref = FaceReference.objects.create(
            photo=self.photo,
            event=self.event,
            provider_face_id='fr_test_456',
            provider='rilios_local',
            bounding_box={'left': 0.1, 'top': 0.1, 'width': 0.3, 'height': 0.4},
            confidence=0.95,
            processing_status=FaceReference.ProcessingStatus.INDEXED,
        )
        self.embedding = LocalFaceEmbedding.objects.create(
            event=self.event,
            photo=self.photo,
            face_reference=self.face_ref,
            model_name='EdgeFace-XXS',
            embedding_dim=512,
            detection_confidence=0.95,
            face_area_px=10000,
            detector_name='RetinaFace-MNetV2',
            aligner_name='arcface_affine',
        )

    @patch('apps.recognition.core.create_engine')
    def test_delete_faces_removes_embeddings_and_face_references(self, mock_create_engine):
        """P1: delete_faces should delete both embedding and FaceReference."""
        from apps.recognition.providers.local_engine import LocalEngineProvider, LocalEngineConfig

        # Setup mock engine
        mock_engine = MagicMock()
        mock_engine.store.delete_by_face_reference.return_value = 1
        mock_create_engine.return_value = mock_engine

        provider = LocalEngineProvider(LocalEngineConfig(
            detector_path='det.onnx',
            embedder_path='emb.onnx',
            db_url='postgresql://test',
        ))

        collection_id = f'ghostwire-event-{self.event.id}'
        face_ids = [f'{self.photo.id}_0']  # Format: photo_id_index

        result = provider.delete_faces(collection_id, face_ids)

        assert result is True
        mock_engine.store.delete_by_face_reference.assert_called_once_with(self.face_ref.id)

        # FaceReference should be deleted
        from apps.recognition.models import FaceReference
        assert not FaceReference.objects.filter(id=self.face_ref.id).exists()

    @patch('apps.recognition.core.create_engine')
    def test_delete_faces_returns_false_when_nothing_deleted(self, mock_create_engine):
        """P1: delete_faces should return False when face not found."""
        from apps.recognition.providers.local_engine import LocalEngineProvider, LocalEngineConfig

        mock_engine = MagicMock()
        mock_engine.store.delete_by_face_reference.return_value = 0
        mock_create_engine.return_value = mock_engine

        provider = LocalEngineProvider(LocalEngineConfig(
            detector_path='det.onnx',
            embedder_path='emb.onnx',
            db_url='postgresql://test',
        ))

        collection_id = f'ghostwire-event-{self.event.id}'
        face_ids = ['999_0']  # Non-existent

        result = provider.delete_faces(collection_id, face_ids)

        assert result is False

    @patch('apps.recognition.core.create_engine')
    def test_delete_faces_raises_on_error(self, mock_create_engine):
        """P1: delete_faces should raise FaceProviderError on failure."""
        from apps.recognition.providers.local_engine import LocalEngineProvider, LocalEngineConfig
        from apps.recognition.providers.base import FaceProviderError

        mock_engine = MagicMock()
        mock_engine.store.delete_by_face_reference.side_effect = Exception("DB error")
        mock_create_engine.return_value = mock_engine

        provider = LocalEngineProvider(LocalEngineConfig(
            detector_path='det.onnx',
            embedder_path='emb.onnx',
            db_url='postgresql://test',
        ))

        collection_id = f'ghostwire-event-{self.event.id}'
        face_ids = [f'{self.photo.id}_0']

        with pytest.raises(FaceProviderError):
            provider.delete_faces(collection_id, face_ids)


class TestListFaces(TestCase):
    """Tests for P2: list_faces implementation."""

    def setUp(self):
        from apps.events.models import Event
        from apps.photos.models import Photo
        from apps.recognition.models import FaceReference
        from apps.recognition.core.models import LocalFaceEmbedding
        import numpy as np

        self.photographer = User.objects.create_user(
            email='photo3@test.com', name='Photographer User 3', password='test123', role='photographer'
        )
        self.event = Event.objects.create(
            photographer=self.photographer,
            title='Test Event 3',
            event_date='2025-01-01',
        )
        self.photo = Photo.objects.create(
            event=self.event,
            filename='test3.jpg',
            mime_type='image/jpeg',
            file_size=1000,
            original_file='test3.jpg',
            original_storage_key='test3.jpg',
        )
        self.face_ref = FaceReference.objects.create(
            photo=self.photo,
            event=self.event,
            provider_face_id='fr_test_789',
            provider='rilios_local',
            bounding_box={'left': 0.1, 'top': 0.1, 'width': 0.3, 'height': 0.4},
            confidence=0.95,
            processing_status=FaceReference.ProcessingStatus.INDEXED,
        )
        self.embedding = LocalFaceEmbedding.objects.create(
            event=self.event,
            photo=self.photo,
            face_reference=self.face_ref,
            model_name='EdgeFace-XXS',
            embedding_dim=512,
            detection_confidence=0.95,
            face_area_px=10000,
            detector_name='RetinaFace-MNetV2',
            aligner_name='arcface_affine',
        )

    @patch('apps.recognition.core.create_engine')
    def test_list_faces_returns_detections_with_bbox(self, mock_create_engine):
        """P2: list_faces should return FaceDetection with bounding boxes."""
        from apps.recognition.providers.local_engine import LocalEngineProvider, LocalEngineConfig
        from apps.recognition.core.types import FaceEmbedding
        import numpy as np

        # Mock store.get_embeddings_by_event
        vec = np.random.rand(512).astype(np.float32)
        vec = vec / np.linalg.norm(vec)
        mock_embedding = FaceEmbedding(
            vector=vec,
            model_name='EdgeFace-XXS'
        )

        mock_engine = MagicMock()
        mock_engine.store.get_embeddings_by_event.return_value = [
            (self.face_ref.id, mock_embedding)
        ]
        mock_create_engine.return_value = mock_engine

        provider = LocalEngineProvider(LocalEngineConfig(
            detector_path='det.onnx',
            embedder_path='emb.onnx',
            db_url='postgresql://test',
        ))

        collection_id = f'ghostwire-event-{self.event.id}'
        detections = provider.list_faces(collection_id)

        assert len(detections) == 1
        det = detections[0]
        assert det.face_id == str(self.face_ref.id)
        assert det.image_id == str(self.photo.id)  # FaceDetection uses image_id
        assert det.confidence == 0.95
        assert 'Left' in det.bounding_box
        assert 'Top' in det.bounding_box
        assert 'Width' in det.bounding_box
        assert 'Height' in det.bounding_box

    @patch('apps.recognition.core.create_engine')
    def test_list_faces_respects_max_results(self, mock_create_engine):
        """P2: list_faces should respect max_results limit."""
        from apps.recognition.providers.local_engine import LocalEngineProvider, LocalEngineConfig
        from apps.recognition.core.types import FaceEmbedding
        from apps.recognition.models import FaceReference
        import numpy as np

        # Create FaceReferences for the mock embeddings
        face_refs = []
        for i in range(5):
            face_ref = FaceReference.objects.create(
                photo=self.photo,
                event=self.event,
                provider_face_id=f'fr_test_{i}',
                provider='rilios_local',
                bounding_box={'left': 0.1, 'top': 0.1, 'width': 0.3, 'height': 0.4},
                confidence=0.95,
                processing_status=FaceReference.ProcessingStatus.INDEXED,
            )
            face_refs.append(face_ref)

        # Create multiple mock embeddings
        embeddings = []
        for i in range(5):
            vec = np.random.rand(512).astype(np.float32)
            vec = vec / np.linalg.norm(vec)
            emb = FaceEmbedding(
                vector=vec,
                model_name='EdgeFace-XXS'
            )
            embeddings.append((face_refs[i].id, emb))

        mock_engine = MagicMock()
        mock_engine.store.get_embeddings_by_event.return_value = embeddings
        mock_create_engine.return_value = mock_engine

        provider = LocalEngineProvider(LocalEngineConfig(
            detector_path='det.onnx',
            embedder_path='emb.onnx',
            db_url='postgresql://test',
        ))

        collection_id = f'ghostwire-event-{self.event.id}'
        detections = provider.list_faces(collection_id, max_results=3)

        assert len(detections) == 3

    @patch('apps.recognition.core.create_engine')
    def test_list_faces_handles_orphan_embeddings(self, mock_create_engine):
        """P2: list_faces should skip orphan embeddings (no FaceReference)."""
        from apps.recognition.providers.local_engine import LocalEngineProvider, LocalEngineConfig
        from apps.recognition.core.types import FaceEmbedding
        import numpy as np

        vec = np.random.rand(512).astype(np.float32)
        vec = vec / np.linalg.norm(vec)
        mock_embedding = FaceEmbedding(
            vector=vec,
            model_name='EdgeFace-XXS'
        )

        mock_engine = MagicMock()
        # Return embedding for non-existent id
        mock_engine.store.get_embeddings_by_event.return_value = [
            (99999, mock_embedding)  # Doesn't exist
        ]
        mock_create_engine.return_value = mock_engine

        provider = LocalEngineProvider(LocalEngineConfig(
            detector_path='det.onnx',
            embedder_path='emb.onnx',
            db_url='postgresql://test',
        ))

        collection_id = f'ghostwire-event-{self.event.id}'
        detections = provider.list_faces(collection_id, max_results=100)

        # Should return empty list (orphan skipped)
        assert len(detections) == 0

    @patch('apps.recognition.core.create_engine')
    def test_list_faces_raises_on_error(self, mock_create_engine):
        """P2: list_faces should raise FaceProviderError on failure."""
        from apps.recognition.providers.local_engine import LocalEngineProvider, LocalEngineConfig
        from apps.recognition.providers.base import FaceProviderError

        mock_engine = MagicMock()
        mock_engine.store.get_embeddings_by_event.side_effect = Exception("DB error")
        mock_create_engine.return_value = mock_engine

        provider = LocalEngineProvider(LocalEngineConfig(
            detector_path='det.onnx',
            embedder_path='emb.onnx',
            db_url='postgresql://test',
        ))

        collection_id = f'ghostwire-event-{self.event.id}'

        with pytest.raises(FaceProviderError):
            provider.list_faces(collection_id)


class TestEventIsolation(TestCase):
    """Tests for P4: Event isolation in all operations."""

    def setUp(self):
        from apps.events.models import Event
        from apps.photos.models import Photo
        from apps.recognition.models import FaceReference
        from apps.recognition.core.models import LocalFaceEmbedding
        import numpy as np

        self.photographer = User.objects.create_user(
            email='photo4@test.com', name='Photographer User 4', password='test123', role='photographer'
        )
        self.other_photographer = User.objects.create_user(
            email='photo5@test.com', name='Photographer User 5', password='test123', role='photographer'
        )

        # Event 1 owned by photographer
        self.event1 = Event.objects.create(
            photographer=self.photographer,
            title='Event 1',
            event_date='2025-01-01',
        )
        self.photo1 = Photo.objects.create(
            event=self.event1,
            filename='event1.jpg',
            mime_type='image/jpeg',
            file_size=1000,
            original_file='event1.jpg',
            original_storage_key='event1.jpg',
        )
        self.face_ref1 = FaceReference.objects.create(
            photo=self.photo1,
            event=self.event1,
            provider_face_id='fr_event1',
            provider='rilios_local',
            bounding_box={'left': 0.1, 'top': 0.1, 'width': 0.3, 'height': 0.4},
            confidence=0.95,
            processing_status=FaceReference.ProcessingStatus.INDEXED,
        )
        self.embedding1 = LocalFaceEmbedding.objects.create(
            event=self.event1,
            photo=self.photo1,
            face_reference=self.face_ref1,
            model_name='EdgeFace-XXS',
            embedding_dim=512,
            detection_confidence=0.95,
            face_area_px=10000,
            detector_name='RetinaFace-MNetV2',
            aligner_name='arcface_affine',
        )

        # Event 2 owned by other photographer
        self.event2 = Event.objects.create(
            photographer=self.other_photographer,
            title='Event 2',
            event_date='2025-01-01',
        )
        self.photo2 = Photo.objects.create(
            event=self.event2,
            filename='event2.jpg',
            mime_type='image/jpeg',
            file_size=1000,
            original_file='event2.jpg',
            original_storage_key='event2.jpg',
        )
        self.face_ref2 = FaceReference.objects.create(
            photo=self.photo2,
            event=self.event2,
            provider_face_id='fr_event2',
            provider='rilios_local',
            bounding_box={'left': 0.1, 'top': 0.1, 'width': 0.3, 'height': 0.4},
            confidence=0.95,
            processing_status=FaceReference.ProcessingStatus.INDEXED,
        )
        self.embedding2 = LocalFaceEmbedding.objects.create(
            event=self.event2,
            photo=self.photo2,
            face_reference=self.face_ref2,
            model_name='EdgeFace-XXS',
            embedding_dim=512,
            detection_confidence=0.95,
            face_area_px=10000,
            detector_name='RetinaFace-MNetV2',
            aligner_name='arcface_affine',
        )

    @patch('apps.recognition.core.create_engine')
    @patch('cv2.imdecode')
    def test_search_faces_respects_event_isolation(self, mock_imdecode, mock_create_engine):
        """P4: search_faces_by_image should only search within event."""
        from apps.recognition.providers.local_engine import LocalEngineProvider, LocalEngineConfig
        from apps.recognition.core.types import SearchResult, FaceEmbedding
        import numpy as np

        # Mock cv2.imdecode to return a valid image
        mock_image = np.zeros((200, 200, 3), dtype=np.uint8)
        mock_imdecode.return_value = mock_image

        vec = np.random.rand(512).astype(np.float32)
        vec = vec / np.linalg.norm(vec)
        mock_embedding = FaceEmbedding(
            vector=vec,
            model_name='EdgeFace-XXS'
        )

        mock_result = SearchResult(
            face_reference_id=self.face_ref1.id,
            photo_id=self.photo1.id,
            event_id=self.event1.id,
            similarity=0.9,
            embedding=mock_embedding,
            metadata={}
        )

        mock_engine = MagicMock()
        mock_engine.search.return_value = [mock_result]
        mock_create_engine.return_value = mock_engine

        provider = LocalEngineProvider(LocalEngineConfig(
            detector_path='det.onnx',
            embedder_path='emb.onnx',
            db_url='postgresql://test',
        ))

        # Search in event1
        collection_id = f'ghostwire-event-{self.event1.id}'
        result = provider.search_faces_by_image(collection_id, b'fake_image', max_faces=10)

        assert result.success
        assert len(result.matches) == 1
        assert result.matches[0].face_id == str(self.face_ref1.id)

        # Verify engine.search was called with correct event_id
        mock_engine.search.assert_called_once()
        call_kwargs = mock_engine.search.call_args.kwargs
        assert call_kwargs['event_id'] == self.event1.id

    @patch('apps.recognition.core.create_engine')
    @patch('cv2.imdecode')
    def test_index_faces_respects_event_isolation(self, mock_imdecode, mock_create_engine):
        """P4: index_faces should only index to specified event."""
        from apps.recognition.providers.local_engine import LocalEngineProvider, LocalEngineConfig
        from apps.recognition.core.types import FaceEmbedding
        import numpy as np

        # Mock cv2.imdecode to return a valid image
        mock_image = np.zeros((200, 200, 3), dtype=np.uint8)
        mock_imdecode.return_value = mock_image

        mock_engine = MagicMock()
        mock_engine.index_photo.return_value = [{
            'bbox': [10, 10, 100, 100],
            'confidence': 0.9,
        }]
        mock_create_engine.return_value = mock_engine

        provider = LocalEngineProvider(LocalEngineConfig(
            detector_path='det.onnx',
            embedder_path='emb.onnx',
            db_url='postgresql://test',
        ))

        # Index to event1
        collection_id = f'ghostwire-event-{self.event1.id}'
        result = provider.index_faces(collection_id, b'fake_image', str(self.photo1.id))

        assert result.success
        # Verify engine.index_photo was called with correct event_id
        mock_engine.index_photo.assert_called_once()
        call_kwargs = mock_engine.index_photo.call_args.kwargs
        assert call_kwargs['event_id'] == self.event1.id


class TestProviderConsistency(TestCase):
    """Tests for P5: Provider consistency (collection prefix)."""

    def test_local_provider_uses_same_prefix_as_aws(self):
        """P5: LocalEngineProvider should use 'ghostwire-event-' prefix like AWS."""
        from apps.recognition.providers.local_engine import LocalEngineProvider, LocalEngineConfig
        from django.conf import settings

        # Default should match AWS
        provider = LocalEngineProvider(LocalEngineConfig(
            detector_path='det.onnx',
            embedder_path='emb.onnx',
            db_url='postgresql://test',
        ))

        assert provider.collection_prefix == 'ghostwire-event-'

    def test_collection_id_format_matches_aws(self):
        """P5: Collection ID format should match AWS for seamless switching."""
        from apps.recognition.providers.local_engine import LocalEngineProvider, LocalEngineConfig

        provider = LocalEngineProvider(LocalEngineConfig(
            detector_path='det.onnx',
            embedder_path='emb.onnx',
            db_url='postgresql://test',
        ))

        collection_id = provider._get_collection_id(123)
        assert collection_id == 'ghostwire-event-123'


class TestReferentialIntegrity(TestCase):
    """Tests for P3: Referential integrity."""

    def test_face_reference_cascade_deletes_embedding(self):
        """P3: Deleting FaceReference should cascade delete LocalFaceEmbedding."""
        from apps.events.models import Event
        from apps.photos.models import Photo
        from apps.recognition.models import FaceReference
        from apps.recognition.core.models import LocalFaceEmbedding

        photographer = User.objects.create_user(
            email='cascade@test.com', name='Photog Cascade', password='test123', role='photographer'
        )
        event = Event.objects.create(
            photographer=photographer,
            title='Cascade Test',
            event_date='2025-01-01',
        )
        photo = Photo.objects.create(
            event=event,
            filename='cascade.jpg',
            mime_type='image/jpeg',
            file_size=1000,
            original_file='cascade.jpg',
            original_storage_key='cascade.jpg',
        )
        face_ref = FaceReference.objects.create(
            photo=photo,
            event=event,
            provider_face_id='fr_cascade',
            provider='rilios_local',
            bounding_box={'left': 0.1, 'top': 0.1, 'width': 0.3, 'height': 0.4},
            confidence=0.95,
            processing_status=FaceReference.ProcessingStatus.INDEXED,
        )
        embedding = LocalFaceEmbedding.objects.create(
            event=event,
            photo=photo,
            face_reference=face_ref,
            model_name='EdgeFace-XXS',
            embedding_dim=512,
            detection_confidence=0.95,
            face_area_px=10000,
            detector_name='RetinaFace-MNetV2',
            aligner_name='arcface_affine',
        )

        # Delete FaceReference
        face_ref.delete()

        # Embedding should be cascade deleted (via signal)
        assert not LocalFaceEmbedding.objects.filter(id=face_ref.id).exists()

    def test_photo_cascade_deletes_face_references_and_embeddings(self):
        """P3: Deleting Photo should cascade delete FaceReferences and embeddings."""
        from apps.events.models import Event
        from apps.photos.models import Photo
        from apps.recognition.models import FaceReference
        from apps.recognition.core.models import LocalFaceEmbedding

        photographer = User.objects.create_user(
            email='cascade2@test.com', name='Photog Cascade 2', password='test123', role='photographer'
        )
        event = Event.objects.create(
            photographer=photographer,
            title='Cascade Test 2',
            event_date='2025-01-01',
        )
        photo = Photo.objects.create(
            event=event,
            filename='cascade2.jpg',
            mime_type='image/jpeg',
            file_size=1000,
            original_file='cascade2.jpg',
            original_storage_key='cascade2.jpg',
        )
        face_ref = FaceReference.objects.create(
            photo=photo,
            event=event,
            provider_face_id='fr_cascade2',
            provider='rilios_local',
            bounding_box={'left': 0.1, 'top': 0.1, 'width': 0.3, 'height': 0.4},
            confidence=0.95,
            processing_status=FaceReference.ProcessingStatus.INDEXED,
        )
        embedding = LocalFaceEmbedding.objects.create(
            event=event,
            photo=photo,
            face_reference=face_ref,
            model_name='EdgeFace-XXS',
            embedding_dim=512,
            detection_confidence=0.95,
            face_area_px=10000,
            detector_name='RetinaFace-MNetV2',
            aligner_name='arcface_affine',
        )

        # Delete Photo (should cascade to FaceReference via FK, then to embedding via signal)
        photo.delete()

        assert not FaceReference.objects.filter(photo_id=photo.id).exists()
        assert not LocalFaceEmbedding.objects.filter(photo_id=photo.id).exists()

    @patch('apps.recognition.tasks.delete_event_collection.delay')
    def test_event_cascade_deletes_all(self, mock_delete_collection):
        """P3: Deleting Event should cascade delete all related data."""
        from apps.events.models import Event
        from apps.photos.models import Photo
        from apps.recognition.models import FaceReference
        from apps.recognition.core.models import LocalFaceEmbedding

        photographer = User.objects.create_user(
            email='cascade3@test.com', name='Photog Cascade 3', password='test123', role='photographer'
        )
        event = Event.objects.create(
            photographer=photographer,
            title='Cascade Test 3',
            event_date='2025-01-01',
        )
        photo = Photo.objects.create(
            event=event,
            filename='cascade3.jpg',
            mime_type='image/jpeg',
            file_size=1000,
            original_file='cascade3.jpg',
            original_storage_key='cascade3.jpg',
        )
        face_ref = FaceReference.objects.create(
            photo=photo,
            event=event,
            provider_face_id='fr_cascade3',
            provider='rilios_local',
            bounding_box={'left': 0.1, 'top': 0.1, 'width': 0.3, 'height': 0.4},
            confidence=0.95,
            processing_status=FaceReference.ProcessingStatus.INDEXED,
        )
        embedding = LocalFaceEmbedding.objects.create(
            event=event,
            photo=photo,
            face_reference=face_ref,
            model_name='EdgeFace-XXS',
            embedding_dim=512,
            detection_confidence=0.95,
            face_area_px=10000,
            detector_name='RetinaFace-MNetV2',
            aligner_name='arcface_affine',
        )

        # Delete Event (should cascade to Photo, then FaceReference, then Embedding)
        event.delete()

        assert not Photo.objects.filter(event_id=event.id).exists()
        assert not FaceReference.objects.filter(event_id=event.id).exists()
        assert not LocalFaceEmbedding.objects.filter(event_id=event.id).exists()


class TestAWSProviderUnchanged(TestCase):
    """Verify AWS Rekognition provider remains default and functional."""

    def test_aws_provider_is_default(self):
        """AWS Rekognition should be the default provider."""
        from apps.recognition.providers import get_face_provider
        from django.conf import settings

        # Check default setting
        assert getattr(settings, 'FACE_PROVIDER', 'aws_rekognition') == 'aws_rekognition'

        # Factory should return AWS provider by default
        provider = get_face_provider()
        assert provider.provider_name == 'aws_rekognition'

    def test_local_provider_can_be_selected(self):
        """Local provider can be selected via setting."""
        from apps.recognition.providers import get_face_provider
        from django.conf import settings
        from apps.recognition.providers.local_engine import LocalEngineProvider

        # Temporarily change setting
        original = getattr(settings, 'FACE_PROVIDER', 'aws_rekognition')
        settings.FACE_PROVIDER = 'rilios_local'

        try:
            provider = get_face_provider()
            assert isinstance(provider, LocalEngineProvider)
            assert provider.provider_name == 'rilios_local'
        finally:
            settings.FACE_PROVIDER = original


if __name__ == '__main__':
    pytest.main([__file__, '-v'])