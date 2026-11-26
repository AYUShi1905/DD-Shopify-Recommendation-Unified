# System Architecture: Unified Shopify Recommendation Engine

This document provides a deep dive into the technical architecture, component interactions, and data processing logic of the **Unified Shopify Recommendation Engine**.

---

## 1. High-Level Architecture
The system is built as a high-performance microservice designed for real-time e-commerce personalization and discovery.

```mermaid
graph TD
    subgraph Shopify_Storefront [Shopify Storefront & Admin]
        Shopper[Shopper / Client]
        Merchant[Merchant Admin]
    end

    subgraph FastAPI_Application [FastAPI Application Layer]
        SyncAPI[Sync API: /sync]
        SearchAPI[Search API: /search]
        RecommendAPI[Recommend API: /recommend]
        AdminAPI[Admin API: /admin]
        HealthAPI[Health API: /health]
        
        IndexerService[Indexer Service]
        DiscoveryService[Discovery Service]
        RecommenderService[Recommender Service]
        EmbeddingService[Embedding Service: LangChain]
    end

    subgraph Storage_Layer [Dual Storage Engines]
        Meili[(Meilisearch Engine)]
        Qdrant[(Qdrant Vector Database)]
    end

    subgraph External_AI [External AI Services]
        GoogleAI((Google GenAI API: gemini-embedding-001))
    end

    Merchant -->|Ingest Catalog| SyncAPI
    Shopper -->|Search Queries| SearchAPI
    Shopper -->|Interactions / History| RecommendAPI

    SyncAPI --> IndexerService
    SearchAPI --> DiscoveryService
    RecommendAPI --> RecommenderService

    IndexerService -->|Batch Text Vectorization| EmbeddingService
    EmbeddingService -->|LangChain Async Embeddings| GoogleAI
    IndexerService -->|Sync Search Payload| Meili
    IndexerService -->|Upsert Vectors & Payload| Qdrant

    DiscoveryService -->|Faceted Text Search| Meili
    DiscoveryService -->|Similar & Complementary Queries| Qdrant
    RecommenderService -->|Weighted RecommendQuery| Qdrant
```

### Core Components
1. **FastAPI Application:** High-performance async web framework handling request validation, tenant rate limiting, and business logic routing.
2. **Embedding Service:** Powered by `langchain-google-genai` using Google's `gemini-embedding-001` model to generate 768-dimensional text embeddings for Qdrant.
3. **Meilisearch Engine:** Dedicated search engine delivering sub-10ms keyword search, typo tolerance, prefix matching, and faceted filtering.
4. **Qdrant Vector Database:** Manages high-dimensional vectors and structured payload metadata, powering similarity queries and weighted user recommendations via native `RecommendQuery` APIs.

---

## 2. Standardized Async Dual-Write Ingestion Pipeline
Catalog ingestion is decoupled from the HTTP request lifecycle via **Redis + `arq`** (`app/services/queue.py` + `app/worker.py`):

```mermaid
sequenceDiagram
    autonumber
    participant Merchant
    participant API as FastAPI (/sync/{store_id}/products)
    participant Redis as Redis (arq + Sync Status)
    participant Worker as arq Worker (worker.py)
    participant Embed as Embedding Service (Google GenAI)
    participant Meili as Meilisearch
    participant Qdrant as Qdrant VDB

    Merchant->>API: POST /sync/{store_id}/products (Tri-tier JSON)
    API->>Redis: Create sync:{store_id}:{sync_id} + enqueue 50-item batches
    API-->>Merchant: 202 Accepted (sync_id, total_batches, total_products)

    loop Per 50-product batch
        Worker->>Redis: Dequeue batch + MGET delete tombstones
        Worker->>Embed: Batch vectorization (aembed_documents)
        Embed-->>Worker: 768-dim Vectors

        par Dual-Write Persistence
            Worker->>Meili: Add Documents (Payload + Primary Key)
            Worker->>Qdrant: Upsert Points (Deterministic UUID, Vectors, Nested Metadata)
        end

        Worker->>Redis: HINCRBY completed_batches, synced_products
    end
```

