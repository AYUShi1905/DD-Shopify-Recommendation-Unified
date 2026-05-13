# Research Note: Meilisearch & Hybrid Recommendation Strategy

This document summarizes the research and architectural discussion regarding the use of **Meilisearch** for building scalable **Recommendation Engines**, specifically addressing the challenge of partial embedding coverage.

---

## 1. What is Meilisearch?
Meilisearch is an open-source, lightning-fast search engine written in **Rust**. 

### Core Purpose:
*   **Search-as-you-type:** Designed for instant feedback (under 50ms).
*   **Developer Experience:** Simple API, sensible defaults, and easy setup.
*   **Relevance:** Built-in typo tolerance, synonyms, and customizable ranking rules.

### Why choose Meilisearch?
*   **Over Elasticsearch:** Much easier to configure; requires fewer resources (RAM/CPU) for typical web search.
*   **Over Algolia:** Open-source and self-hosted (no "per-search" costs and better data privacy).

---

## 2. The "Partial Embedding" Problem
In large-scale recommendation systems, generating embeddings (vectors) for 100% of the data is often impossible or impractical due to:
1.  **Cost:** LLM APIs (like OpenAI) can be expensive for millions of items.
2.  **Compute:** Generating vectors locally takes significant time/power.
3.  **Cold Start:** New items are added constantly and might not have embeddings yet.

### The Impact:
If you rely **only** on Vector Search, items without embeddings will never be recommended, creating a "data silo."

---

## 3. The Solution: Hybrid Search
Hybrid search combines two different retrieval methods to ensure 100% coverage.

| Method | Type | Strength | Requirement |
| :--- | :--- | :--- | :--- |
| **Lexical Search** | Keyword-based | Matches exact names, IDs, categories, and tags. | Clean Metadata |
| **Semantic Search** | Vector-based | Matches "meaning" and "intent" (e.g., "fitness" matches "gym"). | Embeddings |

### How it works in Meilisearch:
Meilisearch uses a **Unified Storage** model. You don't need a separate Vector Database. You store your metadata and your vectors in the same index.

#### The `semanticRatio`:
When searching, you can tune the balance:
*   `semanticRatio: 1.0` (Pure Vector)
*   `semanticRatio: 0.0` (Pure Keyword)
*   `semanticRatio: 0.5` (**Hybrid Recommendation**) - This merges results from both methods into a single ranked list.

---

## 4. How it Helps in Recommendation Tasks
A recommendation engine built on Meilisearch is more robust because it handles the "real world" of data.

### A. Solving the Cold Start
When a new item is added but doesn't have an embedding yet, Meilisearch can still recommend it based on its **Category** or **Keywords**. Once the embedding is generated, its "semantic" relevance kicks in automatically.

### B. Fallback Mechanism
If a user is looking at an obscure item that doesn't have a semantic neighbor, the system falls back to metadata matching (e.g., "More items in this Price Range") without the code breaking.

### C. Balanced Relevance
Pure vector recommendations can sometimes be "too broad." 
*   *Example:* Searching for "Red Apple" might return "Green Pear" (semantically similar fruit).
*   *Hybrid Benefit:* Hybrid search ensures "Red" and "Apple" are weighted heavily, keeping the recommendation grounded in the specific product attributes.

---

## 5. Architectural Implementation
To avoid "Dual Storage," the recommended flow is:

1.  **Primary DB (MongoDB):** Stores the raw data.
2.  **Meilisearch Index:** 
    *   `id`: Unique Identifier.
    *   `metadata`: Title, Price, Description, Category.
    *   `_vectors`: The embedding (optional field).
3.  **Orchestrator:** 
    *   A simple worker checks MongoDB for items missing vectors.
    *   It generates the vector and performs a **Partial Update** to the Meilisearch document.
    *   The Search API remains the same regardless of whether the vector exists yet or not.

---
*Created on: May 7, 2026*
