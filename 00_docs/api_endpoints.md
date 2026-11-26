# API Endpoint Specifications

This document defines the complete, active API specification for the **Unified Shopify Recommendation Engine**.

The platform operates on a **Dedicated Multi-Tenant Architecture**:
* **Isolated Store Collections:** Every tenant store has its own dedicated Qdrant collection (`store_{store_id}`) and Meilisearch index (`store_{store_id}`). Queries run directly against the store's dedicated partition with zero cross-tenant contamination.
* **Storefront Search (Meilisearch):** Direct, sub-10ms typo-tolerant keyword search, prefix matching, and real-time faceted attribute filtering.
* **Recommendation Engine (Qdrant):** High-dimensional vector similarity, weighted shopper intent personalization (Purchased 5x, Cart 3x, Viewed 1x), and cross-category complementary discovery.
* **Google Gemini AI:** 768-dimensional vector embeddings (`gemini-embedding-001`) and universal bulk catalog attribute normalization (`gemini-3.1-flash-lite-preview`).

---

## Master Endpoint Index

| Lifecycle Stage | Method | Path | Description | Engine | Auth / Rate Limit |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **1. Merchant Onboarding** | `POST` | `/admin/{store_id}/onboard` | Creates isolated collection & registers custom attributes | Meili + Qdrant | `X-Admin-Token` |
| | `POST` | `/admin/{store_id}/attributes` | Dynamically registers new filterable attribute index | Meili + Qdrant | `X-Admin-Token` |
| | `GET` | `/admin/{store_id}/attributes` | Inspects active filterable attributes & types for store | Meili + Qdrant | `X-Admin-Token` |
| | `DELETE` | `/sync/{store_id}/delete-store` | Drops isolated collection & index cleanly (<10ms) | Meili + Qdrant | `X-Admin-Token` (20 req/min) |
| **2. Catalog Sync** | `POST` | `/sync/{store_id}/products` | Queues 50-product batches to background `arq` worker (`202`) | Redis + `arq` Worker | 20 req/min |
| | `GET` | `/sync/{store_id}/status/{sync_id}` | Polls batch progress & final status for a `sync_id` | Redis | None |
| | `DELETE` | `/sync/{store_id}/products/{product_id}` | Deletes a single product & writes delete tombstone | Meili + Qdrant + Redis | 20 req/min |
| | `GET` | `/sync/{store_id}/stats` | Returns tenant product count and status | Qdrant | None |
| | `POST` | `/sync/{store_id}/debug` | Inspects raw Qdrant points, payloads & vectors | Qdrant | None (Dev Only) |
| **3. Storefront Search** | `POST` | `/search/{store_id}` | Sub-10ms typo-tolerant storefront keyword search | **Meilisearch** | 300 req/min |
| | `POST` | `/search/{store_id}/similar/{product_id}` | Product-to-product vector similarity with MMR | **Qdrant** | 300 req/min |
| **4. Recommendations** | `POST` | `/recommend/{store_id}` | Weighted shopper interest vector (5x/3x/1x) + MMR | **Qdrant** | 300 req/min |
| | `POST` | `/recommend/{store_id}/complementary/{product_id}` | "Complete the Look" cross-category discovery | **Qdrant** | 300 req/min |
| **5. Catalog AI Utils** | `POST` | `/utils/normalize-attributes` | **Universal Bulk Normalizer:** Normalizes any dictionary of attributes in 1 call | **Google Gemini** | 30 req/min |
| **6. Health & Status** | `GET` | `/health/` | Real-time health & latency monitor for Gemini & Qdrant | System | None |
| | `GET` | `/admin/stats` | "God View" global tenant and collection metrics | Qdrant | `X-Admin-Token` |
| | `GET` | `/` | Root service status and active engine info | FastAPI | None |
| | `GET` | `/ping` | Lightweight heartbeat health check | FastAPI | None |

---

## 1. Merchant Onboarding & Lifecycle Management (`/admin`, `/sync`)

Before a merchant can sync products, search, or generate recommendations, their store must be onboarded. Onboarding creates the isolated Qdrant collection and Meilisearch index with core default indexes and any merchant-defined custom attributes.

### Store Onboarding
Creates the dedicated Qdrant collection (`store_{store_id}`, 768-dim, Cosine) and Meilisearch index (`store_{store_id}`). Automatically configures core default indexes plus any custom merchant attributes.

* **Method:** `POST`
* **Path:** `/admin/{store_id}/onboard`
* **Security:** Requires `X-Admin-Token` header.
* **Default Core Indexes (Always Configured):**
  * Root fields: `product_id` (keyword), `brand` (keyword), `category` (keyword), `tags` (keyword).
  * Commerce fields: `metadata.price` (float), `metadata.is_available` (boolean).

