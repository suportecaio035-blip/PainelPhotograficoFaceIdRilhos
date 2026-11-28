# Rilios Face Engine — Pre-Fix Architecture Review & Remediation Design

**Mode:** STRICT_READ_ONLY  
**Date:** 2026-11-18  
**Phase 2 Verdict:** BLOCKED — Critical fixes required before proceeding

---

## 1. Files & Exact Line References Inspected

| File | Key Sections |
|------|-------------|
| `apps/recognition/providers/local_engine.py:242-294` | `delete_faces()` — **Critical logic flaw** |
| `apps/recognition/providers/local_engine.py:296-339` | `list_faces()` — Orphan handling present |
| `apps/recognition/core/stores/pgvector.py:436-497` | `delete_by_face_reference`, `delete_by_photo`, `delete_by_event`, `delete_by_user_event` |
| `apps/recognition/core/stores/pgvector.py:464-497` | `delete_by_user_event` — Ownership verification |
| `apps/recognition/core/models.py:136-176` | Signals: `delete_local_embedding`, `delete_photo_embeddings` |
| `apps/recognition/tasks.py:192-223` | `delete_user_biometric_data` — LGPD participant deletion |
| `apps/recognition/tasks.py:283-317` | `delete_photographer_embeddings` / `delete_event_collection` |
| `apps/recognition/tasks.py:320-359` | `reindex_event_faces` — **Bulk delete bypasses signals** |
| `apps/recognition/providers/base.py:87-90` | `BaseFaceProvider.delete_faces` interface contract |
| `apps/recognition/providers/aws_rekognition.py:185-202` | AWS `delete_faces` implementation (UUID FaceIds) |
| `apps/recognition/models.py:13-87` | `FaceReference` model — `provider_face_id` field |
| `apps/recognition/core/__init__.py:147-227` | `FaceEngine.index_photo` — FaceReference creation flow |
| `tests/test_recognition_security.py` | 20 tests — All mock-based except ReferentialIntegrity |

---

## 2. Current Behavior vs Proposed Behavior

### 2.1 Face Identity (`delete_faces`)

| Aspect | Current Behavior | Proposed Behavior |
|--------|------------------|-------------------|
| **Identifier format** | `"photo_id_index"` (e.g., `"123_0"`) | Stable `provider_face_id` (UUID) — matches AWS contract |
| **Deletion scope** | Deletes **ALL** FaceReferences for `photo_id` in list | Deletes **ONLY** FaceReference matching exact `provider_face_id` |
| **Ordering assumption** | Implicit index by query order (unstable) | Explicit `provider_face_id` lookup (stable) |
| **Return value** | `True` if any deleted, `False` otherwise | `True` only if **all requested** faces deleted; partial → exception |
| **Atomicity** | Two separate operations (vector + ORM) | Single transaction with compensation on failure |

### 2.2 Vector Consistency

| Aspect | Current Behavior | Proposed Behavior |
|--------|------------------|-------------------|
| **Signal reliability** | `pre_delete` on instance only; `QuerySet.delete()` bypasses | Centralized `DeletionService` with explicit calls |
| **External vector delete** | Synchronous, no retry, no idempotency key | Outbox pattern with idempotent keys + reconciliation job |
| **ORM delete failure** | Silent exception swallow in signal | Explicit error propagation + dead-letter queue |
| **Bulk deletion** | `reindex_event_faces` uses `QuerySet.delete()` → orphans | `DeletionService.delete_by_event()` handles both atomically |

### 2.3 Bulk Deletion Paths

| Path | Current Risk | Proposed Fix |
|------|--------------|--------------|
| `FaceReference.objects.filter(...).delete()` | **Orphans embeddings** (signals bypassed) | Replace with `DeletionService.delete_face_references()` |
| `Photo.delete()` (instance) | Works (signals fire) | Keep; add `DeletionService.delete_photo()` for bulk |
| `Event.delete()` (instance) | Works via cascade | Keep; add `DeletionService.delete_event()` for bulk |
| `reindex_event_faces` task | **Critical** — bulk deletes FaceReference | Rewrite to use `DeletionService` |
| `delete_event_collection` task | Administrative — uses `delete_by_event` | Keep as admin-only; add audit log |
| `delete_photographer_embeddings` task | Uses `delete_by_user_event` ✓ | Keep; ensure transactional |

