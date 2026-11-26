import logging
import math
import time
import uuid
from typing import Any, Dict, List, Optional

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from core.config import settings
from models.schemas import ProductUpsert

logger = logging.getLogger(__name__)


def _decode(val: Any) -> str:
    if isinstance(val, bytes):
        return val.decode("utf-8")
    return str(val)


def _decode_mapping(raw: Dict[Any, Any]) -> Dict[str, str]:
    return {_decode(k): _decode(v) for k, v in raw.items()}


def sync_status_key(store_id: str, sync_id: str) -> str:
    return f"sync:{store_id}:{sync_id}"


def delete_tombstone_key(store_id: str, product_id: str) -> str:
    return f"deleted:{store_id}:{product_id}"


def chunk_products(products: List[ProductUpsert], batch_size: int) -> List[List[ProductUpsert]]:
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")
    return [products[i : i + batch_size] for i in range(0, len(products), batch_size)]


def derive_sync_status(
    total_batches: int,
    completed_batches: int,
    failed_batches: int,
    stored_status: str = "queued",
) -> str:
    if total_batches == 0:
        return "completed"
    finished = completed_batches + failed_batches
    if finished >= total_batches:
        if failed_batches == 0:
            return "completed"
        if completed_batches == 0:
            return "failed"
        return "partial_failure"
    if finished > 0 or stored_status == "processing":
        return "processing"
    return "queued"


