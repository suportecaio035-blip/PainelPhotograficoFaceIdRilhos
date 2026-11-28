"""
Rilios Face Engine - Vector Store Protocol
===========================================
Abstract base classes for embedding storage and similarity search.
Supports PostgreSQL + pgvector as primary backend.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional
import numpy as np

from ..types import FaceEmbedding, SearchResult

__all__ = ['BaseVectorStore', 'VectorStoreConfig', 'VectorStoreStats']


def _default_index_params() -> dict:
    """Default factory for index parameters."""
    return {}


@dataclass(frozen=True)
class VectorStoreConfig:
    """Configuration for vector store.

    Attributes:
        embedding_dim: Embedding dimension (512 for EdgeFace).
        index_type: pgvector index type ('ivfflat', 'hnsw', 'flat').
        index_params: Index-specific parameters (e.g., {'lists': 100} for IVFFlat).
        similarity_metric: 'cosine', 'inner_product', or 'l2'.
    """
    embedding_dim: int = 512
    index_type: str = 'ivfflat'
    index_params: dict = field(default_factory=_default_index_params)
    similarity_metric: str = 'cosine'

    def __post_init__(self):
        if self.similarity_metric not in ('cosine', 'inner_product', 'l2'):
            raise ValueError(f'Invalid metric: {self.similarity_metric}')
        if self.embedding_dim <= 0:
            raise ValueError(f'embedding_dim must be positive, got {self.embedding_dim}')


@dataclass(frozen=True)
class VectorStoreStats:
    """Statistics about the vector store.

    Attributes:
        total_vectors: Total number of stored embeddings.
        index_size_bytes: Approximate index size in bytes.
        events_count: Number of events with indexed faces.
        last_updated: Timestamp of last update.
    """
    total_vectors: int
    index_size_bytes: int
    events_count: int
    last_updated: Optional[str] = None


class BaseVectorStore(ABC):
    """Abstract base class for vector stores.

    Provides CRUD operations for face embeddings with similarity search.
    The primary implementation uses PostgreSQL + pgvector for production
    deployments, with FAISS as an optional in-memory cache layer.
    """

    def __init__(self, config: Optional[VectorStoreConfig] = None):
        self.config = config or VectorStoreConfig()
        self._initialized = False

    @property
    @abstractmethod
    def backend_name(self) -> str:
        """Backend identifier (e.g., 'pgvector', 'faiss')."""
        pass

    @abstractmethod
    def initialize(self, connection_string: str, **kwargs) -> None:
        """Initialize the vector store connection.

        Args:
            connection_string: Database connection string.
            **kwargs: Backend-specific options.

        Raises:
            RuntimeError: If connection fails or schema doesn't exist.
        """
        pass

    @abstractmethod
    def create_schema(self) -> None:
        """Create database schema (tables, indexes, functions).

        Idempotent - safe to call multiple times.
        """
        pass

    @abstractmethod
    def add_embedding(
        self,
        event_id: int,
        photo_id: int,
        face_reference_id: int,
        embedding: FaceEmbedding,
        metadata: dict,
    ) -> int:
        """Add a face embedding to the store.

        Args:
            event_id: Event database ID (for isolation).
            photo_id: Photo database ID.
            face_reference_id: FaceReference database ID.
            embedding: FaceEmbedding to store.
            metadata: Additional metadata (bbox, confidence, quality, etc.).

        Returns:
            Row ID of the inserted embedding.

        Raises:
            RuntimeError: If insertion fails.
            ValueError: If embedding dimension mismatch.
        """
        pass

    @abstractmethod
    def add_embeddings_batch(
        self,
        embeddings_data: list[dict],
    ) -> list[int]:
        """Add multiple embeddings in a batch.

        Args:
            embeddings_data: List of dicts with keys:
                event_id, photo_id, face_reference_id, embedding, metadata

        Returns:
            List of inserted row IDs.
        """
        pass

    @abstractmethod
    def search(
        self,
        query_embedding: FaceEmbedding,
        event_id: int,
        threshold: float = 0.4,
        limit: int = 50,
    ) -> list[SearchResult]:
        """Search for similar faces within an event.

        Args:
            query_embedding: Query face embedding.
            event_id: Event ID to search within (isolation).
            threshold: Minimum cosine similarity [0, 1].
            limit: Maximum results to return.

        Returns:
            List of SearchResult sorted by similarity (descending).
        """
        pass

    @abstractmethod
    def search_global(
        self,
        query_embedding: FaceEmbedding,
        threshold: float = 0.4,
        limit: int = 50,
        event_ids: Optional[list[int]] = None,
    ) -> list[SearchResult]:
        """Search across multiple events (or all if event_ids=None).

        Args:
            query_embedding: Query face embedding.
            threshold: Minimum cosine similarity [0, 1].
            limit: Maximum results to return.
            event_ids: Optional list of event IDs to restrict search.

        Returns:
            List of SearchResult sorted by similarity (descending).
        """
        pass

    @abstractmethod
    def delete_by_face_reference(self, face_reference_id: int) -> int:
        """Delete embeddings by FaceReference ID.

        Returns:
            Number of deleted rows.
        """
        pass

    @abstractmethod
    def delete_by_photo(self, photo_id: int) -> int:
        """Delete all embeddings for a photo.

        Returns:
            Number of deleted rows.
        """
        pass

    @abstractmethod
    def delete_by_event(self, event_id: int) -> int:
        """Delete all embeddings for an event (administrative operation).

        WARNING: This deletes ALL embeddings for the event.
        Use delete_by_user_event for user-scoped deletions.

        Returns:
            Number of deleted rows.
        """
        pass

    @abstractmethod
    def delete_by_user_event(self, user_id: int, event_id: int) -> int:
        """Delete embeddings for a specific user within an event.

        Ownership must be verified (e.g., Event.photographer = user_id).
        Only the event owner/photographer can delete their event's embeddings.

        Args:
            user_id: User ID (must be the event owner/photographer)
            event_id: Event ID

        Returns:
            Number of deleted embeddings

        Raises:
            PermissionError: If user doesn't own the event
            ValueError: If event doesn't exist
        """
        pass

    @abstractmethod
    def get_embedding(self, face_reference_id: int) -> Optional[FaceEmbedding]:
        """Retrieve embedding by FaceReference ID."""
        pass

    @abstractmethod
    def get_embeddings_by_event(self, event_id: int) -> list[tuple[int, FaceEmbedding]]:
        """Get all embeddings for an event.

        Returns:
            List of (face_reference_id, embedding) tuples.
        """
        pass

    @abstractmethod
    def update_index(self) -> None:
        """Rebuild/update vector index (for IVFFlat/HNSW).

        Should be called after bulk inserts.
        """
        pass

    @abstractmethod
    def get_stats(self) -> VectorStoreStats:
        """Get store statistics."""
        pass

    @abstractmethod
    def health_check(self) -> bool:
        """Check if store is healthy and responsive."""
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    @abstractmethod
    def close(self) -> None:
        """Close connections and release resources."""
        pass

    def is_initialized(self) -> bool:
        """Check if store is initialized."""
        return self._initialized