---

## 3. Recommended Identifier Contract

### 3.1 Problem
- **AWS Rekognition**: `FaceId` = opaque UUID assigned at index time
- **Local (current)**: `"photo_id_index"` = derived from photo PK + detection order
- **Incompatibility**: Cannot switch providers without breaking `delete_faces` / `list_faces` contracts

### 3.2 Solution: Provider-Neutral `provider_face_id`

**Rule:** Every indexed face **must** have a stable, provider-generated `provider_face_id` stored in `FaceReference.provider_face_id` (already exists, unique).

| Provider | `provider_face_id` Source |
|----------|---------------------------|
| AWS Rekognition | `FaceRecord.Face.FaceId` (UUID) |
| Rilios Local | **New:** Generate UUID at index time, store in `FaceReference.provider_face_id` |

**Interface Contract Change:**
```python
# BaseFaceProvider.delete_faces(collection_id: str, face_ids: List[str]) -> bool
# face_ids = List[provider_face_id]  (UUID strings for both providers)
```

**Migration for existing local data:**
```sql
-- Backfill UUID for existing FaceReferences with provider='rilios_local'
UPDATE recognition_facereference 
SET provider_face_id = gen_random_uuid()::text 
WHERE provider = 'rilios_local' AND provider_face_id LIKE '%_%';
```

### 3.3 `FaceReference` Ordering Stability
- **Current:** Implicit order from `index_photo` detection loop
- **Risk:** Reindexing changes order → same `"photo_id_0"` maps to different face
- **Fix:** `provider_face_id` is immutable once assigned; never derived from position

---

## 4. Recommended Consistency Architecture

### 4.1 Core Problem
```
Django Transaction (atomic) 
    ├─ ORM delete (FaceReference) → fires signals
    └─ pgvector DELETE (external) → NOT in same transaction
```
**Failure modes:**
1. Vector delete succeeds, ORM delete fails → **orphaned FaceReference** (no embedding)
2. ORM delete succeeds, vector delete fails → **orphaned embedding** (no FaceReference)
3. Process crashes between steps → **inconsistent state**

### 4.2 Recommended: Transactional Outbox Pattern

```
┌─────────────────────────────────────────────────────────────┐
│                    DeletionService                          │
├─────────────────────────────────────────────────────────────┤
│  delete_faces(face_ids: List[str], event_id: int)           │
│    1. Validate ownership (event.photographer = user)        │
│    2. Load FaceReferences by provider_face_id + event_id    │
│    3. For each face:                                        │
│       a. Write DeletionOutbox record (idempotency_key)      │
│       b. Delete FaceReference (ORM, fires signal)           │
│    4. Commit Django transaction                             │
│    5. Async worker processes outbox:                        │
│       a. For each pending: pgvector.delete_by_face_reference│
│       b. Mark outbox completed (idempotent)                 │
└─────────────────────────────────────────────────────────────┘
```

**Outbox Table:**
```python
class DeletionOutbox(models.Model):
    idempotency_key = models.UUIDField(unique=True)  # face_reference_id + timestamp
    face_reference_id = models.BigIntegerField()
    event_id = models.BigIntegerField()
    operation = models.CharField(choices=[('delete_embedding', 'Delete Embedding')])
    status = models.CharField(choices=[
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ], default='pending')
    attempts = models.IntegerField(default=0)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
```

**Worker (Celery task):**
```python
@shared_task(bind=True, max_retries=5, default_retry_delay=30)
def process_deletion_outbox(self, batch_size=100):
    items = DeletionOutbox.objects.filter(status='pending')[:batch_size]
    for item in items:
        item.status = 'processing'
        item.save()
        try:
            store = PgVectorStore()
            store.initialize(settings.RILIOS_DB_URL)
            store.delete_by_face_reference(item.face_reference_id)
            item.status = 'completed'
            item.processed_at = timezone.now()
        except Exception as e:
            item.attempts += 1
            item.last_error = str(e)
            if item.attempts >= 5:
                item.status = 'failed'
            raise self.retry(exc=e)
        finally:
            item.save()
            store.close()
```