class QueueService:
    """
    Manages the arq/Redis connection pool, 50-product batch enqueuing,
    per-sync progress tracking hashes, and delete tombstones.
    """

    def __init__(self):
        self._pool: Optional[ArqRedis] = None

    async def init_pool(self) -> ArqRedis:
        if self._pool is None:
            redis_settings = RedisSettings.from_dsn(settings.REDIS_URL)
            self._pool = await create_pool(redis_settings)
            logger.info("Connected arq Redis pool.")
        return self._pool

    async def get_pool(self) -> ArqRedis:
        if self._pool is None:
            return await self.init_pool()
        return self._pool

    async def close_pool(self):
        if self._pool is not None:
            await self._pool.aclose()
            self._pool = None
            logger.info("Closed arq Redis pool.")

    async def enqueue_product_sync(
        self,
        store_id: str,
        products: List[ProductUpsert],
    ) -> Dict[str, Any]:
        """
        Splits products into configured batches (default 50), creates a Redis
        status hash keyed by sync_id, and enqueues each batch as an arq job.
        """
        sync_id = str(uuid.uuid4())
        batch_size = settings.SYNC_BATCH_SIZE

        if not products:
            return {
                "status": "completed",
                "message": "No products provided to sync.",
                "sync_id": sync_id,
                "store_id": store_id,
                "total_products": 0,
                "total_batches": 0,
                "batch_size": batch_size,
            }

        pool = await self.get_pool()
        batches = chunk_products(products, batch_size)
        total_batches = len(batches)
        now = time.time()
        key = sync_status_key(store_id, sync_id)

        await pool.hset(
            key,
            mapping={
                "sync_id": sync_id,
                "store_id": store_id,
                "status": "queued",
                "total_products": str(len(products)),
                "total_batches": str(total_batches),
                "completed_batches": "0",
                "failed_batches": "0",
                "synced_products": "0",
                "skipped_deleted": "0",
                "created_at": str(now),
                "updated_at": str(now),
            },
        )
        await pool.expire(key, settings.SYNC_STATUS_TTL_SECONDS)

        try:
            for batch_index, chunk in enumerate(batches):
                batch_dicts = [p.model_dump() for p in chunk]
                await pool.enqueue_job(
                    "process_product_batch",
                    store_id,
                    batch_dicts,
                    sync_id,
                    batch_index,
                    now,
                )
        except Exception as e:
            logger.error(f"Failed while enqueueing sync {sync_id} for store {store_id}: {str(e)}")
            await pool.hset(
                key,
                mapping={
                    "status": "failed",
                    "last_error": str(e)[:500],
                    "updated_at": str(time.time()),
                },
            )
            raise

        logger.info(
            f"QUEUED SYNC: Store={store_id}, SyncID={sync_id}, "
            f"Products={len(products)}, Batches={total_batches}, BatchSize={batch_size}"
        )
        return {
            "status": "queued",
            "message": f"Queued {len(products)} products across {total_batches} batch(es).",
            "sync_id": sync_id,
            "store_id": store_id,
            "total_products": len(products),
            "total_batches": total_batches,
            "batch_size": batch_size,
        }

    async def get_sync_status(self, store_id: str, sync_id: str) -> Optional[Dict[str, Any]]:
        pool = await self.get_pool()
        raw = await pool.hgetall(sync_status_key(store_id, sync_id))
        if not raw:
            return None

        data = _decode_mapping(raw)
        total_products = int(data.get("total_products", 0))
        total_batches = int(data.get("total_batches", 0))
        completed_batches = int(data.get("completed_batches", 0))
        failed_batches = int(data.get("failed_batches", 0))
        synced_products = int(data.get("synced_products", 0))
        skipped_deleted = int(data.get("skipped_deleted", 0))
        stored_status = data.get("status", "queued")

        return {
            "sync_id": data.get("sync_id", sync_id),
            "store_id": data.get("store_id", store_id),
            "status": derive_sync_status(
                total_batches=total_batches,
                completed_batches=completed_batches,
                failed_batches=failed_batches,
                stored_status=stored_status,
            ),
            "total_products": total_products,
            "total_batches": total_batches,
            "completed_batches": completed_batches,
            "failed_batches": failed_batches,
            "synced_products": synced_products,
            "skipped_deleted": skipped_deleted,
            "last_error": data.get("last_error"),
        }

    async def mark_sync_processing(self, redis: Any, store_id: str, sync_id: str):
        key = sync_status_key(store_id, sync_id)
        if await redis.exists(key):
            await redis.hset(
                key,
                mapping={
                    "status": "processing",
                    "updated_at": str(time.time()),
                },
            )

    async def record_batch_success(
        self,
        redis: Any,
        store_id: str,
        sync_id: str,
        synced_count: int,
        skipped_count: int = 0,
    ):
        key = sync_status_key(store_id, sync_id)
        if not await redis.exists(key):
            return

        pipe = redis.pipeline()
        pipe.hincrby(key, "completed_batches", 1)
        if synced_count:
            pipe.hincrby(key, "synced_products", synced_count)
        if skipped_count:
            pipe.hincrby(key, "skipped_deleted", skipped_count)
        pipe.hset(key, "updated_at", str(time.time()))
        await pipe.execute()

        await self._refresh_final_status(redis, key)

    async def record_batch_failure(
        self,
        redis: Any,
        store_id: str,
        sync_id: str,
        error_message: str,
    ):
        key = sync_status_key(store_id, sync_id)
        if not await redis.exists(key):
            return

        pipe = redis.pipeline()
        pipe.hincrby(key, "failed_batches", 1)
        pipe.hset(
            key,
            mapping={
                "last_error": error_message[:500],
                "updated_at": str(time.time()),
            },
        )
        await pipe.execute()

        await self._refresh_final_status(redis, key)

    async def _refresh_final_status(self, redis: Any, key: str):
        raw = await redis.hgetall(key)
        if not raw:
            return
        data = _decode_mapping(raw)
        status = derive_sync_status(
            total_batches=int(data.get("total_batches", 0)),
            completed_batches=int(data.get("completed_batches", 0)),
            failed_batches=int(data.get("failed_batches", 0)),
            stored_status=data.get("status", "processing"),
        )
        await redis.hset(key, "status", status)

    async def mark_product_deleted(self, store_id: str, product_id: str):
        """
        Records a short-TTL deletion timestamp so any in-flight sync batch
        enqueued prior to this delete skips resurrecting the product.
        """
        pool = await self.get_pool()
        await pool.set(
            delete_tombstone_key(store_id, product_id),
            str(time.time()),
            ex=settings.DELETE_TOMBSTONE_TTL_SECONDS,
        )

    async def get_deleted_timestamps(
        self,
        redis: Any,
        store_id: str,
        product_ids: List[str],
    ) -> Dict[str, float]:
        if not product_ids:
            return {}
        keys = [delete_tombstone_key(store_id, pid) for pid in product_ids]
        values = await redis.mget(keys)
        deleted_map: Dict[str, float] = {}
        for pid, raw_val in zip(product_ids, values):
            if raw_val is not None:
                try:
                    deleted_map[pid] = float(_decode(raw_val))
                except ValueError:
                    continue
        return deleted_map


queue_service = QueueService()
