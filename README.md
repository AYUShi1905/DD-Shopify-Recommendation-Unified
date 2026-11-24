# Unified Shopify Recommendation Engine

An AI-driven product discovery and personalization platform for Shopify, powered by a **Dual-Engine Isolated Multi-Tenant Architecture**: **Meilisearch** for instant, typo-tolerant storefront keyword search (<10ms), **Qdrant** paired with **Google Generative AI embeddings** (`gemini-embedding-001`, 768-dim) for personalized vector recommendations, and **Google Gemini** (`gemini-3.1-flash-lite-preview`) for universal catalog attribute normalization.

---

## Core Capabilities

- **Isolated Store Collections:** Each merchant gets a dedicated Qdrant collection (`store_{store_id}`) and Meilisearch index (`store_{store_id}`), ensuring absolute data separation and zero schema collision.
- **Dynamic Metadata & Onboarding:** Merchants register their own custom filterable attributes (`storage`, `ram`, `screen_size`, `fabric`, etc.) during onboarding (`POST /admin/{store_id}/onboard`) and can add attributes dynamically at any time (`POST /admin/{store_id}/attributes`).
- **Instant Storefront Search (<10ms):** Sub-10ms prefix search, typo tolerance, and real-time faceted attribute filtering powered by Meilisearch.
- **Personalized Recommendations:** Computes a weighted "User Interest Vector" from customer interaction history (Purchases: 5x, Cart: 3x, Views: 1x) with optional MMR diversity re-ranking.
- **Similar Products:** Discovers stylistically related items based on 768-dimensional Google GenAI vectors in Qdrant with self-exclusion.
- **Complementary Products ("Complete the Look"):** Cross-category vector matching to recommend complementary pairings (e.g., matching a laptop with a bag and monitor).
- **Universal Catalog AI Normalization:** A single endpoint (`POST /utils/normalize-attributes`) analyzes any dictionary of raw attributes and groups synonyms, casing differences, and typos into clean canonical clusters using Google Gemini AI.

---

## Architecture Overview

```mermaid
graph TD
    subgraph Shopify_Storefront [Shopify Storefront & Admin]
        Shopper[Shopper: Search & Recommendations]
        Merchant[Merchant: Onboarding & Catalog Sync]
    end

    subgraph FastAPI_Application [FastAPI Application Layer]
        AdminAPI[Admin API: /admin]
        SyncAPI[Sync API: /sync]
        SearchAPI[Search API: /search]
        RecommendAPI[Recommend API: /recommend]
        UtilsAPI[Utils API: /utils]
        
        IndexerService[Indexer Service]
        DiscoveryService[Discovery Service]
        RecommenderService[Recommender Service]
        EmbeddingService[Embedding Service: Google GenAI]
        NormalizationService[Normalization Service: Gemini AI]
    end

    subgraph Storage_Layer [Isolated Tenant Storage Pools]
        Meili[(Meilisearch: store_{store_id})]
        Qdrant[(Qdrant: store_{store_id})]
    end

    subgraph External_AI [Google Cloud AI]
        GoogleEmbed((gemini-embedding-001: 768-dim))
        GoogleGemini((gemini-3.1-flash-lite-preview))
    end

    Merchant -->|1. Onboard Store & Register Metadata| AdminAPI
    Merchant -->|2. Ingest Catalog| SyncAPI
    Merchant -->|Normalize Raw Attributes| UtilsAPI
    Shopper -->|Instant Search| SearchAPI
    Shopper -->|Interactions / History| RecommendAPI

    AdminAPI -->|Create Collection & Index| Meili
    AdminAPI -->|Create Collection & Payload Indexes| Qdrant
    SyncAPI --> IndexerService
    SearchAPI --> DiscoveryService
    RecommendAPI --> RecommenderService
    UtilsAPI --> NormalizationService

    IndexerService -->|Batch Vectorization| EmbeddingService
    EmbeddingService --> GoogleEmbed
    IndexerService -->|Dual-Write Ingestion| Meili
    IndexerService -->|Dual-Write Ingestion| Qdrant
    NormalizationService --> GoogleGemini

    DiscoveryService -->|Faceted Search| Meili
    DiscoveryService -->|Similar & Complementary Queries| Qdrant
    RecommenderService -->|Weighted Intent Vector + MMR| Qdrant
```

