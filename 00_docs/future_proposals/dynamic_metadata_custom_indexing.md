# Future Proposal: Dynamic Metadata & Custom Tenant Indexing

> [!WARNING]
> **ARCHITECTURAL PROPOSAL ONLY — NOT ACTIVE CODE**  
> This document represents an exploratory draft proposal. Do not implement without prior design approval.

## 1. Executive Summary
Currently, the system employs a **Strict Tri-tier Schema** with predefined metadata fields (price, color, size, etc.). While stable, this limits merchants who use custom Shopify Metafields for specific business logic (e.g., "Fabric Density," "Sustainability Rating," or "Internal Warehouse Zone"). 

This proposal suggests moving to a **Schema-less Metadata Dictionary** combined with a **Self-Service Indexing API**. This allows merchants to define their own filterable attributes without requiring codebase modifications.

---

## 2. The Core Shift: From Rigid to Dynamic

### Current State (Strict)
```python
class ProductMetadata(BaseModel):
    price: List[float]
    color: List[str]
    # ... predefined fields only
```

### Proposed State (Dynamic)
```python
class ProductUpsert(BaseModel):
    product_id: str
    title: str
    # ... search core
    metadata: Dict[str, Any] # Arbitrary key-value pairs
```

---

## 3. The "On-Demand Indexing" API
Since Qdrant requires explicit payload indexes for high-performance filtering, we introduce a new Admin endpoint. Merchants (via the frontend) register which keys in their dynamic dictionary should be "searchable" or "filterable."

### API Specification: `POST /admin/{store_id}/index-field`
**Payload:**
```json
{
  "field_name": "metadata.fabric_density",
  "type": "integer",
  "index_type": "range" 
}
```

**System Action:**
1. Validates the `store_id`.
2. Invokes Qdrant `create_payload_index` for the specific collection.
3. Updates a local **Store Schema Registry** to ensure future ingestion validates this field correctly.

---

## 4. Technical Concerns & Brainstorming Points

### A. The "Index Explosion" Risk
In a multi-tenant shared collection, indexes are global.
*   **Concern**: If 1,000 stores each create 10 unique custom indexes, the collection will have 10,000 indexes.
*   **Discussion Point**: Qdrant's performance impact with high index counts. Should we implement a "Standardized Namespace" (e.g., `meta_str_1`, `meta_int_1`) and map merchant keys to these slots?

### B. Type Inference & Validation
Without Pydantic, we risk "Dirty Data" (e.g., one product has a string for price, another has a float).
*   **Concern**: Qdrant range filters will fail or return inconsistent results on mixed-type fields.
*   **Point to Think About**: Implement a **Strict Ingestion Guard**. If a merchant defines `price` as `float`, any product sync containing `price: "call for price"` should be rejected or coerced.

### C. Performance of Index Creation
Creating an index on an existing collection with millions of points is a background task.
*   **Concern**: Frontend timeouts or degraded search performance during index building.
*   **Point to Think About**: Use a task queue (e.g., Celery or simple background tasks) and provide a `GET /admin/index-status` endpoint.

---

## 5. Proposed Implementation Phases

### Phase 1: Metadata Relaxation
*   Modify `ProductUpsert` to accept a raw dictionary.
*   Update `translate_filters` to dynamically handle any key by prepending `metadata.`.

### Phase 2: Index Management API
*   Build the `/admin` endpoints for index creation and deletion.
*   Implement the **Store Schema Registry** (persistent storage of which store has which custom indexes).

### Phase 3: AI Logic Bridging
*   Update the `DiscoveryIntelligenceService` to accept dynamic field mappings for its normalization routines.

---

## 6. Key Benefits
1.  **True Multi-tenancy**: Supports diverse industries (Automotive, Groceries, Electronics) using the same core engine.
2.  **Merchant Empowerment**: Reduces support tickets for "can you add a filter for X?".
3.  **Future-Proofing**: The engine evolves as the merchant's Shopify store evolves.
