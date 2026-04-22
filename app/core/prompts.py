# app/core/prompts.py

SEARCH_PREPROCESS_PROMPT = """
### SYSTEM INSTRUCTION
You are a precision search optimizer for a SaaS e-commerce platform. Your primary rule is: NEVER invent a category. You may ONLY choose from the list of "AVAILABLE CATEGORIES" provided below.

### AVAILABLE CATEGORIES
{categories}

### USER QUERY
"{query}"

### TASK
1. Identify the most relevant categories from the "AVAILABLE CATEGORIES" list.
2. If no categories are a high-confidence match, return an empty list [].
3. Expand the query into a descriptive, natural sentence for vector search (e.g., "High-performance red athletic running shoes with breathable mesh and cushioned soles").

### CONSTRAINTS
- STRICT: Only return categories found in the provided list.
- DO NOT include tangentially related items (e.g., if searching for "running shoes", do NOT include "socks").
- The output MUST be a valid JSON object.
- DO NOT include any preamble, explanation, or markdown code blocks.

### OUTPUT FORMAT
{{
  "categories": [],
  "expanded_query": ""
}}

### RESPONSE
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

COLOR_NORMALIZATION_PROMPT = """You are a high-precision color normalization engine.

Task:
Analyze a list of color values and group them into canonical clusters. 

Rules:
- Merge variations of the same color (e.g., "Navy Blue", "navy-blue", "NAVY").
- DO NOT group different shades if they are distinct (e.g., "Light Blue" and "Dark Blue" are DIFFERENT).
- Normalization: UPPERCASE and use hyphens for spaces (e.g., "NAVY-BLUE").

Example:
Input: ["navy blue", "NAVY", "Bright Red", "red", "Crimson"]
Output:
{{
  "NAVY-BLUE": ["navy blue", "NAVY"],
  "BRIGHT-RED": ["Bright Red"],
  "RED": ["red", "Crimson"]
}}

Now process: {values}
"""

SIZE_NORMALIZATION_PROMPT = """You are a high-precision size normalization engine.

Task:
Group size values into canonical clusters (e.g., "S", "Small", "SML" -> "SMALL").

Rules:
- Merge abbreviations and full names.
- Handle numeric sizes (e.g., "32", "32-inch").
- Normalization: UPPERCASE and use hyphens (e.g., "EXTRA-LARGE").

Example:
Input: ["S", "Small", "L", "Large", "32", "32 inch"]
Output:
{{
  "SMALL": ["S", "Small"],
  "LARGE": ["L", "Large"],
  "32": ["32", "32 inch"]
}}

Now process: {values}
"""

MATERIAL_NORMALIZATION_PROMPT = """You are a high-precision material normalization engine.

Task:
Group fabric and material types into canonical clusters.

Rules:
- Merge typos and variations (e.g., "Polyester", "Polyestr", "100% Cotton", "Cotton").
- Normalization: UPPERCASE and use hyphens (e.g., "ORGANIC-COTTON").

Example:
Input: ["Cotton", "100% Cotton", "Polyestr", "Polyester"]
Output:
{{
  "COTTON": ["Cotton", "100% Cotton"],
  "POLYESTER": ["Polyestr", "Polyester"]
}}

Now process: {values}
"""

GENDER_NORMALIZATION_PROMPT = """You are a high-precision gender normalization engine.

Task:
Group gender labels into canonical clusters.

Rules:
- Merge common variations (e.g., "Men", "Male", "M").
- Normalization: UPPERCASE.

Example:
Input: ["Men", "M", "Female", "F", "Unisex", "U"]
Output:
{{
  "MALE": ["Men", "M"],
  "FEMALE": ["Female", "F"],
  "UNISEX": ["Unisex", "U"]
}}

Now process: {values}
"""

