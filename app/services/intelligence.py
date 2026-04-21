import logging
import json
import time
from typing import List, Dict, Any, Optional
from core.config import settings
from core.prompts import SEARCH_PREPROCESS_PROMPT, CATEGORY_NORMALIZATION_PROMPT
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
            # High-speed LLM via Groq (Default: Llama-3.1-8b-instant)
            self.model = ChatGroq(
                model=self.model_name,
                groq_api_key=self.api_key,
                temperature=0.1,
                max_retries=2,
                timeout=20.0
            )
            logger.info(f"Discovery Intelligence initialized with Groq model: {self.model_name}")

    async def normalize_categories(self, categories: List[str]) -> Dict[str, List[str]]:
        """
        Groups identical categories using semantic understanding.
        Used during product ingestion/sync.
        """
        if not self.model:
            raise ValueError("Discovery Intelligence API Key (Groq) is not configured.")

        prompt = PromptTemplate.from_template(CATEGORY_NORMALIZATION_PROMPT)
        chain = prompt | self.model | JsonOutputParser()

        try:
            result = await chain.ainvoke({"categories": json.dumps(categories)})
            return result
        except Exception as e:
            logger.error(f"Intelligence: Category normalization failed: {str(e)}")
            return {}

    async def preprocess_search(self, query: str, available_categories: List[str]) -> Dict[str, Any]:
        """
        AI-Enhanced search preprocessing: Category Extraction + Query Expansion.
        """
        if not self.model:
            return {"categories": [], "expanded_query": query, "latency_ms": 0.0}

        start_time = time.time()
        
        prompt = PromptTemplate.from_template(SEARCH_PREPROCESS_PROMPT)
        chain = prompt | self.model | JsonOutputParser()

        try:
            # print(available_categories)
            parsed = await chain.ainvoke({
                "categories": json.dumps(available_categories),
                "query": query
            })
            
            logger.info(f"extraction output : {parsed}")
            latency_ms = (time.time() - start_time) * 1000
            logger.info(f"INTELLIGENCE SEARCH PREPROCESS: Latency={latency_ms:.2f}ms")

            # Validate extracted categories
            extracted_cats = parsed.get("categories", [])
            if not isinstance(extracted_cats, list):
                extracted_cats = [extracted_cats] if extracted_cats else []
            
            valid_cats = [cat for cat in extracted_cats if cat in available_categories]

            return {
                "categories": valid_cats,
                "expanded_query": parsed.get("expanded_query", query),
                "latency_ms": latency_ms
            }

        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            logger.error(f"Intelligence: Search preprocessing failed: {str(e)}")
            return {"categories": [], "expanded_query": query, "latency_ms": latency_ms}

    async def close(self):
        """Cleanup logic if needed by future providers."""
        pass

# Global Singleton Instance
discovery_intelligence = DiscoveryIntelligenceService()
