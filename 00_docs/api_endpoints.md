# API Endpoint Specifications

This document outlines the active, unified API endpoints for the **Unified Shopify Recommendation Engine**.

---

## 1. Data Synchronization (`/sync`)
Endpoints for managing product catalogs, tenant partitions, and store lifecycles.

### Upsert Products
Synchronizes products into both Meilisearch (for text search) and Qdrant (for vector recommendations).

* **Method:** `POST`
* **Path:** `/sync/{store_id}/products`
* **Rate Limit:** 20 requests / minute per store

**Request Body (Tri-Tier Schema):**
```json
[
  {
    "product_id": "UT-001",
    "title": "Maverick Denim Jacket",
    "description": "Classic vintage denim jacket crafted from heavyweight indigo cotton.",
    "brand": "Urban Threadworks",
    "category": "Outerwear",
    "tags": ["denim", "vintage", "jacket", "winter"],
    "metadata": {
      "price": [89.50],
      "discount": 10.0,
      "rating": 4.8,
      "weight": [1.2],
      "color": ["Indigo", "Dark Blue"],
      "size": ["M", "L", "XL"],
      "material": ["Cotton", "Denim"],
      "gender": ["Men", "Unisex"],
      "season": ["Fall", "Winter"],
      "collection": ["Vintage Heritage"],
      "is_available": true
    }
  }
]
```

**Response (`SyncResponse`):**
```json
{
  "status": "success",
  "message": "Successfully synced 1 products (Dual-Write Active)",
  "count": 1
}
```

---

### Delete Single Product
Removes a specific product from both Meilisearch and Qdrant.

* **Method:** `DELETE`
* **Path:** `/sync/{store_id}/products/{product_id}`
* **Rate Limit:** 20 requests / minute per store

**Response:**
```json
{
  "status": "success",
  "message": "Product UT-001 deleted",
  "count": 0
}
```

---

### Delete Entire Store Data
Secure administrative removal of all product documents and points for a tenant across both engines.

* **Method:** `DELETE`
* **Path:** `/sync/{store_id}/delete-store`
* **Security:** Requires `X-Admin-Token` header.
* **Rate Limit:** 20 requests / minute per store

**Response:**
```json
{
  "status": "success",
  "message": "Store 'store_demo' data has been completely removed from all engines.",
  "count": 0
}
```

---

### Get Store Stats
Returns high-level statistics for a specific merchant store.

* **Method:** `GET`
* **Path:** `/sync/{store_id}/stats`

**Response (`StoreStatsResponse`):**
```json
{
  "store_id": "store_demo",
  "product_count": 150,
  "status": "active"
}
```

---

### Debug Products (Development Only)
Fetches raw Qdrant points including payload attributes and vector previews.

* **Method:** `POST`
* **Path:** `/sync/{store_id}/debug`

**Request Body:**
```json
{
  "product_ids": ["UT-001", "UT-002"]
}
```

---

## 2. Storefront Search Engine (`/search`)

### Storefront Search
High-performance text search powered directly by Meilisearch with typo tolerance, instant prefix search, and faceted filtering.

* **Method:** `POST`
* **Path:** `/search/{store_id}`
* **Rate Limit:** 300 requests / minute per store

**Request Body (`SearchRequest`):**
```json
{
  "query_text": "blue denim jacket",
  "filters": {
    "price": { "min": 50, "max": 150 },
    "color": ["Indigo", "Blue"],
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
    { "product_id": "UT-001", "score": 1.0 },
    { "product_id": "UT-045", "score": 0.88 }
  ]
}
```

---

### Similar Products
Discovers items similar to a target product using high-dimensional Google GenAI vector representations in Qdrant with self-exclusion.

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
    { "product_id": "UT-002", "score": 0.942 },
    { "product_id": "UT-019", "score": 0.891 }
  ]
}
```

---

## 3. Personalization & Recommendation Engine (`/recommend`)

### Personalized Recommendations
Calculates a weighted **User Interest Vector** from customer history (Purchased: 5x, Cart: 3x, Viewed: 1x) and returns personalized items with optional MMR diversity re-ranking.

* **Method:** `POST`
* **Path:** `/recommend/{store_id}`
* **Rate Limit:** 300 requests / minute per store

**Request Body (`RecommendRequest`):**
```json
{
  "viewed_ids": ["UT-001", "UT-005"],
  "added_to_cart_ids": ["UT-010"],
  "purchased_ids": ["UT-020"],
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
    { "product_id": "UT-033", "score": 0.874 },
    { "product_id": "UT-041", "score": 0.852 }
  ]
}
```

---

### Complementary Products ("Complete the Look")
Discovers items from different categories to complete an outfit or collection using category-grouped vector queries.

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
    { "product_id": "UT-ACC-01", "score": 0.812 },
    { "product_id": "UT-SHO-05", "score": 0.765 }
  ]
}
```

---

## 4. Health & Monitoring (`/health`)

### Service Health Check
Measures real-time connectivity and latency for Google GenAI embeddings and Qdrant segment health.

* **Method:** `GET`
* **Path:** `/health/`

**Response (`HealthResponse`):**
```json
{
  "system": "healthy",
  "dependencies": {
    "embedding": {
      "status": "healthy",
      "latency_ms": 42.5
    },
    "jina_ai": {
      "status": "healthy",
      "latency_ms": 42.5
    },
    "qdrant": {
      "status": "green",
      "optimizer_status": "ok",
      "segments_count": 4
    }
  }
}
```

---

## 5. System Administration (`/admin`)

### Global System Metrics ("God View")
Gathers aggregate metrics across the entire recommendation microservice.

* **Method:** `GET`
* **Path:** `/admin/stats`
* **Security:** Requires `X-Admin-Token` header.

**Response (`SystemStatsResponse`):**
```json
{
  "system": {
    "version": "2.0.0 (Dual-Engine)",
    "status": "green",
    "uptime_status": "healthy"
  },
  "collection_metrics": {
    "name": "Shopify-recommendation-unified",
    "total_points": 12500,
    "indexed_vectors": 12500,
    "segments_count": 6,
    "optimizer_status": "ok"
  },
  "tenant_insight": {
    "total_active_stores": 28,
    "top_5_tenants": [
      { "store_id": "store_alpha", "count": 2400 },
      { "store_id": "store_beta", "count": 1850 }
    ]
  }
}
```
