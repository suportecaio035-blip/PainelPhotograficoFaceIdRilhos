"""
Rilios Face Engine - Django Model Extensions
=============================================
Extensions to existing recognition models for local engine support.
Adds fields for local embeddings, quality metrics, and provider tracking.
"""
from __future__ import annotations

from django.db import models
from django.conf import settings
from django.utils import timezone


class LocalFaceEmbedding(models.Model):
    """Local face embedding stored in PostgreSQL + pgvector.

    This model mirrors the face_embeddings table managed by PgVectorStore
    but provides Django ORM access for admin, queries, and migrations.

    The actual vector storage and similarity search is handled by
    PgVectorStore using raw SQL for performance.
    """

    event = models.ForeignKey(
        'events.Event',
        on_delete=models.CASCADE,
        related_name='local_embeddings',
    )
    photo = models.ForeignKey(
        'photos.Photo',
        on_delete=models.CASCADE,
        related_name='local_embeddings',
    )
    face_reference = models.OneToOneField(
        'recognition.FaceReference',
        on_delete=models.CASCADE,
        related_name='local_embedding',
    )

    # Embedding metadata
    model_name = models.CharField(max_length=100)  # e.g., 'EdgeFace-XXS'
    embedding_dim = models.PositiveIntegerField(default=512)

    # Quality metrics at time of indexing
    detection_confidence = models.FloatField()
    face_area_px = models.PositiveIntegerField()
    pose_yaw = models.FloatField(null=True, blank=True)
    pose_pitch = models.FloatField(null=True, blank=True)
    pose_roll = models.FloatField(null=True, blank=True)
    quality_score = models.FloatField(null=True, blank=True)

    # Processing info
    detector_name = models.CharField(max_length=100)  # e.g., 'RetinaFace-MNetV2'
    aligner_name = models.CharField(max_length=100)   # e.g., 'arcface_affine'
    processing_time_ms = models.FloatField(null=True, blank=True)

    # Timestamps
    indexed_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'recognition_local_face_embedding'
        indexes = [
            models.Index(fields=['event', 'face_reference']),
            models.Index(fields=['photo']),
            models.Index(fields=['indexed_at']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['face_reference'],
                name='unique_face_reference_embedding'
            ),
        ]

    def __str__(self):
        return f'Embedding for FaceReference {self.face_reference_id} ({self.model_name})'


class FaceSearchQuery(models.Model):
    """Extended FaceSearch with local engine specific fields."""

    # Link to existing FaceSearch
    face_search = models.OneToOneField(
        'recognition.FaceSearch',
        on_delete=models.CASCADE,
        related_name='local_query',
    )

    # Local engine params
    detector_name = models.CharField(max_length=100, blank=True)
    embedder_name = models.CharField(max_length=100, blank=True)
    aligner_name = models.CharField(max_length=100, blank=True)

    # Search performance
    detection_time_ms = models.FloatField(null=True, blank=True)
    embedding_time_ms = models.FloatField(null=True, blank=True)
    search_time_ms = models.FloatField(null=True, blank=True)
    total_time_ms = models.FloatField(null=True, blank=True)

    # Selfie quality
    selfie_quality_score = models.FloatField(null=True, blank=True)
    selfie_pose_yaw = models.FloatField(null=True, blank=True)
    selfie_pose_pitch = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = 'recognition_face_search_query'

    def __str__(self):
        return f'Local query for FaceSearch {self.face_search_id}'


class FaceMatchLocal(models.Model):
    """Extended FaceMatch with local engine similarity details."""

    face_match = models.OneToOneField(
        'recognition.FaceMatch',
        on_delete=models.CASCADE,
        related_name='local_match',
    )

    # Local engine specifics
    cosine_similarity = models.FloatField()  # 0-1 scale (vs Rekognition 0-100)
    embedding_model = models.CharField(max_length=100)

    # Geometric verification (optional)
    geometric_verified = models.BooleanField(default=False)
    geometric_score = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = 'recognition_face_match_local'

    def __str__(self):
        return f'Local match for FaceMatch {self.face_match_id} (sim={self.cosine_similarity:.3f})'


# Signal handlers for automatic cleanup (module-level to auto-connect)
from django.db.models.signals import pre_delete, post_delete
from django.dispatch import receiver
from apps.recognition.models import FaceReference
from apps.photos.models import Photo as PhotoModel


@receiver(pre_delete, sender=FaceReference)
def delete_local_embedding(sender, instance, **kwargs):
    """Delete local embedding when FaceReference is deleted.

    This ensures referential integrity: when a FaceReference is deleted,
    its associated LocalFaceEmbedding is also deleted (CASCADE via signal).
    """
    try:
        if hasattr(instance, 'local_embedding'):
            instance.local_embedding.delete()
    except Exception:
        pass  # Already deleted or doesn't exist


@receiver(post_delete, sender=PhotoModel)
def delete_photo_embeddings(sender, instance, **kwargs):
    """Delete all embeddings for a photo when photo is deleted.

    Uses the PgVectorStore to delete by photo_id.
    This is a synchronous operation - for large batches, consider using a Celery task.
    """
    try:
        from .stores.pgvector import PgVectorStore
        from django.conf import settings

        store = PgVectorStore()
        store.initialize(getattr(settings, 'RILIOS_DB_URL', ''))
        store.delete_by_photo(instance.pk)
        store.close()
    except Exception as e:
        # Log but don't raise - photo is already being deleted
        import logging
        logger = logging.getLogger(__name__)
        logger.warning(f'Could not delete embeddings for photo {instance.pk}: {e}')