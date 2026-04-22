import logging
import asyncio
from fastapi import APIRouter, HTTPException, Request
from models.schemas import (
    CategoryNormalizationRequest, 
    CategoryNormalizationResponse,
    AttributeNormalizationRequest,
    AttributeNormalizationResponse,
    BulkAttributeNormalizationRequest,
    BulkAttributeNormalizationResponse
)
from services.intelligence import discovery_intelligence
from utils.limiter import limiter

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/normalize-attributes", response_model=BulkAttributeNormalizationResponse)
@limiter.limit("20/minute")
async def normalize_attributes(request: Request, bulk_request: BulkAttributeNormalizationRequest):
    """
    Combined endpoint to normalize multiple attributes (color, size, material, gender) in one request.
    Executes separate AI calls in parallel to maintain precision and avoid hallucination.
    """
    try:
        tasks = []
        keys = []
        
        # Define the logic for adding tasks based on whether values are provided
        if bulk_request.color:
            tasks.append(discovery_intelligence.normalize_colors(bulk_request.color))
            keys.append("color")
        if bulk_request.size:
            tasks.append(discovery_intelligence.normalize_sizes(bulk_request.size))
            keys.append("size")
        if bulk_request.material:
            tasks.append(discovery_intelligence.normalize_materials(bulk_request.material))
            keys.append("material")
        if bulk_request.gender:
            tasks.append(discovery_intelligence.normalize_gender(bulk_request.gender))
            keys.append("gender")
            
        if not tasks:
            return BulkAttributeNormalizationResponse(status="success")
            
        # Execute all LLM calls in parallel for efficiency
        results = await asyncio.gather(*tasks)
        
        # Build the combined response dictionary
        response_data = {"status": "success"}
        for key, result in zip(keys, results):
            response_data[key] = result
            
        return BulkAttributeNormalizationResponse(**response_data)
        
    except Exception as e:
        logger.error(f"Bulk attribute normalization failed: {str(e)}")
        raise HTTPException(status_code=500, detail="Standardization process failed.")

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
