import logging
import time
from typing import Any, Dict, List

from arq import Retry
from arq.connections import RedisSettings

from core.config import settings
from models.schemas import ProductUpsert
from services.admin import admin_service
from services.indexer import product_indexer
from services.meilisearch_base import MeilisearchBaseService
from services.queue import queue_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
for noisy_logger in (
    "httpx",
    "httpx2",
    "httpcore",
    "arq.worker",
    "services.qdrant_base",
    "services.embedding",
    "services.indexer",
):
    logging.getLogger(noisy_logger).setLevel(logging.WARNING)

logger = logging.getLogger("worker")


async def startup(ctx: Dict[str, Any]):
    """Initialize and validate worker database clients."""
    meili_service = MeilisearchBaseService()
    ctx["meili_service"] = meili_service
    try:
        qdrant_colls = await product_indexer.client.get_collections()
        active_qdrant = [c.name for c in qdrant_colls.collections if c.name.startswith("store_")]

        meili_indexes = await meili_service.client.get_indexes()
        active_meili = [idx.uid for idx in (meili_indexes or []) if idx.uid.startswith("store_")]

        logger.info(
            f"WORKER READY: QdrantStores={len(active_qdrant)}, "
            f"MeiliStores={len(active_meili)}, MaxJobs={settings.ARQ_MAX_JOBS}"
        )
    except Exception as e:
        logger.error(f"WORKER STARTUP WARNING: Failed to validate database clusters: {str(e)}")


async def shutdown(ctx: Dict[str, Any]):
    """Gracefully close worker database connections."""
    logger.info("WORKER SHUTDOWN: Closing database connections...")
    await product_indexer.close()
    meili_service = ctx.get("meili_service")
    if meili_service is not None:
        await meili_service.close()


async def process_product_batch(
    ctx: Dict[str, Any],
    store_id: str,
    products_data: List[Dict[str, Any]],
    sync_id: str,
    batch_index: int,
    enqueued_at: float,
) -> Dict[str, Any]:
    """
    Processes a single batch (up to 50 products):
    1. Marks sync_id as processing.
    2. Verifies store still exists.
    3. Skips any product tombstoned after this batch was enqueued.
    4. Runs Google GenAI embedding + Meilisearch & Qdrant dual-write via product_indexer.
    5. Updates atomic progress counters in Redis or retries with backoff on transient errors.
    """
    redis = ctx["redis"]
    job_try = ctx.get("job_try", 1)
    start_time = time.time()

    await queue_service.mark_sync_processing(redis, store_id, sync_id)

    try:
        if not await admin_service.store_exists(store_id):
            logger.warning(
                f"WORKER SKIP: Store '{store_id}' no longer exists "
                f"(SyncID={sync_id}, Batch={batch_index})."
            )
            await queue_service.record_batch_success(
                redis,
                store_id,
                sync_id,
                synced_count=0,
                skipped_count=len(products_data),
            )
            return {
                "sync_id": sync_id,
                "batch_index": batch_index,
                "synced": 0,
                "skipped": len(products_data),
            }

        product_ids = [item["product_id"] for item in products_data]
        deleted_timestamps = await queue_service.get_deleted_timestamps(redis, store_id, product_ids)

        active_items: List[Dict[str, Any]] = []
        skipped_count = 0
        for item in products_data:
            pid = item["product_id"]
            deleted_at = deleted_timestamps.get(pid)
            if deleted_at is not None and deleted_at > enqueued_at:
                skipped_count += 1
                continue
            active_items.append(item)

        synced_count = 0
        if active_items:
            active_products = [ProductUpsert(**item) for item in active_items]
            synced_count = await product_indexer.ingest_products(store_id, active_products)

        await queue_service.record_batch_success(
            redis,
            store_id,
            sync_id,
            synced_count=synced_count,
            skipped_count=skipped_count,
        )

        latency_ms = (time.time() - start_time) * 1000
        logger.info(
            f"WORKER BATCH DONE: Store={store_id}, SyncID={sync_id}, "
            f"Batch={batch_index}, Synced={synced_count}, SkippedDeleted={skipped_count}, "
            f"Latency={latency_ms:.2f}ms"
        )
        return {
            "sync_id": sync_id,
            "batch_index": batch_index,
            "synced": synced_count,
            "skipped": skipped_count,
        }
    except Exception as exc:
        if job_try < settings.ARQ_MAX_TRIES:
            defer_seconds = 2 ** job_try
            logger.warning(
                f"WORKER BATCH RETRY: Store={store_id}, SyncID={sync_id}, "
                f"Batch={batch_index}, Try={job_try}/{settings.ARQ_MAX_TRIES}, "
                f"Defer={defer_seconds}s, Error={str(exc)}"
            )
            raise Retry(defer=defer_seconds) from exc

        logger.error(
            f"WORKER BATCH FAILED: Store={store_id}, SyncID={sync_id}, "
            f"Batch={batch_index} exhausted {settings.ARQ_MAX_TRIES} tries: {str(exc)}"
        )
        await queue_service.record_batch_failure(redis, store_id, sync_id, str(exc))
        raise


class WorkerSettings:
    functions = [process_product_batch]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(settings.REDIS_URL)
    max_jobs = settings.ARQ_MAX_JOBS
    max_tries = settings.ARQ_MAX_TRIES
    job_timeout = settings.ARQ_JOB_TIMEOUT_SECONDS
    keep_result = settings.ARQ_KEEP_RESULT_SECONDS
    log_results = False


if __name__ == "__main__":
    from arq.worker import run_worker

    run_worker(WorkerSettings)