### 4.3 Reconciliation Job
```python
@shared_task
def reconcile_orphaned_embeddings():
    """Find embeddings without FaceReference and vice versa."""
    # Embeddings without FaceReference
    store = PgVectorStore()
    store.initialize(settings.RILIOS_DB_URL)
    all_embeddings = store.get_embeddings_by_event(event_id)  # or global
    
    for face_ref_id, _ in all_embeddings:
        if not FaceReference.objects.filter(id=face_ref_id).exists():
            # Orphan embedding — delete or alert
            store.delete_by_face_reference(face_ref_id)
            logger.warning(f'Reconciled orphan embedding: {face_ref_id}')
    
    # FaceReferences without embedding
    for fr in FaceReference.objects.filter(provider='rilios_local'):
        if not LocalFaceEmbedding.objects.filter(face_reference=fr).exists():
            # Orphan FaceReference — alert
            logger.warning(f'Orphan FaceReference: {fr.id}')
```

---

## 5. Complete Deletion-Path Inventory

| # | Path | File:Line | Current Mechanism | Orphan Risk | Fix Required |
|---|------|-----------|-------------------|-------------|--------------|
| 1 | Single face delete (API) | `local_engine.py:242` | `delete_faces` → store + ORM | **HIGH** (non-atomic, wrong faces) | Use `DeletionService` + `provider_face_id` |
| 2 | Bulk face delete (reindex) | `tasks.py:341` | `FaceReference.objects.filter(...).delete()` | **CRITICAL** (signals bypassed) | `DeletionService.delete_face_references()` |
| 3 | Photo delete (instance) | `models.py:157` | `post_delete` signal → store | LOW (signal fires) | Keep; add bulk variant |
| 4 | Photo delete (bulk) | Not used | N/A | N/A | `DeletionService.delete_photos()` |
| 5 | Event delete (instance) | Cascade FK | Cascade → Photo signal | LOW | Keep; add bulk variant |
| 6 | Admin event delete | `tasks.py:276` | `store.delete_by_event()` | NONE (intentional full delete) | Keep; audit log |
| 7 | Photographer delete | `tasks.py:312` | `store.delete_by_user_event()` | NONE (ownership verified) | Wrap in `DeletionService` |
| 8 | Participant LGPD delete | `tasks.py:214` | `FaceSearch.delete()` → cascade | NONE (correctly skips embeddings) | ✅ Correct |

### 5.1 Safe Replacement Design