**Request Body (`StoreOnboardRequest`):**
```json
{
  "custom_attributes": {
    "storage": "keyword",
    "screen_size": "keyword",
    "warranty_years": "integer",
    "rating": "float"
  }
}
```

**Response (`StoreOnboardResponse`):**
```json
{
  "status": "success",
  "message": "Store 'tech_world' successfully onboarded.",
  "store_id": "tech_world",
  "collection": "store_tech_world",
  "filterable_attributes": [
    "product_id",
    "brand",
    "category",
    "tags",
    "metadata.price",
    "metadata.is_available",
    "metadata.storage",
    "metadata.screen_size",
    "metadata.warranty_years",
    "metadata.rating"
  ]
}
```

---

### Dynamic Schema Evolution (Add Attribute)
Registers a new filterable attribute index for an existing onboarded store without downtime or re-ingesting catalog data.

* **Method:** `POST`
* **Path:** `/admin/{store_id}/attributes`
* **Security:** Requires `X-Admin-Token` header.
* **Supported Types:** `"keyword"`, `"float"`, `"integer"`, `"boolean"`.

**Request Body (`StoreAttributeRequest`):**
```json
{
  "attribute_name": "battery_life_hours",
  "type": "integer"
}
```

**Response (`StoreAttributeResponse`):**
```json
{
  "status": "success",
  "message": "Attribute 'battery_life_hours' successfully added to store 'tech_world'.",
  "store_id": "tech_world",
  "attribute_name": "battery_life_hours",
  "type": "integer"
}
```

---

### Inspect Store Filterable Attributes
Retrieves all currently indexed filterable attributes and data types directly from the tenant's database schema.

* **Method:** `GET`
* **Path:** `/admin/{store_id}/attributes`
* **Security:** Requires `X-Admin-Token` header.

**Response (`StoreAttributesResponse`):**
```json
{
  "store_id": "tech_world",
  "collection": "store_tech_world",
  "filterable_attributes": {
    "brand": "keyword",
    "category": "keyword",
    "tags": "keyword",
    "metadata.price": "float",
    "metadata.is_available": "bool",
    "metadata.storage": "keyword",
    "metadata.screen_size": "keyword",
    "metadata.warranty_years": "integer",
    "metadata.battery_life_hours": "integer"
  }
}
```

---

### Store Teardown / Deletion
Drops the tenant's isolated Qdrant collection and Meilisearch index cleanly in **< 10ms**.

* **Method:** `DELETE`
* **Path:** `/sync/{store_id}/delete-store`
* **Security:** Requires `X-Admin-Token` header.
* **Rate Limit:** 20 requests / minute per store

**Response (`SyncResponse`):**
```json
{
  "status": "success",
  "message": "Store 'tech_world' data has been completely removed from all engines.",
  "count": 0
}
```

---

## 2. Product Catalog Synchronization (`/sync`)

### Upsert Products (Async Batch Ingestion)
Validates store onboarding, splits incoming products into **50-product batches**, initializes a tracking hash under a single `sync_id` in Redis, and enqueues each batch to the background `arq` worker (`app/worker.py`) for Google GenAI embedding generation and dual-write persistence (Meilisearch + Qdrant).

* **Method:** `POST`
* **Path:** `/sync/{store_id}/products`
* **Success Status:** `HTTP 202 Accepted`
* **Rate Limit:** 20 requests / minute per store
* **Pre-requisite:** The store must be onboarded first via `POST /admin/{store_id}/onboard`. Un-onboarded stores return `HTTP 404 Not Found`.

**Request Body (Tri-Tier Schema):**
```json
[
  {
    "product_id": "TECH-01",
    "title": "ProBook Ultra 16",
    "description": "High performance workstation laptop with 4K OLED display and 1TB SSD.",
    "brand": "Apex",
    "category": "Laptops",
    "tags": ["laptop", "workstation", "oled"],
    "metadata": {
      "price": 1899.99,
      "rating": 4.9,
      "storage": "1TB",
      "ram": "32GB",
      "screen_size": "16 inch",
      "warranty_years": 3,
      "is_available": true
    }
  }
]
```

**Response (`SyncQueuedResponse` — `202 Accepted`):**
```json
{
  "status": "queued",
  "message": "Queued 1 products across 1 batch(es).",
  "sync_id": "a7f5d9c2-8b3e-4d1a-9f11-1234567890ab",
  "store_id": "tech_world",
  "total_products": 1,
  "total_batches": 1,
  "batch_size": 50
}
```

---

### Get Sync Job Status
Returns batch progress and final status (`queued`, `processing`, `completed`, `partial_failure`, or `failed`) for an async `sync_id`.

* **Method:** `GET`
* **Path:** `/sync/{store_id}/status/{sync_id}`

