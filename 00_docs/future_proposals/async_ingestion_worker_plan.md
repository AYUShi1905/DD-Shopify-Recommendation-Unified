# Implementation Plan: Async Background Worker for Embedding & Dual-Write Ingestion

## Goal
Shift embedding generation (`GoogleGenAIEmbeddingsService`) and dual-write ingestion (`Meilisearch` + `Qdrant`) out of the synchronous FastAPI request path into a separate **`arq` + Redis** worker process, while keeping FastAPI responsive (`HTTP 202 Accepted`), minimizing Redis memory usage for free/limited hosted Redis, and supporting seamless migration to local Redis at deployment.

---

## Architecture Overview

```mermaid
sequenceDiagram
    autonumber
    participant Client as Shopify / Client
    participant API as FastAPI (/sync)
    participant Redis as Redis (arq + Sync Status)
    participant Worker as arq Worker (worker.py)
    participant GenAI as Google GenAI
    participant DBs as Meilisearch + Qdrant

    Client->>API: POST /sync/{store_id}/products (N products)
    API->>DBs: Verify store_exists(store_id)
    API->>Redis: Create sync:{store_id}:{sync_id} hash + enqueue ceil(N/50) jobs
    API-->>Client: 202 Accepted { sync_id, total_batches, total_products }

    loop Per 50-product batch (max_jobs=4)
        Worker->>Redis: Dequeue batch + MGET delete tombstones
        Worker->>GenAI: aembed_documents(active_texts)
        Worker->>DBs: Meilisearch add_documents + Qdrant upsert (with rollback)
        Worker->>Redis: HINCRBY completed_batches, synced_products
    end

    Client->>API: GET /sync/{store_id}/status/{sync_id}
    API->>Redis: HGETALL sync:{store_id}:{sync_id}
    API-->>Client: 200 OK { status, completed_batches, failed_batches, ... }
```

---

## Proposed Changes

### 1. Dependencies & Configuration
- **`app/requirements.txt`**
  - Add `arq` (includes async `redis` client).
- **`app/core/config.py`** & **`app/.env.example`**
  - Add Redis & worker settings to `Settings`:
    - `REDIS_URL: str = "redis://localhost:6379/0"` *(supports `rediss://` for TLS hosted Redis and local Redis via env var swap)*
    - `SYNC_BATCH_SIZE: int = 50`
    - `SYNC_STATUS_TTL_SECONDS: int = 86400` *(24h auto-expiry for status hashes)*
    - `ARQ_KEEP_RESULT_SECONDS: int = 120` *(short TTL to preserve memory on limited Redis tiers)*
    - `ARQ_MAX_JOBS: int = 4` *(worker concurrency cap for Gemini rate limits)*
    - `ARQ_MAX_TRIES: int = 3`
    - `ARQ_JOB_TIMEOUT_SECONDS: int = 180`
    - `DELETE_TOMBSTONE_TTL_SECONDS: int = 600`

---

### 2. Queue & Sync Status Service
- **New file: `app/services/queue.py`**
  - Manage a shared `ArqRedis` pool (`init_pool()`, `close_pool()`, `get_pool()`).
  - **`enqueue_product_sync(store_id, products)`**:
    - Generates `sync_id = str(uuid.uuid4())` and records `enqueued_at = time.time()`.
    - Splits `products` into chunks of `settings.SYNC_BATCH_SIZE` (`50`).
    - Initializes Redis hash `sync:{store_id}:{sync_id}` (`status="queued"`, `total_products`, `total_batches`, `completed_batches=0`, `failed_batches=0`, `synced_products=0`, `skipped_deleted=0`, `created_at`, `updated_at`) with `EXPIRE` = `SYNC_STATUS_TTL_SECONDS`.
    - Enqueues one `arq` job (`process_product_batch`) per 50-product chunk.
  - **`get_sync_status(store_id, sync_id)`**:
    - Fetches `sync:{store_id}:{sync_id}` from Redis and returns parsed counters + derived status (`queued`, `processing`, `completed`, `partial_failure`, `failed`).
  - **Delete Tombstones**:
    - `mark_product_deleted(store_id, product_id)`: Sets `deleted:{store_id}:{product_id}` = `str(time.time())` with `DELETE_TOMBSTONE_TTL_SECONDS`.
    - `get_deleted_timestamps(store_id, product_ids)`: Uses Redis `MGET` in one round-trip so the worker only skips a product if `deleted_at > batch_enqueued_at` (preventing stale queued batches from resurrecting a deleted product while still allowing later re-syncs).

---

