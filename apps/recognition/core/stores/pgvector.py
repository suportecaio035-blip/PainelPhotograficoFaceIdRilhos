"""
Rilios Face Engine - PostgreSQL + pgvector Store
=================================================
Production vector store using PostgreSQL with pgvector extension.
Provides event-isolated similarity search with IVFFlat/HNSW indexes.

Requirements:
- PostgreSQL 14+
- pgvector extension (CREATE EXTENSION vector;)
- psycopg2 or psycopg3
"""
from __future__ import annotations

import json
import logging
from contextlib import contextmanager
from typing import Optional
import numpy as np

try:
    import psycopg
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
except ImportError:
    psycopg = None
    ConnectionPool = None

from . import BaseVectorStore, VectorStoreConfig, VectorStoreStats
from ..types import FaceEmbedding, SearchResult

__all__ = ['PgVectorStore']

logger = logging.getLogger(__name__)


# SQL Schema for face embeddings
SCHEMA_SQL = """
-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Face embeddings table
CREATE TABLE IF NOT EXISTS face_embeddings (
    id BIGSERIAL PRIMARY KEY,
    event_id BIGINT NOT NULL,
    photo_id BIGINT NOT NULL,
    face_reference_id BIGINT NOT NULL UNIQUE,
    embedding VECTOR(512) NOT NULL,
    model_name VARCHAR(100) NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes for event isolation and performance
CREATE INDEX IF NOT EXISTS idx_face_embeddings_event_id
    ON face_embeddings (event_id);

CREATE INDEX IF NOT EXISTS idx_face_embeddings_photo_id
    ON face_embeddings (photo_id);

-- Function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger for updated_at
DROP TRIGGER IF EXISTS update_face_embeddings_updated_at ON face_embeddings;
CREATE TRIGGER update_face_embeddings_updated_at
    BEFORE UPDATE ON face_embeddings
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Function for cosine similarity search within event
CREATE OR REPLACE FUNCTION search_faces_by_event(
    query_embedding VECTOR(512),
    target_event_id BIGINT,
    similarity_threshold FLOAT DEFAULT 0.4,
    result_limit INT DEFAULT 50
)
RETURNS TABLE (
    face_reference_id BIGINT,
    photo_id BIGINT,
    event_id BIGINT,
    similarity FLOAT,
    embedding VECTOR(512),
    metadata JSONB
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        fe.face_reference_id,
        fe.photo_id,
        fe.event_id,
        1 - (fe.embedding <=> query_embedding) AS similarity,
        fe.embedding,
        fe.metadata
    FROM face_embeddings fe
    WHERE fe.event_id = target_event_id
      AND 1 - (fe.embedding <=> query_embedding) > similarity_threshold
    ORDER BY fe.embedding <=> query_embedding
    LIMIT result_limit;
END;
$$ LANGUAGE plpgsql;

-- Function for global search across events
CREATE OR REPLACE FUNCTION search_faces_global(
    query_embedding VECTOR(512),
    similarity_threshold FLOAT DEFAULT 0.4,
    result_limit INT DEFAULT 50,
    event_ids BIGINT[] DEFAULT NULL
)
RETURNS TABLE (
    face_reference_id BIGINT,
    photo_id BIGINT,
    event_id BIGINT,
    similarity FLOAT,
    embedding VECTOR(512),
    metadata JSONB
) AS $$
BEGIN
    IF event_ids IS NOT NULL AND array_length(event_ids, 1) > 0 THEN
        RETURN QUERY
        SELECT
            fe.face_reference_id,
            fe.photo_id,
            fe.event_id,
            1 - (fe.embedding <=> query_embedding) AS similarity,
            fe.embedding,
            fe.metadata
        FROM face_embeddings fe
        WHERE fe.event_id = ANY(event_ids)
          AND 1 - (fe.embedding <=> query_embedding) > similarity_threshold
        ORDER BY fe.embedding <=> query_embedding
        LIMIT result_limit;
    ELSE
        RETURN QUERY
        SELECT
            fe.face_reference_id,
            fe.photo_id,
            fe.event_id,
            1 - (fe.embedding <=> query_embedding) AS similarity,
            fe.embedding,
            fe.metadata
        FROM face_embeddings fe
        WHERE 1 - (fe.embedding <=> query_embedding) > similarity_threshold
        ORDER BY fe.embedding <=> query_embedding
        LIMIT result_limit;
    END IF;
END;
$$ LANGUAGE plpgsql;
"""


