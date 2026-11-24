# Unified Shopify Recommendation Engine

An AI-driven product discovery and personalization platform for Shopify, powered by a **Dual-Engine Architecture**: **Meilisearch** for instant, typo-tolerant storefront keyword search, and **Qdrant** paired with **Google Generative AI embeddings** for personalized vector recommendations.

---

## Core Capabilities

- **Instant Storefront Search (<10ms):** Sub-10ms prefix search, typo tolerance, and faceted filtering powered by Meilisearch. [View API Specs](00_docs/api_endpoints.md#1-storefront-search)
- **Personalized Recommendations:** Computes a weighted "User Interest Vector" from customer interaction history (Purchases: 5x, Cart: 3x, Views: 1x). [View API Specs](00_docs/api_endpoints.md#2-personalization--recommendation-engine-recommend)
- **Similar Products:** Discovers stylistically related items based on 768-dimensional Google GenAI vectors in Qdrant. [View API Specs](00_docs/api_endpoints.md#similar-products)
- **Complementary Products ("Complete the Look"):** Cross-category vector matching to recommend complementary pairings (e.g., matching a blazer with chinos and shoes).
- **Diversity Re-Ranking (MMR):** Employs Maximal Marginal Relevance locally via NumPy to prevent repetitive recommendation carousels.
- **Tenant Isolation:** Enforces strict data separation via mandatory `store_id` partition keys across all engines.

---

## Architecture Overview

```mermaid
graph TD
    subgraph Shopify_Store [Shopify Storefront & Admin]
        Store[Merchant / Shopper]
    end

    subgraph FastAPI_Application [FastAPI Application]
        Sync[Sync API]
        Search[Search API]
        Recommend[Recommend API]
        Indexer[Indexer Service]
        Discovery[Discovery Service]
        Recommender[Recommender Service]
        Embeddings[Embedding Service: LangChain]
    end

    subgraph Search_Engine [Search Engine: Meilisearch]
        Meili[(Meilisearch Catalog Index)]
    end

    subgraph Vector_DB [Vector Database: Qdrant]
        Collection[(Qdrant Shared Collection)]
        TenantIndex[[Tenant Partition Key: store_id]]
    end

    subgraph External_AI [External AI Services]
        GoogleAI((Google GenAI API: gemini-embedding-001))
    end

    Store -->|Ingest Catalog| Sync
    Store -->|Keyword Search| Search
    Store -->|Interaction History| Recommend

    Sync --> Indexer
    Search --> Discovery
    Recommend --> Recommender

    Indexer -->|Batch Vectorization| Embeddings
    Embeddings -->|Async REST aembed_documents| GoogleAI
    Indexer -->|Sync Search Documents| Meili
    Indexer -->|Upsert Vectors & Payload| Collection

    Discovery -->|Faceted Text Search| Meili
    Discovery -->|Similar & Complementary Queries| Collection
    Recommender -->|Weighted Intent Vector + MMR| Collection

    Collection --- TenantIndex
```

---

## Comprehensive Documentation

For detailed technical specifications and architectural deep dives, refer to the following:

- **[Project Overview](00_docs/project_overview.md):** High-level vision and dual-engine capabilities.
- **[System Architecture](00_docs/system_arch.md):** Deep dive into components, dual-write ingestion, and personalization math.
- **[API Endpoint Specifications](00_docs/api_endpoints.md):** Complete request/response schemas for all service endpoints.
- **[Architectural Diagrams](00_docs/diagrams.md):** Sequence and component diagrams illustrating system flows.
- **[Coding Standards](00_docs/coding_standards.md):** Guidelines for contributors and maintainers.
- **[Merchant Guide](00_docs/guide.md):** Data quality guidelines for Shopify merchants.

---

## Configuration

Environment variables should be configured in an `app/.env` file:

```env
# Qdrant Vector Database
QDRANT_URL=http://localhost:6333
QDRANT_API_KEY=your_qdrant_api_key_here
COLLECTION_NAME=Shopify-recommendation-unified

# Meilisearch (Storefront Search)
MEILI_URL=http://localhost:7700
MEILI_API_KEY=your_meilisearch_api_key_here

# Google Gemini AI (LangChain Embeddings)
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_EMBEDDING_MODEL=models/gemini-embedding-001

# Admin Configuration
ADMIN_API_KEY=admin_secret_key

# Recommendation Weights
WEIGHT_VIEW=1.0
WEIGHT_CART=3.0
WEIGHT_PURCHASE=5.0

# Rate Limiting (Tenant-Only)
RATE_LIMIT_STOREFRONT=300/minute
RATE_LIMIT_SYNC=20/minute

# System Configuration
VECTOR_DIMENSION=768
TOP_K=10
```

---

## Installation & Setup

1. **Clone Repository:**
   ```bash
   git clone https://github.com/your-repo/dd-shopify-recommendation-unified.git
   cd dd-shopify-recommendation-unified/app
   ```

2. **Environment Setup:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Initialize Indexes (First-time setup):**
   ```bash
   python migrate_indexes.py
   ```

4. **Run Application:**
   ```bash
   python main.py
   ```

5. **Qdrant Keep-Alive / Testing Utility:**
   You can run the keep-alive script to verify vector database connectivity and similarity retrieval:
   ```bash
   python ping_qdrant.py --store-id <store_id> --product-id <product_id> --limit 5
   ```

6. **Interactive API Documentation:**
   Swagger UI is available at `http://localhost:8000/docs`.
