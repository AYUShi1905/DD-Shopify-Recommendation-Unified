# Unified Shopify Recommendation Engine
## Project Overview & Technical Vision

### 1. The Vision
The **Unified Shopify Recommendation Engine** is an enterprise-grade AI discovery and personalization platform engineered for Shopify stores. The system pairs the speed of instant lexical search with the intelligence of vector-based deep learning, using a **Dual-Engine Architecture**:

1. **Instant Search (Meilisearch):** Lightning-fast (<10ms), typo-tolerant keyword search, search-as-you-type, and real-time faceted catalog filtering.
2. **Intelligent Personalization & Discovery (Qdrant + Google GenAI):** High-dimensional vector similarity for weighted shopper interaction history, product-to-product similarities, and "Complete the Look" complementary matching.

---

### 2. Core Capabilities
The platform provides merchants with three high-performance storefront capabilities:

*   **Storefront Search:** Typo-tolerant catalog search with instant prefix matching, attribute filtering (price, color, size, availability), and deterministic ranking.
*   **Similar Products:** Identifies and displays conceptually and stylistically related items based on a target product's 768-dimensional Google GenAI vector representation.
*   **Personalized Recommendations:** Generates unique product recommendations for every shopper by computing a weighted intent vector from customer interactions (Purchases: 5.0x, Cart Additions: 3.0x, Views: 1.0x).
*   **Complementary Products ("Complete the Look"):** Discovers cross-category complementary accessories and pairings while avoiding category redundancy.
*   **Catalog Diversity (MMR):** Employs Maximal Marginal Relevance locally in NumPy to ensure recommendation carousels are varied and avoid repetitive items.

---

### 3. Dual-Engine Architecture: Best Tool for the Job
Rather than forcing one database to handle conflicting query patterns, the platform cleanly delegates responsibilities:

```mermaid
graph TD
    Storefront[Shopify Storefront] --> API[FastAPI Application]

    subgraph Search_Domain [Search Domain: Meilisearch]
        API -->|POST /search - Typo-tolerant keyword search| Meili[(Meilisearch Engine)]
        Meili -->|<10ms Response| Storefront
    end

    subgraph Recommendation_Domain [Recommendation Domain: Qdrant]
        API -->|POST /recommend - Weighted Intent Vectors| Qdrant[(Qdrant Vector DB)]
        API -->|POST /similar - Product Vector Similarity| Qdrant
        API -->|POST /complementary - Cross-Category Grouping| Qdrant
        Qdrant -->|<40ms Response| Storefront
    end

    subgraph AI_Embeddings [Embedding Layer: LangChain + Google GenAI]
        Ingest[Sync Service] -->|gemini-embedding-001| GoogleEmbed[Google Generative AI]
        GoogleEmbed -->|768-dim Text Vectors| Ingest
    end
```

---

### 4. Data Modeling: The Tri-Tier Schema Standard
To guarantee multi-tenant security and high performance, all product data follows a structured tri-tier design:

#### A. Core Identity
*   `store_id`: Mandatory tenant partition key. Guarantees absolute data separation across stores.
*   `product_id`: Unique identifier for the product within the merchant's catalog.

#### B. Search Core (Text Vector Basis)
Textual attributes vectorized into a 768-dimensional space via Google GenAI (`gemini-embedding-001`):
*   `title`, `description`, `brand`, `category`, and `tags`.

#### C. Commerce Metadata (Nested Filter Basis)
Structured attributes used for real-time storefront filtering without cluttering the search core:
*   **Numeric:** `price`, `discount`, `rating`, `weight`.
*   **Categorical:** `color`, `size`, `material`, `gender`, `age_group`, `season`, `collection`.
*   **State:** `is_available`.

---

### 5. Architectural Highlights
*   **Google GenAI Embeddings:** Powered by `models/gemini-embedding-001` via `langchain-google-genai`, configured with 768 output dimensions to match the Qdrant schema natively.
*   **Sub-10ms Storefront Search:** Direct Meilisearch querying without blocking external LLM hops or neural reranker latency.
*   **Multi-tenant Isolation:** Enforced via mandatory `store_id` partition keys across both Qdrant and Meilisearch.
*   **Unified Dual-Write Ingestion:** A single `/sync/{store_id}/products` endpoint synchronizes catalog updates to both search and vector stores in parallel.
