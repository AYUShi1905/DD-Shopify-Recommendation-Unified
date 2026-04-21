import logging
from fastapi import APIRouter, HTTPException
from models.schemas import CategoryNormalizationRequest, CategoryNormalizationResponse
from services.intelligence import discovery_intelligence

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/normalize-categories", response_model=CategoryNormalizationResponse)
async def normalize_categories(request: CategoryNormalizationRequest):
    """
    Utility endpoint to normalize and group identical categories using AI.
    """
    try:
        if not request.categories:
            return CategoryNormalizationResponse(status="success", normalized_groups={})
            
        logger.info(f"UTILITY: Normalizing {len(request.categories)} categories.")
        groups = await discovery_intelligence.normalize_categories(request.categories)
        
        return CategoryNormalizationResponse(
            status="success",
            normalized_groups=groups
        )
    except Exception as e:
        logger.error(f"Category normalization failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
