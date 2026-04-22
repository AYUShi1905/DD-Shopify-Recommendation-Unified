import logging
import json
import time
from typing import List, Dict, Any, Optional
from core.config import settings
from core.prompts import (
    SEARCH_PREPROCESS_PROMPT, 
    CATEGORY_NORMALIZATION_PROMPT, 
    COLOR_NORMALIZATION_PROMPT,
    SIZE_NORMALIZATION_PROMPT,
    MATERIAL_NORMALIZATION_PROMPT,
    GENDER_NORMALIZATION_PROMPT
)
from langchain_groq import ChatGroq
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import PromptTemplate

logger = logging.getLogger(__name__)

class DiscoveryIntelligenceService:
    """
    Unified AI Intelligence Service for the Discovery Pipeline.
    Handles semantic query expansion, category extraction, and data normalization.
    """
    def __init__(self):
        self.api_key = settings.GROQ_API_KEY
        self.model_name = settings.GROQ_MODEL
        
        if not self.api_key:
            logger.warning("GROQ_API_KEY is not set. Discovery Intelligence features will fail.")
            self.model = None
        else:
            self.model = ChatGroq(
                model=self.model_name,
                groq_api_key=self.api_key,
                temperature=0.1,
                max_retries=2,
                timeout=20.0
            )
            logger.info(f"Discovery Intelligence initialized with Groq model: {self.model_name}")

    async def _invoke_normalization(self, prompt_template: str, values: List[str]) -> Dict[str, List[str]]:
        """Internal helper to invoke normalization prompts."""
        if not self.model:
            raise ValueError("Discovery Intelligence model not configured.")
        
        prompt = PromptTemplate.from_template(prompt_template)
        chain = prompt | self.model | JsonOutputParser()
        try:
            return await chain.ainvoke({"values": json.dumps(values)})
        except Exception as e:
            logger.error(f"Normalization failed: {str(e)}")
            return {}

    async def normalize_categories(self, categories: List[str]) -> Dict[str, List[str]]:
        """Groups identical categories using semantic understanding."""
        if not self.model: return {}
        prompt = PromptTemplate.from_template(CATEGORY_NORMALIZATION_PROMPT)
        chain = prompt | self.model | JsonOutputParser()
        try:
            return await chain.ainvoke({"categories": json.dumps(categories)})
        except Exception as e:
            logger.error(f"Category normalization failed: {str(e)}")
            return {}

    async def normalize_colors(self, values: List[str]) -> Dict[str, List[str]]:
        """Specifically normalizes color values."""
        return await self._invoke_normalization(COLOR_NORMALIZATION_PROMPT, values)

    async def normalize_sizes(self, values: List[str]) -> Dict[str, List[str]]:
        """Specifically normalizes size values."""
        return await self._invoke_normalization(SIZE_NORMALIZATION_PROMPT, values)

    async def normalize_materials(self, values: List[str]) -> Dict[str, List[str]]:
        """Specifically normalizes material values."""
        return await self._invoke_normalization(MATERIAL_NORMALIZATION_PROMPT, values)

    async def normalize_gender(self, values: List[str]) -> Dict[str, List[str]]:
        """Specifically normalizes gender values."""
        return await self._invoke_normalization(GENDER_NORMALIZATION_PROMPT, values)

    async def preprocess_search(self, query: str, available_categories: List[str]) -> Dict[str, Any]:
        """AI-Enhanced search preprocessing: Category Extraction + Query Expansion."""
        if not self.model:
            return {"categories": [], "expanded_query": query, "latency_ms": 0.0}
        start_time = time.time()
        prompt = PromptTemplate.from_template(SEARCH_PREPROCESS_PROMPT)
        chain = prompt | self.model | JsonOutputParser()

        try:
            parsed = await chain.ainvoke({
                "categories": json.dumps(available_categories),
                "query": query
            })
            
            logger.info(f"Extraction by LLM : {parsed}")
            latency_ms = (time.time() - start_time) * 1000
            
            extracted_cats = parsed.get("categories", [])
            if not isinstance(extracted_cats, list):
                extracted_cats = [extracted_cats] if extracted_cats else []
            valid_cats = [cat for cat in extracted_cats if cat in available_categories]

            return {
                "categories": valid_cats,
                "expanded_query": parsed.get("expanded_query", query),
                "latency_ms": latency_ms
            }
            logger.info(f"LLM extraction: {parsed }")
        except Exception as e:
            logger.error(f"Search preprocessing failed: {str(e)}")
            return {"categories": [], "expanded_query": query, "latency_ms": 0.0}

    async def close(self):
        pass

discovery_intelligence = DiscoveryIntelligenceService()