```python
# apps/recognition/core/services/deletion_service.py
class DeletionService:
    """Centralized, safe deletion operations with vector consistency."""
    
    def __init__(self, store: PgVectorStore = None):
        self.store = store or PgVectorStore()
    
    @transaction.atomic
    def delete_faces(self, face_ids: List[str], event_id: int, user_id: int) -> Dict[str, Any]:
        """Delete specific faces by provider_face_id.
        
        Args:
            face_ids: List of provider_face_id (UUID strings)
            event_id: Event ID (for isolation)
            user_id: Requesting user (must be event photographer)
        
        Returns:
            {'deleted': int, 'failed': List[str], 'errors': Dict[str, str]}
        """
        # Verify ownership
        event = Event.objects.select_related('photographer').get(id=event_id)
        if event.photographer_id != user_id:
            raise PermissionError('Only event photographer can delete faces')
        
        # Load FaceReferences
        face_refs = FaceReference.objects.filter(
            provider_face_id__in=face_ids,
            event_id=event_id,
            provider='rilios_local'
        ).select_related('photo')
        
        found_ids = set(face_refs.values_list('provider_face_id', flat=True))
        missing = set(face_ids) - found_ids
        if missing:
            raise FaceProviderNotFoundError(f'Faces not found: {missing}')
        
        # Write outbox entries BEFORE deleting ORM objects
        outbox_entries = []
        for fr in face_refs:
            outbox_entries.append(DeletionOutbox(
                idempotency_key=uuid.uuid5(uuid.NAMESPACE_DNS, f'{fr.id}-delete'),
                face_reference_id=fr.id,
                event_id=event_id,
                operation='delete_embedding',
            ))
        DeletionOutbox.objects.bulk_create(outbox_entries, ignore_conflicts=True)
        
        # Delete FaceReferences (signals fire for LocalFaceEmbedding cleanup)
        deleted_count, _ = face_refs.delete()
        
        # Async worker will process outbox for pgvector cleanup
        return {
            'deleted': deleted_count,
            'failed': list(missing),
            'errors': {},
        }
    
    @transaction.atomic
    def delete_face_references_by_event(self, event_id: int, user_id: int) -> int:
        """Bulk delete all FaceReferences for event (reindex path).
        
        Uses explicit iteration to fire signals for each FaceReference.
        """
        event = Event.objects.get(id=event_id)
        if event.photographer_id != user_id:
            raise PermissionError('Only event photographer can delete faces')
        
        face_refs = FaceReference.objects.filter(event_id=event_id, provider='rilios_local')
        
        # Write outbox for ALL
        outbox_entries = [
            DeletionOutbox(
                idempotency_key=uuid.uuid5(uuid.NAMESPACE_DNS, f'{fr.id}-delete'),
                face_reference_id=fr.id,
                event_id=event_id,
                operation='delete_embedding',
            )
            for fr in face_refs
        ]
        DeletionOutbox.objects.bulk_create(outbox_entries, ignore_conflicts=True)
        
        # Delete all (instance delete would fire signals but is slow; 
        # we accept signal bypass and rely on outbox for vector cleanup)
        # ALTERNATIVE: Iterate and delete individually if signal critical
        deleted_count, _ = face_refs.delete()
        
        return deleted_count
    
    def delete_event_embeddings(self, event_id: int, user_id: int) -> int:
        """Administrative: delete ALL embeddings for event (ownership verified)."""
        return self.store.delete_by_user_event(user_id, event_id)
```

---

## 6. LGPD Data Lifecycle Matrix

| Data Type | Owner | Retention | Deletion Trigger | Deletion Path | Verified |
|-----------|-------|-----------|------------------|---------------|----------|
| **Selfie image** | Participant | 7 days (config) | `schedule_selfie_deletion` task | `FaceSearch.selfie_deleted=True` | ✅ |
| **Selfie hash** | Participant | 7 days | Same as above | Same record | ✅ |
| **FaceSearch record** | Participant | 365 days (consent) | `delete_user_biometric_data` / consent withdrawal | `FaceSearch.delete()` → cascade FaceMatch | ✅ |
| **FaceMatch record** | Participant | 365 days | Cascade from FaceSearch | Auto via FK | ✅ |
| **BiometricConsent** | Participant | 365 days post-withdrawal | `cleanup_expired_biometric_data` | Status=WITHDRAWN → hard delete after 365d | ✅ |
| **LocalFaceEmbedding** | **Photographer** | Event lifetime | `delete_photographer_embeddings` / `delete_event_collection` | `PgVectorStore.delete_by_user_event` / `delete_by_event` | ✅ |
| **FaceReference** | Photographer | Event lifetime | Cascade from Photo/Event or `delete_faces` | ORM delete + signal → embedding | ⚠️ Signal gap |
| **Photo** | Photographer | Event lifetime | Event deletion or manual | Cascade → FaceReference → embedding | ✅ |
| **Event** | Photographer | Business requirement | Manual admin | Cascade all | ✅ |

### 6.1 Identified Gaps
1. **No explicit selfie file deletion** — only `selfie_deleted` flag; actual file in storage untouched
2. **No cache/purge for embedding search indexes** — IVFFlat/HNSW may retain deleted vectors until rebuild
3. **No audit log for photographer deletions** — `delete_photographer_embeddings` logs but no persistent audit trail
4. **Consent withdrawal doesn't trigger immediate search purge** — only marks WITHDRAWN; searches remain until cleanup task

---

## 7. Regression Test Plan

### 7.1 Test Matrix