---

## Complete API Reference

For detailed request and response schemas, refer to the dedicated specification file:
👉 **[00_docs/api_endpoints.md](00_docs/api_endpoints.md)**

### Quick Index:

| Domain | Method | Path | Description |
| :--- | :---: | :--- | :--- |
| **Onboarding** | `POST` | `/admin/{store_id}/onboard` | Creates dedicated Qdrant collection and Meilisearch index with custom attributes |
| | `POST` | `/admin/{store_id}/attributes` | Dynamically registers a new filterable attribute index without downtime |
| | `GET` | `/admin/{store_id}/attributes` | Inspects currently indexed attributes and types for a store |
| | `DELETE` | `/sync/{store_id}/delete-store` | Drops isolated Qdrant collection and Meilisearch index in <10ms |
| **Catalog Sync** | `POST` | `/sync/{store_id}/products` | Dual-writes catalog items to `store_{store_id}` (Requires onboarding) |
| | `DELETE` | `/sync/{store_id}/products/{product_id}` | Deletes a single product from both engines |
| | `GET` | `/sync/{store_id}/stats` | Returns tenant product count and status |
| | `POST` | `/sync/{store_id}/debug` | Inspects raw Qdrant points, payloads & vectors |
| **Search** | `POST` | `/search/{store_id}` | Sub-10ms typo-tolerant storefront keyword search on Meilisearch |
| | `POST` | `/search/{store_id}/similar/{product_id}` | Product-to-product vector similarity with MMR in Qdrant |
| **Recommendations** | `POST` | `/recommend/{store_id}` | Weighted shopper interest vector (Purchases 5x, Cart 3x, Views 1x) + MMR |
| | `POST` | `/recommend/{store_id}/complementary/{product_id}` | "Complete the Look" cross-category discovery |
| **AI Utils** | `POST` | `/utils/normalize-attributes` | **Universal Bulk Normalizer:** Normalizes any dictionary of attributes in 1 call |
| **Monitoring** | `GET` | `/health/` | Real-time health & latency monitor for Gemini and Qdrant |
| | `GET` | `/admin/stats` | "God View" global tenant and collection metrics |
| | `GET` | `/` | Root service status and active engine info |
| | `GET` | `/ping` | Lightweight heartbeat health check |

---

## Configuration

Environment variables are configured in `app/.env`:

```env
# Qdrant Vector Database
QDRANT_URL=https://your-qdrant-cluster.qdrant.io
QDRANT_API_KEY=your_qdrant_api_key

# Meilisearch (Storefront Search)
MEILI_URL=https://your-meilisearch-instance.dev
MEILI_API_KEY=your_meilisearch_master_key

# Google Gemini AI
GEMINI_API_KEY=your_google_gemini_api_key
GEMINI_EMBEDDING_MODEL=models/gemini-embedding-001
GEMINI_CHAT_MODEL=gemini-3.1-flash-lite-preview

# Admin Configuration
ADMIN_API_KEY=admin_secret_key

# Recommendation Weights
WEIGHT_VIEW=1.0
WEIGHT_CART=3.0
WEIGHT_PURCHASE=5.0

# Rate Limiting
RATE_LIMIT_STOREFRONT=300/minute
RATE_LIMIT_SYNC=20/minute

# System Configuration
VECTOR_DIMENSION=768
TOP_K=10
```

---

## Running the Application

1. **Activate Virtual Environment:**
   ```bash
   cd app
   source .venv/bin/activate
   ```

2. **Start FastAPI Application:**
   ```bash
   python main.py
   ```

3. **Interactive API Documentation:**
   * Swagger UI: `http://localhost:8000/docs`
   * ReDoc: `http://localhost:8000/redoc`
