import logging
from fastapi import APIRouter, HTTPException, Request
from models.schemas import (
    CategoryNormalizationRequest, 
    CategoryNormalizationResponse,
    AttributeNormalizationRequest,
    AttributeNormalizationResponse
)
from services.intelligence import discovery_intelligence
from utils.limiter import limiter

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/normalize-categories", response_model=CategoryNormalizationResponse)
@limiter.limit("20/minute")
async def normalize_categories(request: Request, category_request: CategoryNormalizationRequest):
    """Normalize and group categories."""
    try:
        if not category_request.categories:
            return CategoryNormalizationResponse(status="success", normalized_groups={})
        groups = await discovery_intelligence.normalize_categories(category_request.categories)
        return CategoryNormalizationResponse(status="success", normalized_groups=groups)
    except Exception as e:
        logger.error(f"Category normalization failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/normalize-colors", response_model=AttributeNormalizationResponse)
@limiter.limit("20/minute")
async def normalize_colors(request: Request, attr_request: AttributeNormalizationRequest):
    """Normalize color values using specialized prompt."""
    try:
        if not attr_request.values:
            return AttributeNormalizationResponse(status="success", attribute="color", normalized_groups={})
        groups = await discovery_intelligence.normalize_colors(attr_request.values)
        return AttributeNormalizationResponse(status="success", attribute="color", normalized_groups=groups)
    except Exception as e:
        logger.error(f"Color normalization failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/normalize-sizes", response_model=AttributeNormalizationResponse)
@limiter.limit("20/minute")
async def normalize_sizes(request: Request, attr_request: AttributeNormalizationRequest):
    """Normalize size values using specialized prompt."""
    try:
        if not attr_request.values:
            return AttributeNormalizationResponse(status="success", attribute="size", normalized_groups={})
        groups = await discovery_intelligence.normalize_sizes(attr_request.values)
        return AttributeNormalizationResponse(status="success", attribute="size", normalized_groups=groups)
    except Exception as e:
        logger.error(f"Size normalization failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/normalize-materials", response_model=AttributeNormalizationResponse)
@limiter.limit("20/minute")
async def normalize_materials(request: Request, attr_request: AttributeNormalizationRequest):
    """Normalize material values using specialized prompt."""
    try:
        if not attr_request.values:
            return AttributeNormalizationResponse(status="success", attribute="material", normalized_groups={})
        groups = await discovery_intelligence.normalize_materials(attr_request.values)
        return AttributeNormalizationResponse(status="success", attribute="material", normalized_groups=groups)
    except Exception as e:
        logger.error(f"Material normalization failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/normalize-gender", response_model=AttributeNormalizationResponse)
@limiter.limit("20/minute")
async def normalize_gender(request: Request, attr_request: AttributeNormalizationRequest):
    """Normalize gender values using specialized prompt."""
    try:
        if not attr_request.values:
            return AttributeNormalizationResponse(status="success", attribute="gender", normalized_groups={})
        groups = await discovery_intelligence.normalize_gender(attr_request.values)
        return AttributeNormalizationResponse(status="success", attribute="gender", normalized_groups=groups)
    except Exception as e:
        logger.error(f"Gender normalization failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