**Response (`SyncStatusResponse`):**
```json
{
  "sync_id": "a7f5d9c2-8b3e-4d1a-9f11-1234567890ab",
  "store_id": "tech_world",
  "status": "completed",
  "total_products": 1,
  "total_batches": 1,
  "completed_batches": 1,
  "failed_batches": 0,
  "synced_products": 1,
  "skipped_deleted": 0,
  "last_error": null
}
```

---

### Delete Single Product
Removes a specific product from both Meilisearch and Qdrant in the store's isolated collection, and writes a short-TTL Redis delete tombstone so any in-flight queued sync batch skips resurrecting it.

* **Method:** `DELETE`
* **Path:** `/sync/{store_id}/products/{product_id}`
* **Rate Limit:** 20 requests / minute per store

**Response:**
```json
{
  "status": "success",
  "message": "Product TECH-01 deleted",
  "count": 0
}
```

---

### Get Store Stats
Returns product count and catalog status for a specific merchant store.

* **Method:** `GET`
* **Path:** `/sync/{store_id}/stats`

**Response (`StoreStatsResponse`):**
```json
{
  "store_id": "tech_world",
  "product_count": 150,
  "status": "active"
}
```

---

### Debug Products (Development Only)
Fetches raw stored points from Qdrant including payload attributes and high-dimensional vector representations.

* **Method:** `POST`
* **Path:** `/sync/{store_id}/debug`

**Request Body (`DebugRequest`):**
```json
{
  "product_ids": ["TECH-01"]
}
```

**Response:**
```json
[
  {
    "product_id": "TECH-01",
    "point_id": "e4b2d354-9cf9-58b1-a957-6ce1c482c3c9",
    "payload": {
      "store_id": "tech_world",
      "product_id": "TECH-01",
      "title": "ProBook Ultra 16",
      "brand": "Apex",
      "category": "Laptops",
      "tags": ["laptop", "workstation", "oled"],
      "metadata": {
        "price": 1899.99,
        "storage": "1TB",
        "is_available": true
      }
    },
    "vector_preview": [0.0142, -0.0381, 0.0519],
    "vector_length": 768
  }
]
```

---

## 3. Storefront Search Engine (`/search`)

### Storefront Search
High-performance text search powered directly by **Meilisearch** on the store's isolated index with sub-10ms response times, typo tolerance, prefix search, and faceted filtering.

* **Method:** `POST`
* **Path:** `/search/{store_id}`
* **Rate Limit:** 300 requests / minute per store

**Request Body (`SearchRequest`):**
```json
{
  "query_text": "workstation laptop",
  "filters": {
    "price": { "min": 1000, "max": 2500 },
    "storage": "1TB",
    "is_available": true
  },
  "limit": 10
}
```

**Response (`SearchResponse`):**
```json
{
  "status": "success",
  "results": [
    { "product_id": "TECH-01", "score": 1.0 },
    { "product_id": "TECH-09", "score": 0.88 }
  ]
}
```

---

### Similar Products
Discovers items stylistically and conceptually similar to a target product using 768-dimensional Google GenAI vector representations in Qdrant with automatic self-exclusion and MMR diversity.

* **Method:** `POST`
* **Path:** `/search/{store_id}/similar/{product_id}`
* **Rate Limit:** 300 requests / minute per store

**Request Body (`SimilarRequest`):**
```json
{
  "filters": {
    "is_available": true
  },
  "limit": 5,
  "diversity_penalty": 0.2
}
```

**Response (`SearchResponse`):**
```json
{
  "status": "success",
  "results": [
    { "product_id": "TECH-04", "score": 0.942 },
    { "product_id": "TECH-12", "score": 0.891 }
  ]
}
```

---

## 4. Personalization & Recommendation Engine (`/recommend`)

### Personalized Recommendations
Calculates a weighted **User Interest Vector** from a customer's real-time interaction history (**Purchased: 5.0x**, **Added to Cart: 3.0x**, **Viewed: 1.0x**) and retrieves matching items from Qdrant with optional MMR diversity re-ranking.

* **Method:** `POST`
* **Path:** `/recommend/{store_id}`
* **Rate Limit:** 300 requests / minute per store

**Request Body (`RecommendRequest`):**
```json
{
  "viewed_ids": ["TECH-01", "TECH-05"],
  "added_to_cart_ids": ["TECH-10"],
  "purchased_ids": ["TECH-20"],
  "filters": {
    "is_available": true
  },
  "limit": 10,
  "diversity_penalty": 0.3
}
```

**Response (`SearchResponse`):**
```json
{
  "status": "success",
  "results": [
    { "product_id": "TECH-33", "score": 0.874 },
    { "product_id": "TECH-41", "score": 0.852 }
  ]
}
```

---

### Complementary Products ("Complete the Look")
Discovers items from different product categories to complete a setup, outfit, or bundle using category-grouped vector queries in Qdrant.

