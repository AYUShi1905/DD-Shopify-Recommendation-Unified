# Technical Specification: Unified Hybrid Recommendation Engine (Meilisearch Edition)

## 1. Executive Summary
This document outlines the transition from a "Pure Vector" search architecture (Qdrant-based) to a **Unified Hybrid Discovery Engine** using **Meilisearch**. This shift combines the linguistic precision of Lexical Search (keywords, SKUs, typos) with the conceptual intelligence of Semantic Search (AI-driven vectors).

The primary goal is to provide a "Production-Grade" experience for Shopify merchants that eliminates the "Cold Start" problem and ensures 100% product discovery coverage.

---

## 2. The Core Evolution: From Pure Vector to Hybrid
Currently, our system relies entirely on high-dimensional vectors. While "smart," this approach has critical blind spots that this new architecture resolves.

| Feature | Current (Qdrant) | New (Meilisearch Hybrid) |
| :--- | :--- | :--- |
| **Discovery Logic** | Semantic Similarity Only | **Lexical + Semantic (Hybrid)** |
| **New Products** | "Invisible" until vectorized | **Live instantly** via keywords |
| **Typo Tolerance** | Limited by Vector space | **Built-in** (Levenshtein Distance) |
| **Exact Matches** | Difficult (SKUs, Brands) | **Perfect** (Keyword matching) |
| **Stack Complexity** | High (Vector DB + Logic Layer) | **Low** (Unified Search & Vector DB) |

---

## 3. The "Cold Start" Strategy: Instant Availability
The biggest bottleneck in AI-driven e-commerce is the time it takes to vectorize data. Meilisearch allows us to decouple **Discovery** from **Vectorization**.

### The Flow:
1.  **Stage 1: Instant Ingestion (T=0ms):** When a merchant syncs a product, it is immediately indexed in Meilisearch with its Title, Description, and Metadata. It is now searchable by the customer via keyword matching.
2.  **Stage 2: Background Enrichment (T=500ms):** An asynchronous worker sends the product data to Jina AI.
3.  **Stage 3: Vector Update (T=1000ms):** Once the 768-dim vector is received, we perform a **Partial Update** to the Meilisearch document. 
4.  **Result:** The product "upgrades" from keyword-only discovery to full AI-powered hybrid discovery without ever being hidden from the storefront.

---

## 4. Discovery Pipeline Architecture
Meilisearch v1.6+ introduces a native hybrid search mechanism. Our discovery logic will evolve into a three-step process:

### Step 1: Hybrid Retrieval
We send a single query to Meilisearch with a `semanticRatio`.
*   **Formula:** `Hybrid Score = (Keyword Score * (1 - Ratio)) + (Vector Score * Ratio)`
*   **Behavior:** If a user searches for an exact brand (e.g., "Nike"), the Keyword score dominates. If they search for a concept (e.g., "warm summer evening outfit"), the Vector score dominates.

### Step 2: Neural Reranking (The Judge)
We take the Top 50 hybrid candidates and pass them to the **Jina Reranker v2**. This ensures that the most semantically relevant items are pushed to the very top, even if the keyword match was weak.

### Step 3: Business & Diversity Logic (MMR)
We apply **Maximal Marginal Relevance** to the final list to ensure the user doesn't see 10 identical t-shirts, but a diverse set of options across colors or styles.

---

## 5. Data Modeling: The Unified Schema
We will maintain our **Tri-tier Schema** but optimize it for Meilisearch’s document structure.

*   **Tier 1: Identity & Isolation:**
    *   `id`: Deterministic UUID (Store + Product).
    *   `store_id`: Filterable Attribute (Partition Key for Multi-tenancy).
*   **Tier 2: Search Core (The Hybrid Base):**
    *   `title`, `description`, `brand`, `tags`.
    *   `_vectors`: The 768-dim Jina AI embedding (Optional).
*   **Tier 3: Commerce Metadata (The Filter Layer):**
    *   Nested `metadata` object (Price, Color, Size, Availability) used for "Hard Filters" (e.g., `price < 50`).

---

## 6. Personalization: User Interest Vectors
To replace Qdrant's `Recommend` API, we will implement **Client-side Vector Averaging**:
1.  Retrieve vectors for the user's `Viewed`, `Cart`, and `Purchased` items.
2.  Apply weights (1x, 3x, 5x) and calculate the **Mean Vector** in our Python service.
3.  Execute a `vector` search in Meilisearch using this "User Interest Vector" combined with merchant-defined filters.

---

## 7. Merchant Control & Tuning
This architecture gives us a "Control Panel" we can eventually expose to Shopify merchants:
*   **Search Flavor:** A slider to adjust the `semanticRatio`.
    *   *Technical Store:* 0.2 Semantic / 0.8 Lexical.
    *   *Boutique Store:* 0.8 Semantic / 0.2 Lexical.
*   **Typo Tolerance:** Toggle-able settings for how "forgiving" the search should be.

---

## 8. Implementation Roadmap (High-Level)
1.  **Service Layer Expansion:** Create `MeilisearchService` to handle index settings and hybrid queries.
2.  **Migration Layer:** Script to move data from Qdrant to Meilisearch (or a clean re-sync).
3.  **Pipeline Update:** Refactor `DiscoveryService` to utilize the new Hybrid Retrieval + Reranker flow.
4.  **Worker Logic:** Implement the "Keyword First, Vector Later" async ingestion pipeline.
