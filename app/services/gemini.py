import httpx
import logging
import json
from typing import List, Dict
from core.config import settings

logger = logging.getLogger(__name__)

class GeminiService:
    """
    Handles category normalization and grouping via Google Gemini AI.
    """
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.model = settings.GEMINI_MODEL
        # The URL in tp2.py was: https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-lite-preview:generateContent?key={API_KEY}
        self.base_url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        
        self.client = httpx.AsyncClient(timeout=60.0)
        
        if not self.api_key:
            logger.warning("GEMINI_API_KEY is not set. Category normalization will fail.")

    async def normalize_categories(self, categories: List[str]) -> Dict[str, List[str]]:
        """
        Groups identical categories using Gemini's semantic understanding.
        """
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is not configured.")

        prompt = f"""You are a data normalization system.

Task:
Group ONLY category names that are exactly identical in meaning.

Rules:
- ONLY merge true duplicates (case differences, spacing, punctuation, typos, singular/plural)
- DO NOT group related or similar categories
- DO NOT infer hierarchy or relationships
- Treat each category as an independent label
- Do NOT assume any specific domain (e.g., clothing, electronics, grocery)

Normalization:
- Convert to UPPERCASE
- Trim whitespace
- Standardize minor formatting differences (e.g., extra spaces, hyphens)
- Fix obvious spelling mistakes ONLY if meaning is unchanged

Strict Matching Constraint:
- Two categories should be grouped ONLY if they are equivalent after normalization
- If there is any ambiguity, DO NOT group them

Output Requirements (VERY IMPORTANT):
- Output MUST be valid JSON
- Output MUST start with {{ and end with }}
- Use double quotes only (")
- Do NOT include trailing commas
- Do NOT include comments
- Do NOT include any explanation or extra text
- Do NOT wrap output in ``` or code blocks
- Each key must map to an array of its variants
- Include ONLY groups where duplicates exist
- If no duplicates exist, return {{}}

Format:
{{
  "CANONICAL_NAME": ["variant1", "variant2"]
}}

Now process this list:

{json.dumps(categories)}
"""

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
            
            # Extract text safely (consistent with tp2.py)
            try:
                output_text = data["candidates"][0]["content"]["parts"][0]["text"]
                # Sometimes LLMs might still wrap in code blocks despite instructions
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

    async def close(self):
        await self.client.aclose()

gemini_service = GeminiService()