* **Method:** `POST`
* **Path:** `/recommend/{store_id}/complementary/{product_id}`
* **Rate Limit:** 300 requests / minute per store

**Request Body (`ComplementaryRequest`):**
```json
{
  "filters": {
    "is_available": true
  },
  "limit": 4,
  "diversity_penalty": 0.1
}
```

**Response (`SearchResponse`):**
```json
{
  "status": "success",
  "results": [
    { "product_id": "ACC-01", "score": 0.812 },
    { "product_id": "MON-05", "score": 0.765 }
  ]
}
```

---

## 5. Universal Catalog AI Normalization (`/utils`)

### Universal Bulk Attribute Normalization
Normalizes ANY arbitrary dictionary of merchant attributes (categories, colors, sizes, storage, screen sizes, materials, car makes, etc.) in a **single Google Gemini AI call** (`gemini-3.1-flash-lite-preview`). Groups typos, synonyms, casing, and abbreviations into clean, uppercase canonical keys.

* **Method:** `POST`
* **Path:** `/utils/normalize-attributes`
* **Rate Limit:** 30 requests / minute

**Request Body (`BulkAttributeNormalizationRequest`):**
```json
{
  "attributes": {
    "category": ["Smartphones", "Smart phone", "Coffe Makers", "Coffee Maker"],
    "color": ["navy blue", "NAVY", "Bright Red", "red"],
    "storage": ["256GB", "256 gb", "512GB", "512 gigabytes"],
    "screen_size": ["15.6 inch", "15.6\"", "13.3 in", "13.3 inch"]
  }
}
```

**Response (`BulkAttributeNormalizationResponse`):**
```json
{
  "status": "success",
  "normalized_groups": {
    "category": {
      "SMARTPHONES": [
        "Smartphones",
        "Smart phone"
      ],
      "COFFEE MAKERS": [
        "Coffe Makers",
        "Coffee Maker"
      ]
    },
    "color": {
      "NAVY BLUE": [
        "navy blue",
        "NAVY"
      ],
      "BRIGHT RED": [
        "Bright Red",
        "red"
      ]
    },
    "storage": {
      "256GB": [
        "256GB",
        "256 gb"
      ],
      "512GB": [
        "512GB",
        "512 gigabytes"
      ]
    },
    "screen_size": {
      "15.6 INCH": [
        "15.6 inch",
        "15.6\""
      ],
      "13.3 INCH": [
        "13.3 in",
        "13.3 inch"
      ]
    }
  }
}
```

---

## 6. Health & System Monitoring (`/health`, `/admin`)

### Service Health Check
Measures real-time connectivity, latency, and segment status for active dependencies: Google GenAI Embeddings and Qdrant Vector Database.

* **Method:** `GET`
* **Path:** `/health/`

**Response (`HealthResponse`):**
```json
{
  "system": "healthy",
  "dependencies": {
    "embedding": {
      "status": "healthy",
      "latency_ms": 38.2
    },
    "qdrant": {
      "status": "healthy",
      "optimizer_status": "ok",
      "segments_count": 4
    }
  }
}
```

---

### Global System Metrics ("God View")
Gathers aggregate operational metrics across all merchant store collections.

* **Method:** `GET`
* **Path:** `/admin/stats`
* **Security:** Requires `X-Admin-Token` header.

**Response (`SystemStatsResponse`):**
```json
{
  "system": {
    "version": "2.1.0 (Isolated Multi-Tenant Core)",
    "status": "green",
    "uptime_status": "healthy"
  },
  "collection_metrics": {
    "name": "isolated_tenant_pools",
    "total_points": 12500,
    "indexed_vectors": 12500,
    "segments_count": 6,
    "optimizer_status": "ok",
    "vectors_config": {
      "size": 768,
      "distance": "Cosine"
    }
  },
  "tenant_insight": {
    "total_active_stores": 12,
    "top_5_tenants": [
      { "store_id": "tech_world", "count": 2400 },
      { "store_id": "urban_threads", "count": 1850 }
    ]
  }
}
```

---

## 7. System Heartbeat Endpoints

### Root Service Status
Returns general API information and active core status.

* **Method:** `GET`
* **Path:** `/`
* **Authentication:** None

**Response:**
```json
{
  "message": "Unified Shopify Recommendation Engine API is running - Clean Modernized Core Active"
}
```

---

### Heartbeat Ping
Minimal latency endpoint for container orchestrators and load balancers.

* **Method:** `GET`
* **Path:** `/ping`
* **Authentication:** None

**Response (Text Plain):**
```text
Server is alive.
```

---

## Interactive Documentation
When running the FastAPI server locally or in staging:
* **Interactive Swagger UI:** `http://localhost:8000/docs`
* **ReDoc Documentation:** `http://localhost:8000/redoc`
