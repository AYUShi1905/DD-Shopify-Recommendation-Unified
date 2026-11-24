import logging
import json
import re
from fastapi import APIRouter, HTTPException, Request
from models.schemas import (
    BulkAttributeNormalizationRequest,
    BulkAttributeNormalizationResponse
)
from services.normalization import category_normalizer as universal_normalizer, UNIVERSAL_BULK_PROMPT
from langchain_google_genai import ChatGoogleGenerativeAI
from core.config import settings
from utils.limiter import limiter

logger = logging.getLogger(__name__)
router = APIRouter()

@router.post("/normalize-attributes", response_model=BulkAttributeNormalizationResponse)
@limiter.limit("30/minute")
async def normalize_attributes(request: Request, bulk_request: BulkAttributeNormalizationRequest):
    """
    Universal Bulk Normalization Endpoint.
    Analyzes ANY arbitrary dictionary of catalog attributes (categories, colors, sizes, storage, screen sizes, etc.)
    and clusters true semantic duplicates into clean, uppercase canonical groups in a single Google Gemini AI call.
    Equipped with automatic model failover if upstream AI experiences demand spikes.
    """
    if not bulk_request.attributes:
        return BulkAttributeNormalizationResponse(status="success", normalized_groups={})

    try:
        groups = await universal_normalizer.normalize_bulk(bulk_request.attributes)
        return BulkAttributeNormalizationResponse(status="success", normalized_groups=groups)
    except Exception as e:
        err_str = str(e)
        logger.warning(f"Primary normalization error ({err_str}). Triggering automatic failover...")

        if "503" in err_str or "UNAVAILABLE" in err_str or "high demand" in err_str or "ResourceExhausted" in err_str:
            try:
                # Automatic failover to gemini-3.8-flash
                fallback_llm = ChatGoogleGenerativeAI(
                    model="gemini-3.8-flash",
                    google_api_key=settings.GEMINI_API_KEY,
                    max_retries=1
                )
                prompt = UNIVERSAL_BULK_PROMPT.format(attributes_json=json.dumps(bulk_request.attributes))
                res = await fallback_llm.ainvoke(prompt)
                raw_text = res.content[0].get("text", "") if isinstance(res.content, list) and isinstance(res.content[0], dict) else str(res.content)
                clean_json = re.sub(r"^```(?:json)?\s*", "", raw_text.strip(), flags=re.IGNORECASE)
                clean_json = re.sub(r"\s*```$", "", clean_json.strip())
                parsed = json.loads(clean_json)
                logger.info("Automatic failover to gemini-3.8-flash succeeded.")
                return BulkAttributeNormalizationResponse(status="success", normalized_groups=parsed)
            except Exception as fb_err:
                logger.error(f"Failover normalization failed: {str(fb_err)}")
                raise HTTPException(
                    status_code=503, 
                    detail="AI service is currently experiencing high demand. Please try again shortly."
                )

        logger.error(f"Bulk normalization API failed: {err_str}")
        raise HTTPException(status_code=500, detail=f"Bulk normalization failed: {err_str}")
