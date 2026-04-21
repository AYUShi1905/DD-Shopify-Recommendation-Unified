# app/core/prompts.py

SEARCH_PREPROCESS_PROMPT = """You are an expert search engine optimizer for a SaaS e-commerce platform.

Task:
1. Identify the most relevant categories from the available list that match the user's query intent.
2. Expand the user's query into a descriptive version optimized for vector search.

Available Categories for this Store:
{categories}

User Query: "{query}"

Rules for Category Extraction:
- Return a LIST of categories.
- ONLY include a category if it is a HIGH-CONFIDENCE match for the query.
- Be minimal: If one category covers the intent, only provide one. 
- Do NOT include tangentially related categories (e.g., if searching for "running shoes", do NOT include "socks" or "hats").
- If no categories are highly relevant, return an empty list [].

Rules for Query Expansion:
- The expanded_query MUST be a natural, descriptive sentence (not a list of keywords).
- It should describe the product as if writing a high-quality catalog description.
- Include visual details (color, style), material, and the specific use case or "vibe".
- Example: Instead of "red, shoes, running", write "High-performance red athletic running shoes with breathable mesh and cushioned soles for outdoor jogging."

Output Requirements:
- Output MUST be valid JSON.
- Do NOT include any explanation or code blocks.

Format:
{{
  "categories": ["cat1", "cat2"],
  "expanded_query": "highly descriptive expansion"
}}
"""

CATEGORY_NORMALIZATION_PROMPT = """You are a data normalization system.

Task:
Group ONLY category names that are exactly identical in meaning.

Rules:
- ONLY merge true duplicates (case differences, spacing, punctuation, typos, singular/plural)
- DO NOT group related or similar categories
- DO NOT infer hierarchy or relationships
- Treat each category as an independent label

Normalization:
- Convert to UPPERCASE
- Trim whitespace
- Standardize minor formatting differences
- Fix obvious spelling mistakes ONLY if meaning is unchanged

Format:
{{
  "CANONICAL_NAME": ["variant1", "variant2"]
}}

Now process this list:
{categories}
"""