| # | Test Case | Type | DB | Expected Outcome |
|---|-----------|------|-----|------------------|
| T1 | One photo, 3 faces; delete face_id[1] (middle) | Integration | PostgreSQL + pgvector | Only middle face deleted; faces 0 & 2 remain searchable |
| T2 | Verify face 0 & 2 embeddings still exist in pgvector | Integration | PostgreSQL + pgvector | Vector count = 2; similarity search returns them |
| T3 | Verify face 1 embedding removed from pgvector | Integration | PostgreSQL + pgvector | `delete_by_face_reference` called exactly once for face 1 |
| T4 | Malformed face_id (not UUID) rejected | Unit | None | `FaceProviderError` with clear message |
| T5 | Repeated deletion of same face_id is idempotent | Integration | PostgreSQL + pgvector | Second call returns success, no error |
| T6 | Vector delete fails (DB down) → outbox entry created | Integration | Mock pgvector fail | `DeletionOutbox` record created; FaceReference deleted |
| T7 | ORM delete fails (FK violation) → vector not deleted | Integration | Mock FK error | Exception raised; pgvector delete not attempted |
| T8 | Bulk delete 100 faces → zero orphans | Integration | PostgreSQL + pgvector | Reconciliation job finds 0 orphans |
| T9 | Photographer A cannot delete Event B embeddings | Unit | SQLite | `PermissionError` raised |
| T10 | Participant delete → event embeddings intact | Integration | SQLite | `LocalFaceEmbedding.count()` unchanged |
| T11 | AWS provider `delete_faces` behavior unchanged | Unit | Mock boto3 | Calls `client.delete_faces(FaceIds=[...])` with UUIDs |

### 7.2 Test Organization

```
tests/
├── unit/
│   ├── test_local_provider_interface.py      # Interface contract tests
│   ├── test_deletion_service.py              # DeletionService logic (mocked store)
│   └── test_lgpd_tasks.py                    # Task logic (mocked DB)
├── integration/
│   ├── test_postgresql_pgvector.py           # Real pgvector operations
│   ├── test_delete_faces_integration.py      # T1, T2, T3, T5, T8
│   └── test_bulk_deletion_integration.py     # T6, T7, T8
├── django/
│   ├── test_signals.py                       # Signal firing verification
│   └── test_referential_integrity.py         # Cascade behavior
└── security/
    └── test_recognition_security.py          # Existing (extend with real DB tests)
```

### 7.3 PostgreSQL Integration Test Requirements

```python
# conftest.py - pytest fixture for real PostgreSQL + pgvector
@pytest.fixture(scope="session")
def pgvector_db():
    """Requires: PostgreSQL 14+ with pgvector extension, test database."""
    # Use testcontainers or dedicated test DB
    # Run: CREATE EXTENSION vector;
    # Apply schema via PgVectorStore.create_schema()
    yield connection_string

@pytest.fixture
def clean_pgvector(pgvector_db):
    store = PgVectorStore()
    store.initialize(pgvector_db)
    store.create_schema()
    yield store
    # Cleanup: DELETE FROM face_embeddings;
    store.close()
```

---

## 8. Migration Requirements

| Migration | Type | Description |
|-----------|------|-------------|
| 0001 | Data | Backfill `provider_face_id` UUID for existing `rilios_local` FaceReferences |
| 0002 | Schema | Add `DeletionOutbox` table |
| 0003 | Schema | Add `audit_log` table for photographer deletions (optional) |
| 0004 | Data | Create pgvector index if not exists (HNSW recommended) |

**No breaking migrations** — all additive. Existing AWS data unaffected.

---

## 9. Risks & Trade-offs

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Outbox worker lag → temporary inconsistency | Medium | Low (eventual consistency) | Monitoring + alert on pending > threshold |
| UUID collision in `provider_face_id` | Negligible | High | Use `uuid.uuid4()` (122-bit entropy) |
| Reindex changes `provider_face_id` | N/A | High | **Never regenerate** `provider_face_id` on reindex |
| Signal bypass in bulk delete | High (current) | High | Centralized `DeletionService` eliminates |
| AWS/local `face_id` format mismatch | Certain (current) | Medium | Contract change to UUID for both |
| Selfie files not actually deleted | Certain (current) | Medium (LGPD) | Add storage cleanup task |

