import logging
from typing import List
from fastapi import APIRouter, HTTPException, Request, Depends
from models.schemas import (
    ProductUpsert,
    SyncResponse,
    SyncQueuedResponse,
    SyncStatusResponse,
    StoreStatsResponse,
    DebugRequest,
)
from services.indexer import product_indexer
from services.admin import admin_service
from services.queue import queue_service
from core.config import settings
from utils.auth import verify_admin
from utils.limiter import limiter, get_store_only_key

router = APIRouter()
logger = logging.getLogger(__name__)

@router.post("/{store_id}/products", status_code=202, response_model=SyncQueuedResponse)
@limiter.limit(settings.RATE_LIMIT_SYNC, key_func=get_store_only_key)
async def sync_products(request: Request, store_id: str, products: List[ProductUpsert]):
    """
    Unified Async Ingestion Entry Point.
    Validates store onboarding, splits products into 50-item batches, and queues
    embedding generation + dual-write persistence to the background arq worker.
    """
    try:
        if not await admin_service.store_exists(store_id):
            raise HTTPException(
                status_code=404,
                detail=f"Store '{store_id}' is not onboarded. Call POST /admin/{store_id}/onboard first.",
            )

        queued = await queue_service.enqueue_product_sync(store_id, products)
        return SyncQueuedResponse(**queued)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Sync API failed for store {store_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to queue data synchronization: {str(e)}")

@router.get("/{store_id}/status/{sync_id}", response_model=SyncStatusResponse)
async def get_sync_status(store_id: str, sync_id: str):
    """
    Returns batch progress and final status for an async sync_id from Redis.
    """
    try:
        status_data = await queue_service.get_sync_status(store_id, sync_id)
        if status_data is None:
            raise HTTPException(
                status_code=404,
                detail=f"Sync job '{sync_id}' not found or expired for store '{store_id}'.",
            )
        return SyncStatusResponse(**status_data)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Status lookup failed for {sync_id} in {store_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to retrieve sync status.")

@router.delete("/{store_id}/products/{product_id}", response_model=SyncResponse)
@limiter.limit(settings.RATE_LIMIT_SYNC, key_func=get_store_only_key)
async def delete_product(request: Request, store_id: str, product_id: str):
    """
    Deletes a single product from both Qdrant and Meilisearch, and records
    a short-TTL Redis tombstone so in-flight sync batches do not resurrect it.
    """
    try:
        await product_indexer.delete_product(store_id, product_id)
        try:
            await queue_service.mark_product_deleted(store_id, product_id)
        except Exception as te:
            logger.warning(f"Failed to record delete tombstone for {product_id} in {store_id}: {str(te)}")
        return SyncResponse(status="success", message=f"Product {product_id} deleted")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Deletion API failed for {product_id} in {store_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Product deletion failed.")

@router.post("/{store_id}/debug")
async def get_raw_products(store_id: str, debug_request: DebugRequest):
    """
    DEVELOPMENT ONLY: Fetches raw stored points via admin_service.
    """
    try:
        if not debug_request.product_ids:
            raise HTTPException(status_code=400, detail="At least one product_id is required.")

        results = await admin_service.get_debug_points(store_id, debug_request.product_ids)
        if not results:
            raise HTTPException(status_code=404, detail="No products found in Qdrant.")
        return results
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Debug API failed for {debug_request.product_ids}: {str(e)}")
        raise HTTPException(status_code=500, detail="Debug fetch failed.")

@router.get("/{store_id}/stats", response_model=StoreStatsResponse)
async def get_store_stats(store_id: str):
    """
    Returns high-level statistics for a specific store.
    """
    try:
        stats = await admin_service.get_store_stats(store_id)
        return StoreStatsResponse(**stats)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Stats API failed for {store_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to retrieve store statistics.")

@router.delete(
    "/{store_id}/delete-store",
    response_model=SyncResponse,
    dependencies=[Depends(verify_admin)],
)
@limiter.limit(settings.RATE_LIMIT_SYNC, key_func=get_store_only_key)
async def delete_store(request: Request, store_id: str):
    """
    Securely removes all data for a specific store from both Qdrant and Meilisearch.
    Requires X-Admin-Token for security.
    """
    try:
        await product_indexer.delete_store(store_id)
        return SyncResponse(
            status="success", 
            message=f"Store '{store_id}' data has been completely removed from all engines."
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Store deletion failed for {store_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to delete store data.")