1. **50-Product Batch Chunking:** Incoming payloads are split into 50-product `arq` jobs under a single parent `sync_id` so Redis payloads stay small and failed batches retry independently (`ARQ_MAX_TRIES = 3`).
2. **Deterministic Identity:** Product IDs are mapped to deterministic UUID5s using `store_id` and `product_id`.
3. **Delete Tombstones:** `DELETE /sync/{store_id}/products/{product_id}` writes a short-TTL timestamp in Redis so in-flight batches enqueued prior to deletion skip resurrecting deleted items.
4. **Google Vectorization & Normalized Metadata:** Vectors are computed asynchronously in batches via `aembed_documents`; metadata lists are trimmed, lowercased, and deduplicated.
5. **Dual-Write & Rollback:** Products are written to Meilisearch and Qdrant, rolling back Meilisearch if Qdrant fails.
6. **Status Polling:** Callers poll `GET /sync/{store_id}/status/{sync_id}` (`queued`, `processing`, `completed`, `partial_failure`, `failed`).

---

## 3. Storefront Search Pipeline (Meilisearch)
Storefront search is optimized for instant customer response times without external API hops:

* **Typo Tolerance:** Handles customer spelling mistakes out of the box (e.g., "snakers" → "sneakers").
* **Prefix Search:** Delivers search-as-you-type completions as the user enters characters.
* **Faceted Filtering:** Filters by price ranges, colors, sizes, and stock availability directly in Meilisearch syntax.
* **Latency Profile:** Typically under 10ms.

---

## 4. Personalization & Recommendation Pipeline (Qdrant)
The recommendation system calculates a **User Interest Vector** by applying business weights to historical shopper interactions:

### Interaction Weights
* **Purchased (High Intent):** 5.0x Weight
* **Added to Cart (Medium Intent):** 3.0x Weight
* **Viewed (General Interest):** 1.0x Weight

### Vector Search Flow
1. **ID Pre-Validation:** Retrieves existing point vectors for user-provided interaction IDs.
2. **Qdrant `RecommendQuery`:** Executes a vector search using the `AVERAGE_VECTOR` strategy across positive interaction IDs.
3. **Tenant Filtering:** Automatically applies merchant tenant isolation (`store_id`) and commerce metadata filters.
4. **Diversity Re-Ranking (MMR):** When `diversity_penalty > 0.0`, Maximal Marginal Relevance (MMR) is computed locally via NumPy on candidate vectors to balance relevance and variety.

---

## 5. Similar & Complementary Discovery
* **Similar Products (`/search/{store_id}/similar/{product_id}`):** Retrieves the target product vector from Qdrant and searches for nearest neighbors in the same store, excluding the product itself.
* **Complementary Products ("Complete the Look") (`/recommend/{store_id}/complementary/{product_id}`):** Retrieves the target product vector, excludes the item and its own category, and executes a grouped nearest-neighbor query (`group_by="category"`) to recommend items across different categories (e.g., matching a jacket with pants and boots).

---

## 6. Multi-Tenancy & Security
* **Tenant Isolation:** `store_id` is the mandatory partition key for all operations. No query or upsert is executed without strict store-level filtering.
* **Tenant Data Deletion:** Complete store removal (`DELETE /sync/{store_id}/delete-store`) wipes all merchant documents from both Qdrant and Meilisearch simultaneously.
* **Rate Limiting:** Managed via `slowapi` on a per-store basis (`RATE_LIMIT_STOREFRONT` and `RATE_LIMIT_SYNC`).

---

## 7. System Lifecycle Management
The application manages database connections via FastAPI's **lifespan** context:
* **Startup:** Pre-initializes Qdrant collections and payload indexes, validates Meilisearch index availability, and configures Google GenAI clients.
* **Shutdown:** Gracefully terminates database connections and client sessions.