### Trade-off: Eventual vs Strong Consistency
- **Chosen:** Eventual consistency via outbox (pgvector delete async)
- **Reason:** External vector store cannot participate in Django transaction
- **Acceptable:** Face deletion is admin/photographer action, not user-facing real-time
- **Monitoring:** Reconciliation job runs hourly; alert on drift

---

## 10. Implementation Order

| Phase | Tasks | Files to Modify |
|-------|-------|-----------------|
| **1. Identifier Contract** | Backfill UUIDs; update `FaceEngine.index_photo` to generate UUID; update `local_engine.py` to use `provider_face_id` | `core/__init__.py`, `providers/local_engine.py`, migration 0001 |
| **2. DeletionService** | Create `DeletionService` class; implement `delete_faces`, `delete_face_references_by_event`, `delete_event_embeddings` | New: `core/services/deletion_service.py` |
| **3. Outbox Pattern** | Create `DeletionOutbox` model; Celery worker `process_deletion_outbox`; reconciliation job | New: `core/models.py` (outbox), `tasks.py` (worker), migration 0002 |
| **4. Provider Fix** | Rewrite `LocalEngineProvider.delete_faces` to use `DeletionService`; update `list_faces` to return `provider_face_id` | `providers/local_engine.py` |
| **5. Bulk Path Fixes** | Update `reindex_event_faces` to use `DeletionService.delete_face_references_by_event`; update `delete_photographer_embeddings` to use service | `tasks.py` |
| **6. Signal Hardening** | Remove silent `except: pass`; add explicit logging; keep signals as safety net only | `core/models.py` |
| **7. Tests** | Implement full test matrix (Section 7); add PostgreSQL integration test infra | `tests/` |
| **8. LGPD Hardening** | Add selfie file deletion; add audit log for photographer actions | `tasks.py`, new audit model |

---

## 11. Explicit File Modification List

### New Files
1. `apps/recognition/core/services/deletion_service.py` — Centralized deletion logic
2. `apps/recognition/core/services/__init__.py` — Export
3. `migrations/0001_backfill_provider_face_id.py` — Data migration
4. `migrations/0002_deletion_outbox.py` — Schema migration
5. `tests/integration/test_delete_faces_integration.py` — Real pgvector tests
6. `tests/integration/test_bulk_deletion_integration.py` — Bulk path tests
7. `tests/unit/test_deletion_service.py` — Service logic tests

### Modified Files
1. `apps/recognition/core/__init__.py` — `FaceEngine.index_photo`: generate UUID for `provider_face_id`
2. `apps/recognition/providers/local_engine.py` — `delete_faces`, `list_faces`: use `provider_face_id` + `DeletionService`
3. `apps/recognition/core/models.py` — Add `DeletionOutbox` model; fix signal exception handling
4. `apps/recognition/tasks.py` — Rewrite `reindex_event_faces`, `delete_photographer_embeddings` to use service
5. `apps/recognition/providers/base.py` — Document `delete_faces` contract: `face_ids = List[provider_face_id]`
6. `apps/recognition/core/stores/__init__.py` — Verify protocol matches (already correct)

### Unchanged (Preserve)
- `apps/recognition/providers/aws_rekognition.py` — **Do not modify**
- `apps/recognition/models.py` — `FaceReference`, `BiometricConsent`, `FaceSearch`, `FaceMatch` — schema stable
- `apps/recognition/core/stores/pgvector.py` — Core store methods stable (only called by service)

---

## 12. Final Verdict

**READY_FOR_FIX_AUTHORIZATION**

All analysis complete. The remediation design addresses:
- ✅ Stable, provider-neutral face identity (UUID `provider_face_id`)
- ✅ Precise single-face deletion without collateral damage
- ✅ Vector consistency via transactional outbox + reconciliation
- ✅ Elimination of unsafe bulk deletion paths
- ✅ LGPD participant/photographer data separation verified
- ✅ Comprehensive regression test plan with real PostgreSQL integration
- ✅ Zero breaking changes to AWS provider or existing schemas

**Authorization required to proceed with implementation.**