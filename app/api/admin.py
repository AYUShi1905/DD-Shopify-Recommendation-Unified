from fastapi import APIRouter, HTTPException, Header, Body
from models.schemas import (
    SystemStatsResponse, 
    StoreOnboardRequest, 
    StoreOnboardResponse,
    StoreAttributeRequest, 
    StoreAttributeResponse,
    StoreAttributesResponse
)
from services.admin import admin_service
from core.config import settings
import logging

router = APIRouter()
logger = logging.getLogger(__name__)

async def verify_admin(x_admin_token: str = Header(None)):
    if not x_admin_token or x_admin_token != settings.ADMIN_API_KEY:
        print(f"===================={x_admin_token}")
        raise HTTPException(status_code=401, detail="Unauthorized: Invalid Admin Token")

@router.post("/{store_id}/onboard", response_model=StoreOnboardResponse)
async def onboard_store(
    store_id: str,
    request: StoreOnboardRequest = Body(...),
    x_admin_token: str = Header(None)
):
    """
    Onboards a merchant store by creating its dedicated Qdrant collection and Meilisearch index.
    Configures default indexes (brand, category, tags, price, is_available) plus merchant custom attributes.
    """
    await verify_admin(x_admin_token)
    try:
        result = await admin_service.onboard_store(store_id, request.custom_attributes)
        return StoreOnboardResponse(**result)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to onboard store {store_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Onboarding failed: {str(e)}")

@router.post("/{store_id}/attributes", response_model=StoreAttributeResponse)
async def add_store_attribute(
    store_id: str,
    request: StoreAttributeRequest = Body(...),
    x_admin_token: str = Header(None)
):
    """
    Dynamically registers a new filterable attribute index for an onboarded store.
    """
    await verify_admin(x_admin_token)
    try:
        result = await admin_service.add_store_attribute(store_id, request.attribute_name, request.type)
        return StoreAttributeResponse(**result)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to add attribute to store {store_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to add attribute: {str(e)}")

@router.get("/{store_id}/attributes", response_model=StoreAttributesResponse)
async def get_store_attributes(
    store_id: str,
    x_admin_token: str = Header(None)
):
    """
    Retrieves all currently indexed filterable attributes and data types for a store.
    """
    await verify_admin(x_admin_token)
    try:
        result = await admin_service.get_store_attributes(store_id)
        return StoreAttributesResponse(**result)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch attributes for store {store_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve attributes: {str(e)}")

@router.get("/stats", response_model=SystemStatsResponse)
async def get_system_stats(x_admin_token: str = Header(None)):
    """
    GOD VIEW: Global operational stats across all isolated merchant collections.
    Requires X-Admin-Token header.
    """
    await verify_admin(x_admin_token)
    try:
        stats = await admin_service.get_global_system_stats()
        return SystemStatsResponse(**stats)
    except Exception as e:
        logger.error(f"Failed to fetch global system stats: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to retrieve system statistics.")
