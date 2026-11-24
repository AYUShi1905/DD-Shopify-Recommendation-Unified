import logging
import json
import re
import time
from typing import List, Dict, Any, Optional
from langchain_google_genai import ChatGoogleGenerativeAI
from core.config import settings

logger = logging.getLogger(__name__)

UNIVERSAL_BULK_PROMPT = """You are a high-precision e-commerce catalog normalization engine.

Task:
Analyze the following dictionary of attributes and their raw values from a merchant's catalog.
For EACH attribute, cluster true semantic duplicates into standardized canonical groups.
A cluster consists of an uppercase "CANONICAL_NAME" and a list of all matching original "variants" from the input.

Rules for Normalization:
1. ONLY merge true semantic duplicates, variations, typos, casing, punctuation, abbreviations, and formatting differences relevant to each attribute:
   - Formatting / Casing: e.g. "navy blue", "NAVY-BLUE", "Navy" -> "NAVY-BLUE"
   - Units / Notation: e.g. "15.6 inch", "15.6\"", "15.6-in" -> "15.6-INCH"
   - Specs / Tech: e.g. "256GB", "256 gb", "256 gigabytes" -> "256-GB"
   - Categories / Labels: e.g. "Smartphones", "Smart phone" -> "SMARTPHONES"
2. DO NOT merge distinct values (e.g. "13-inch" vs "15-inch" are distinct; "8GB" vs "16GB" are distinct; "Blue" vs "Red" are distinct).
3. DO NOT infer hierarchy.
4. EVERY input value must be accounted for in the output.
5. The output MUST match the input dictionary keys:
{{
  "attribute_name": {{
    "CANONICAL_NAME": ["variant1", "variant2"]
  }}
}}

Output Requirements:
- Return ONLY valid JSON.
- NO conversational text, NO preamble, and NO markdown code fences.

Input Attributes to normalize:
{attributes_json}
"""

class UniversalNormalizationService:
    """
    Normalizes any arbitrary catalog attribute dictionary using Google Gemini AI.
    Processes all attributes in a single structured prompt to minimize API calls and latency.
    """
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.model_name = settings.GEMINI_CHAT_MODEL
        self._llm: Optional[ChatGoogleGenerativeAI] = None

    @property
    def llm(self) -> ChatGoogleGenerativeAI:
        if self._llm is None:
            if not settings.GEMINI_API_KEY:
                raise ValueError("GEMINI_API_KEY is not configured.")
            self.api_key = settings.GEMINI_API_KEY
            self._llm = ChatGoogleGenerativeAI(
                model=self.model_name,
                google_api_key=self.api_key,
                temperature=0.1,
                max_retries=2
            )
            logger.info(f"UniversalNormalizationService initialized with Gemini model: {self.model_name}")
        return self._llm

    async def normalize_bulk(self, attributes: Dict[str, List[str]]) -> Dict[str, Dict[str, List[str]]]:
        """
        Normalizes any arbitrary dictionary of attributes in a single request.
        Example input:
            {
                "category": ["Smartphones", "Smart phone"],
                "color": ["navy", "NAVY BLUE"],
                "storage": ["256GB", "256 gb"]
            }
        """
        if not attributes:
            return {}

        # Filter out empty or non-string values
        clean_attributes = {}
        for attr_name, vals in attributes.items():
            if vals:
                cleaned_vals = [str(v).strip() for v in vals if v is not None and str(v).strip()]
                if cleaned_vals:
                    clean_attributes[attr_name] = cleaned_vals

        if not clean_attributes:
            return {}

        start_time = time.time()
        prompt = UNIVERSAL_BULK_PROMPT.format(attributes_json=json.dumps(clean_attributes))

        try:
            response = await self.llm.ainvoke(prompt)
            content = response.content
            if isinstance(content, list):
                raw_text = content[0].get("text", "") if content and isinstance(content[0], dict) else str(content)
            else:
                raw_text = str(content)

            # Strip markdown code fences if present
            clean_json = re.sub(r"^```(?:json)?\s*", "", raw_text.strip(), flags=re.IGNORECASE)
            clean_json = re.sub(r"\s*```$", "", clean_json.strip())

            parsed_groups = json.loads(clean_json)
            latency_ms = (time.time() - start_time) * 1000

            logger.info(
                f"UNIVERSAL BULK NORMALIZATION: "
                f"Attributes={len(clean_attributes)}, "
                f"TotalValues={sum(len(v) for v in clean_attributes.values())}, "
                f"Latency={latency_ms:.2f}ms"
            )
            return parsed_groups

        except Exception as e:
            logger.error(f"Bulk attribute normalization failed: {str(e)}")
            raise

    async def normalize_attribute(self, attribute_name: str, values: List[str]) -> Dict[str, List[str]]:
        """
        Convenience wrapper to normalize a single attribute list.
        """
        if not values:
            return {}
        result = await self.normalize_bulk({attribute_name: values})
        return result.get(attribute_name, {})

category_normalizer = UniversalNormalizationService()