### 3. Request / Response Schemas
- **`app/models/schemas.py`**
  - Keep existing `SyncResponse` unchanged for `delete_product` and `delete_store`.
  - Add `SyncQueuedResponse`:
    - `status: str` (`"queued"`)
    - `message: str`
    - `sync_id: str`
    - `store_id: str`
    - `total_products: int`
    - `total_batches: int`
    - `batch_size: int`
  - Add `SyncStatusResponse`:
    - `sync_id: str`, `store_id: str`, `status: str`
    - `total_products: int`, `total_batches: int`, `completed_batches: int`, `failed_batches: int`
    - `synced_products: int`, `skipped_deleted: int`, `last_error: Optional[str] = None`

---

### 4. FastAPI Lifecycle & Sync Endpoints
- **`app/main.py`**
  - Initialize the Redis/`arq` pool during `lifespan` startup and close it during shutdown.
- **`app/api/sync.py`**
  - **`POST /sync/{store_id}/products`**:
    - Change to `status_code=202`, `response_model=SyncQueuedResponse`.
    - Validate non-empty payload (or return immediate `completed` with `0` batches if empty) and check `await admin_service.store_exists(store_id)` (`404` if not onboarded).
    - Enqueue via `queue_service.enqueue_product_sync(store_id, products)` and return `SyncQueuedResponse`.
  - **`GET /sync/{store_id}/status/{sync_id}`**:
    - Return `SyncStatusResponse` from Redis (`404` if missing/expired).
  - **`DELETE /sync/{store_id}/products/{product_id}`**:
    - Keep synchronous deletion via `product_indexer.delete_product(store_id, product_id)` and immediately record tombstone via `queue_service.mark_product_deleted(store_id, product_id)`.

---

### 5. Standalone `arq` Worker
- **New file: `app/worker.py`**
  - **`startup(ctx)` / `shutdown(ctx)`**:
    - Configure logging, verify Qdrant/Meilisearch/Redis readiness on startup, and cleanly close `product_indexer` and `MeilisearchBaseService` clients on shutdown.
  - **`process_product_batch(ctx, store_id, products_data, sync_id, batch_index, enqueued_at)`**:
    - Verify `admin_service.store_exists(store_id)` (skip cleanly if store was deleted while queued).
    - Filter out any `product_id` whose Redis tombstone `deleted_at > enqueued_at`.
    - Reconstruct `List[ProductUpsert]` and call `await product_indexer.ingest_products(store_id, active_products)`.
    - Update `sync:{store_id}:{sync_id}` atomically via `HINCRBY`:
      - On success: increment `completed_batches`, `synced_products`, `skipped_deleted`, and transition final `status` (`completed` / `partial_failure`) when `completed_batches + failed_batches == total_batches`.
      - On failure: let `arq` retry with backoff while `ctx["job_try"] < max_tries`; on final attempt exhaustion, increment `failed_batches`, record truncated `last_error`, and update final `status` (`partial_failure` / `failed`).
  - **`WorkerSettings`**:
    - `functions = [process_product_batch]`
    - `redis_settings = RedisSettings.from_dsn(settings.REDIS_URL)`
    - Tuned with `max_jobs`, `max_tries`, `job_timeout`, and short `keep_result`.
  - **Run command** (from `app/`): `arq worker.WorkerSettings`

---

### 6. Documentation Sync (Post-Implementation)
- Update `00_docs/system_arch.md` and `00_docs/api_endpoints.md` once the worker is active.

---

## Verification Plan
1. **Install & Import Check:** Install `arq` in `app/.venv` and verify both `uvicorn main:app` and `arq worker.WorkerSettings` import cleanly without circular dependencies.
2. **Unit Tests (Mocked External Dependencies):**
   - Chunking logic (e.g., 125 products → 3 batches: `50, 50, 25`).
   - Status state transitions (`queued` → `processing` → `completed` / `partial_failure` / `failed`) and atomic counter updates.
   - Delete tombstone filtering (`deleted_at > enqueued_at` skipped vs. `deleted_at < enqueued_at` processed).
   - `POST /sync/{store_id}/products` returns `202` with `SyncQueuedResponse`; `GET /sync/{store_id}/status/{sync_id}` returns `200` / `404`.
3. **End-to-End Local Check (once `REDIS_URL` is configured):** Start FastAPI (`uvicorn main:app`) + worker (`arq worker.WorkerSettings`), ingest a test payload from `test-data/clothing_store_data.json`, poll `/sync/{store_id}/status/{sync_id}` until `completed`, and verify points exist in Qdrant and Meilisearch.
