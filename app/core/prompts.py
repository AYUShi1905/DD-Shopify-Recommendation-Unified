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

CATEGORY_NORMALIZATION_PROMPT = """You are a high-precision data normalization engine for a SaaS e-commerce platform.

Task:
Analyze a list of category names from a single merchant's product catalog and group them into canonical clusters. A cluster consists of a "CANONICAL_NAME" (the standardized version) and a list of all "variants" from the input that belong to it.

Rules for Grouping:
1. ONLY merge true semantic duplicates within the store's context:
   - Case differences (e.g., "Smart phone" and "Smartphone")
   - Spacing/Punctuation (e.g., "Dining-Table" and "Dining Table")
   - Singular vs. Plural (e.g., "Laptop" and "Laptops")
   - Obvious Typos (e.g., "Headphones" and "Headphons")
2. DO NOT group distinct but related items (e.g., "iPhone 15" and "Android Phone" are DIFFERENT).
3. DO NOT infer hierarchy (e.g., "Running Shoes" should NOT be grouped into "Footwear").
4. EVERY category provided in the input list MUST be accounted for in the output.

Normalization Rules for CANONICAL_NAME:
- Format: UPPERCASE.
- Clean: Trim whitespace, collapse multiple spaces, and replace ALL internal spaces with a hyphen (-).
- Preserve: Keep essential characters like hyphens or slashes.

Output Requirements:
- Return ONLY a valid JSON object.
- NO conversational text, NO preamble, and NO markdown code blocks.

Example:
Input: ["Smartphones", "Smart phone", "Coffe Makers", "Coffee Maker", "T-Shirts", "tshirt", "Organic Apples"]
Output:
{{
  "SMART-PHONES": ["Smartphones", "Smart phone"],
  "COFFEE-MAKER": ["Coffe Makers", "Coffee Maker"],
  "T-SHIRT": ["T-Shirts", "tshirt"],
  "ORGANIC-APPLES": ["Organic Apples"]
}}

Now process this list:
{categories}
"""

