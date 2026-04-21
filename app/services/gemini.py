import logging
import json
import time
from typing import List, Dict, Any
from core.config import settings
from core.prompts import SEARCH_PREPROCESS_PROMPT, CATEGORY_NORMALIZATION_PROMPT
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import PromptTemplate

logger = logging.getLogger(__name__)

class GeminiService:
    """
    Handles category normalization and query preprocessing via LangChain + Google Gemini.
    """
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.model_name = settings.GEMINI_MODEL
        
        if not self.api_key:
            logger.warning("GEMINI_API_KEY is not set. LLM features will fail.")
            self.model = None
        else:
            # Standardizing LLM usage with LangChain
            self.model = ChatGoogleGenerativeAI(
                model=self.model_name,
                google_api_key=self.api_key,
                temperature=0.1,
                max_retries=2,
                timeout=30.0
            )

    async def normalize_categories(self, categories: List[str]) -> Dict[str, List[str]]:
        """
        Groups identical categories using Gemini's semantic understanding via LangChain.
        """
        if not self.model:
            raise ValueError("GEMINI_API_KEY is not configured.")

        # Create a Chain
        prompt = PromptTemplate.from_template(CATEGORY_NORMALIZATION_PROMPT)
        chain = prompt | self.model | JsonOutputParser()

        try:
            result = await chain.ainvoke({"categories": json.dumps(categories)})
            return result
        except Exception as e:
            logger.error(f"LangChain category normalization failed: {str(e)}")
            return {}

    async def preprocess_search(self, query: str, available_categories: List[str]) -> Dict[str, Any]:
        """
        Uses Gemini to extract category and expand search query via LangChain.
        Tracks latency for performance monitoring.
        """
        if not self.model:
            return {"categories": [], "expanded_query": query, "latency_ms": 0.0}

        start_time = time.time()
        
        # Create a Chain
        prompt = PromptTemplate.from_template(SEARCH_PREPROCESS_PROMPT)
        chain = prompt | self.model | JsonOutputParser()

        try:
            # Invoke the chain
            parsed = await chain.ainvoke({
                "categories": json.dumps(available_categories),
                "query": query
            })
            
            latency_ms = (time.time() - start_time) * 1000
            logger.info(f"LANGCHAIN GEMINI PREPROCESS: Latency={latency_ms:.2f}ms")

            # Validate extracted categories against available ones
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
            logger.error(f"LangChain preprocess_search failed: {str(e)}")
            return {"categories": [], "expanded_query": query, "latency_ms": latency_ms}

    async def close(self):
        """No explicit close needed for LangChain's ChatGoogleGenerativeAI."""
        pass

gemini_service = GeminiService()