class PgVectorStore(BaseVectorStore):
    """PostgreSQL + pgvector vector store for face embeddings.

    Features:
    - Event-isolated similarity search (critical for privacy)
    - IVFFlat or HNSW indexes for fast ANN search
    - Batch operations for bulk indexing
    - Automatic index management
    - Connection pooling for production use

    Schema:
    - face_embeddings table with VECTOR(512) column
    - Event/photo/face_reference foreign key relationships
    - JSONB metadata for flexible storage
    - Stored procedures for efficient similarity search
    """

    backend_name = 'pgvector'

    def __init__(self, config: Optional[VectorStoreConfig] = None):
        super().__init__(config)
        self.pool: Optional[ConnectionPool] = None
        self._conn_string: Optional[str] = None

    def initialize(self, connection_string: str, **kwargs) -> None:
        """Initialize connection pool.

        Args:
            connection_string: PostgreSQL connection string.
                Example: "postgresql://user:pass@localhost:5432/dbname"
            **kwargs: Pool options (min_size, max_size, timeout, etc.)
        """
        if psycopg is None:
            raise RuntimeError('psycopg not installed. Run: pip install "psycopg[pool]"')

        self._conn_string = connection_string

        pool_kwargs = {
            'min_size': kwargs.get('min_size', 2),
            'max_size': kwargs.get('max_size', 10),
            'timeout': kwargs.get('timeout', 30),
            'kwargs': {
                'row_factory': psycopg.rows.dict_row,
                'autocommit': True,
            }
        }

        self.pool = ConnectionPool(connection_string, **pool_kwargs)

        # Test connection
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute('SELECT 1')
                cur.fetchone()

        self._initialized = True
        logger.info('PgVectorStore initialized with connection pool')

    def create_schema(self) -> None:
        """Create database schema, tables, indexes, and functions."""
        if not self._initialized:
            raise RuntimeError('Store not initialized')

        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                # Execute schema in parts (some statements need separate execution)
                for statement in SCHEMA_SQL.strip().split(';'):
                    stmt = statement.strip()
                    if stmt:
                        try:
                            cur.execute(stmt)
                        except Exception as e:
                            logger.warning(f'Schema statement failed (may already exist): {e}')

                # Create vector index based on config
                self._create_vector_index(cur)

        logger.info('PgVectorStore schema created/verified')

    def _create_vector_index(self, cur) -> None:
        """Create or update the vector index."""
        index_type = self.config.index_type.lower()
        params = self.config.index_params

        # Drop existing index if type changed
        cur.execute("""
            SELECT indexname FROM pg_indexes
            WHERE tablename = 'face_embeddings' AND indexname = 'idx_face_embeddings_vector'
        """)
        if cur.fetchone():
            cur.execute('DROP INDEX IF EXISTS idx_face_embeddings_vector')

        if index_type == 'ivfflat':
            lists = params.get('lists', 100)
            cur.execute(f'''
                CREATE INDEX idx_face_embeddings_vector
                ON face_embeddings
                USING ivfflat (embedding vector_cosine_ops)
                WITH (lists = {lists})
            ''')
        elif index_type == 'hnsw':
            m = params.get('m', 16)
            ef_construction = params.get('ef_construction', 64)
            cur.execute(f'''
                CREATE INDEX idx_face_embeddings_vector
                ON face_embeddings
                USING hnsw (embedding vector_cosine_ops)
                WITH (m = {m}, ef_construction = {ef_construction})
            ''')
        elif index_type == 'flat':
            # No index - exact search (brute force)
            pass
        else:
            raise ValueError(f'Unknown index type: {index_type}')

        logger.info(f'Created {index_type} vector index')

    def _embedding_to_pgvector(self, embedding: FaceEmbedding) -> str:
        """Convert FaceEmbedding to pgvector string format."""
        return '[' + ','.join(f'{x:.6f}' for x in embedding.vector) + ']'

    def _pgvector_to_embedding(self, pgvector_str: str, model_name: str) -> FaceEmbedding:
        """Convert pgvector string to FaceEmbedding."""
        # pgvector returns string like '[0.1,0.2,...]'
        vec_str = pgvector_str.strip('[]')
        vector = np.array([float(x) for x in vec_str.split(',')], dtype=np.float32)
        return FaceEmbedding(vector=vector, model_name=model_name)

    @contextmanager
    def _get_cursor(self):
        """Get a database cursor from the pool."""
        if not self.pool:
            raise RuntimeError('Store not initialized')
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                yield cur

    def add_embedding(
        self,
        event_id: int,
        photo_id: int,
        face_reference_id: int,
        embedding: FaceEmbedding,
        metadata: dict,
    ) -> int:
        """Add a single face embedding."""
        if embedding.vector.shape[0] != self.config.embedding_dim:
            raise ValueError(f'Embedding dim mismatch: {embedding.vector.shape[0]} != {self.config.embedding_dim}')

        pg_vector = self._embedding_to_pgvector(embedding)
        meta_json = json.dumps(metadata)

        with self._get_cursor() as cur:
            cur.execute('''
                INSERT INTO face_embeddings
                (event_id, photo_id, face_reference_id, embedding, model_name, metadata)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (face_reference_id) DO UPDATE SET
                    embedding = EXCLUDED.embedding,
                    model_name = EXCLUDED.model_name,
                    metadata = EXCLUDED.metadata,
                    updated_at = NOW()
                RETURNING id
            ''', (event_id, photo_id, face_reference_id, pg_vector, embedding.model_name, meta_json))

            row = cur.fetchone()
            return row['id']

    def add_embeddings_batch(
        self,
        embeddings_data: list[dict],
    ) -> list[int]:
        """Add multiple embeddings in a batch."""
        if not embeddings_data:
            return []

        # Validate all embeddings
        for data in embeddings_data:
            emb = data['embedding']
            if emb.vector.shape[0] != self.config.embedding_dim:
                raise ValueError(f'Embedding dim mismatch: {emb.vector.shape[0]} != {self.config.embedding_dim}')

        values = []
        for data in embeddings_data:
            emb = data['embedding']
            pg_vector = self._embedding_to_pgvector(emb)
            meta_json = json.dumps(data.get('metadata', {}))
            values.append((
                data['event_id'],
                data['photo_id'],
                data['face_reference_id'],
                pg_vector,
                emb.model_name,
                meta_json,
            ))

        ids = []
        with self._get_cursor() as cur:
            # Use executemany for batch insert
            for v in values:
                cur.execute('''
                    INSERT INTO face_embeddings
                    (event_id, photo_id, face_reference_id, embedding, model_name, metadata)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (face_reference_id) DO UPDATE SET
                        embedding = EXCLUDED.embedding,
                        model_name = EXCLUDED.model_name,
                        metadata = EXCLUDED.metadata,
                        updated_at = NOW()
                    RETURNING id
                ''', v)
                row = cur.fetchone()
                ids.append(row['id'])

        return ids

    def search(
        self,
        query_embedding: FaceEmbedding,
        event_id: int,
        threshold: float = 0.4,
        limit: int = 50,
    ) -> list[SearchResult]:
        """Search for similar faces within an event."""
        pg_vector = self._embedding_to_pgvector(query_embedding)

        with self._get_cursor() as cur:
            cur.execute('''
                SELECT * FROM search_faces_by_event(%s, %s, %s, %s)
            ''', (pg_vector, event_id, threshold, limit))

            results = []
            for row in cur.fetchall():
                embedding = self._pgvector_to_embedding(row['embedding'], query_embedding.model_name)
                results.append(SearchResult(
                    face_reference_id=row['face_reference_id'],
                    photo_id=row['photo_id'],
                    event_id=row['event_id'],
                    similarity=row['similarity'],
                    embedding=embedding,
                    metadata=row['metadata'],
                ))

            return results

    def search_global(
        self,
        query_embedding: FaceEmbedding,
        threshold: float = 0.4,
        limit: int = 50,
        event_ids: Optional[list[int]] = None,
    ) -> list[SearchResult]:
        """Search across multiple events or all events."""
        pg_vector = self._embedding_to_pgvector(query_embedding)

        with self._get_cursor() as cur:
            if event_ids:
                cur.execute('''
                    SELECT * FROM search_faces_global(%s, %s, %s, %s)
                ''', (pg_vector, threshold, limit, event_ids))
            else:
                cur.execute('''
                    SELECT * FROM search_faces_global(%s, %s, %s, NULL)
                ''', (pg_vector, threshold, limit))

            results = []
            for row in cur.fetchall():
                embedding = self._pgvector_to_embedding(row['embedding'], query_embedding.model_name)
                results.append(SearchResult(
                    face_reference_id=row['face_reference_id'],
                    photo_id=row['photo_id'],
                    event_id=row['event_id'],
                    similarity=row['similarity'],
                    embedding=embedding,
                    metadata=row['metadata'],
                ))

            return results

    def delete_by_face_reference(self, face_reference_id: int) -> int:
        """Delete embedding by FaceReference ID."""
        with self._get_cursor() as cur:
            cur.execute('''
                DELETE FROM face_embeddings WHERE face_reference_id = %s
            ''', (face_reference_id,))
            return cur.rowcount

    def delete_by_photo(self, photo_id: int) -> int:
        """Delete all embeddings for a photo."""
        with self._get_cursor() as cur:
            cur.execute('''
                DELETE FROM face_embeddings WHERE photo_id = %s
            ''', (photo_id,))
            return cur.rowcount

    def delete_by_event(self, event_id: int) -> int:
        """Delete all embeddings for an event (administrative operation).

        WARNING: This deletes ALL embeddings for the event.
        Use delete_by_user_event for user-scoped deletions.
        """
        with self._get_cursor() as cur:
            cur.execute('''
                DELETE FROM face_embeddings WHERE event_id = %s
            ''', (event_id,))
            return cur.rowcount

    def delete_by_user_event(self, user_id: int, event_id: int) -> int:
        """Delete embeddings for a specific user within an event.

        Ownership verified through Event.photographer = user_id.
        Only the event photographer can delete their event's embeddings.

        Args:
            user_id: User ID (must be the event photographer)
            event_id: Event ID

        Returns:
            Number of deleted embeddings

        Raises:
            PermissionError: If user is not the event photographer
            ValueError: If event doesn't exist
        """
        with self._get_cursor() as cur:
            # Verify ownership: event must belong to this user (photographer)
            cur.execute('''
                SELECT 1 FROM events_event WHERE id = %s AND photographer_id = %s
            ''', (event_id, user_id))

            if not cur.fetchone():
                raise PermissionError(
                    f'User {user_id} is not the photographer of event {event_id}. '
                    'Only the event photographer can delete embeddings.'
                )

            # Delete embeddings for this event (owned by this photographer)
            cur.execute('''
                DELETE FROM face_embeddings WHERE event_id = %s
            ''', (event_id,))
            return cur.rowcount

    def get_embedding(self, face_reference_id: int) -> Optional[FaceEmbedding]:
        """Retrieve embedding by FaceReference ID."""
        with self._get_cursor() as cur:
            cur.execute('''
                SELECT embedding, model_name FROM face_embeddings
                WHERE face_reference_id = %s
            ''', (face_reference_id,))

            row = cur.fetchone()
            if row:
                return self._pgvector_to_embedding(row['embedding'], row['model_name'])
            return None

    def get_embeddings_by_event(self, event_id: int) -> list[tuple[int, FaceEmbedding]]:
        """Get all embeddings for an event."""
        with self._get_cursor() as cur:
            cur.execute('''
                SELECT face_reference_id, embedding, model_name
                FROM face_embeddings WHERE event_id = %s
            ''', (event_id,))

            results = []
            for row in cur.fetchall():
                emb = self._pgvector_to_embedding(row['embedding'], row['model_name'])
                results.append((row['face_reference_id'], emb))

            return results

    def update_index(self) -> None:
        """Rebuild vector index (for IVFFlat after bulk inserts)."""
        if self.config.index_type.lower() == 'ivfflat':
            with self._get_cursor() as cur:
                cur.execute('''
                    REINDEX INDEX idx_face_embeddings_vector
                ''')
            logger.info('IVFFlat index rebuilt')
        elif self.config.index_type.lower() == 'hnsw':
            # HNSW doesn't need rebuild, but we can analyze
            with self._get_cursor() as cur:
                cur.execute('ANALYZE face_embeddings')
            logger.info('HNSW index analyzed')

    def get_stats(self) -> VectorStoreStats:
        """Get store statistics."""
        with self._get_cursor() as cur:
            # Total vectors
            cur.execute('SELECT COUNT(*) as count FROM face_embeddings')
            total = cur.fetchone()['count']

            # Events count
            cur.execute('SELECT COUNT(DISTINCT event_id) as count FROM face_embeddings')
            events = cur.fetchone()['count']

            # Index size (approximate)
            cur.execute('''
                SELECT pg_size_pretty(pg_total_relation_size('face_embeddings')) as size
            ''')
            size_str = cur.fetchone()['size']

            # Parse size string (e.g., "12 MB" -> bytes)
            import re
            match = re.match(r'([\d.]+)\s*(\w+)', size_str)
            if match:
                val, unit = float(match.group(1)), match.group(2).upper()
                multipliers = {'B': 1, 'KB': 1024, 'MB': 1024**2, 'GB': 1024**3, 'TB': 1024**4}
                index_size = int(val * multipliers.get(unit, 1))
            else:
                index_size = 0

            # Last updated
            cur.execute('SELECT MAX(updated_at) as last FROM face_embeddings')
            last = cur.fetchone()['last']
            last_updated = last.isoformat() if last else None

            return VectorStoreStats(
                total_vectors=total,
                index_size_bytes=index_size,
                events_count=events,
                last_updated=last_updated,
            )

    def health_check(self) -> bool:
        """Check if store is healthy."""
        try:
            with self._get_cursor() as cur:
                cur.execute('SELECT 1')
                return True
        except Exception as e:
            logger.error(f'Health check failed: {e}')
            return False

    def close(self) -> None:
        """Close connection pool."""
        if self.pool:
            self.pool.close()
            self.pool = None
            self._initialized = False
            logger.info('PgVectorStore connection pool closed')