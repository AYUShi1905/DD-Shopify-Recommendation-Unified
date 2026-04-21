import httpx
import logging
import json
import time
import asyncio
from typing import List, Dict, Any
from core.config import settings
from core.prompts import SEARCH_PREPROCESS_PROMPT, CATEGORY_NORMALIZATION_PROMPT

logger = logging.getLogger(__name__)

class GeminiService:
    """
    Handles category normalization and query preprocessing via Google Gemini AI.
    """
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.model = settings.GEMINI_MODEL
        self.base_url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        
        self.client = httpx.AsyncClient(timeout=60.0)
        
        if not self.api_key:
            logger.warning("GEMINI_API_KEY is not set. Category normalization and preprocessing will fail.")

    async def normalize_categories(self, categories: List[str]) -> Dict[str, List[str]]:
        """
        Groups identical categories using Gemini's semantic understanding.
        """
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is not configured.")

        prompt = CATEGORY_NORMALIZATION_PROMPT.format(categories=json.dumps(categories))

        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt}
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0,
                "maxOutputTokens": 8192
            }
        }

        try:
            url = f"{self.base_url}?key={self.api_key}"
            response = await self.client.post(url, json=payload)
            response.raise_for_status()
            
            data = response.json()
            
            try:
                output_text = data["candidates"][0]["content"]["parts"][0]["text"]
                if "```json" in output_text:
                    output_text = output_text.split("```json")[1].split("```")[0].strip()
                elif "```" in output_text:
                    output_text = output_text.split("```")[1].split("```")[0].strip()
                
                parsed = json.loads(output_text.strip())
                return parsed
            except (KeyError, IndexError, json.JSONDecodeError) as e:
                logger.error(f"Failed to parse Gemini response: {str(e)}. Raw: {data}")
                return {}
                
        except Exception as e:
            logger.error(f"Error during Gemini category normalization: {str(e)}")
            raise

    async def preprocess_search(self, query: str, available_categories: List[str]) -> Dict[str, Any]:
        """
        Uses Gemini to extract category and expand the search query.
        Returns a fallback for standard search if the API call fails.
        """
        if not self.api_key:
            return {"categories": [], "expanded_query": query, "latency_ms": 0.0}

        prompt = SEARCH_PREPROCESS_PROMPT.format(
            categories=json.dumps(available_categories),
            query=query
        )

        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 500}
        }

        start_time = time.time()
        try:
            url = f"{self.base_url}?key={self.api_key}"
            response = await self.client.post(url, json=payload)
            response.raise_for_status()
            
            data = response.json()
            output_text = data["candidates"][0]["content"]["parts"][0]["text"]
            
            if "```json" in output_text:
                output_text = output_text.split("```json")[1].split("```")[0].strip()
            elif "```" in output_text:
                output_text = output_text.split("```")[1].split("```")[0].strip()
            
            parsed = json.loads(output_text.strip())
            latency_ms = (time.time() - start_time) * 1000
            
            # Filter and validate extracted categories
            extracted_cats = parsed.get("categories", [])
            if not isinstance(extracted_cats, list):
                extracted_cats = [extracted_cats] if extracted_cats else []
            
            valid_cats = [cat for cat in extracted_cats if cat in available_categories]
            logger.info(parsed)
            return {
                "categories": valid_cats,
                "expanded_query": parsed.get("expanded_query", query),
                "latency_ms": latency_ms
            }
        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            logger.error(f"Gemini preprocess_search failed (falling back to standard search): {str(e)}")
            return {"categories": [], "expanded_query": query, "latency_ms": latency_ms}

    async def close(self):
        await self.client.aclose()

gemini_service = GeminiService()
