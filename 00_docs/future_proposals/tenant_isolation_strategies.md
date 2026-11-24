# Future Proposal: Tenant Isolation & Scaling Strategies

> [!WARNING]
> **ARCHITECTURAL PROPOSAL ONLY — NOT ACTIVE CODE**  
> This document represents an exploratory draft proposal. Do not implement without prior design approval.

## 1. Executive Summary
As the platform scales from dozens to thousands of merchants, the "Shared Collection" architecture (current) will face pressure from **Index Explosion** and **Resource Contention**. This proposal evaluates the move toward **Isolated Collections (Collection-per-Tenant)** and a **Hybrid Tiered Strategy** to ensure high-performance search and personalization at any scale.

---

## 2. Strategy A: The Shared Collection (Current)<!--  -->
All store data resides in a single Qdrant collection, isolated by a `store_id` partition key.

*   **Pros:**
    *   **High Density:** Extremely efficient use of RAM and CPU; thousands of small stores can coexist on a single small server.
    *   **Low Maintenance:** One set of indexes, one backup routine, and one collection to "warm up" at startup.
*   **Cons:**
    *   **Index Explosion:** Custom metadata indexes are global. If 500 stores create 5 custom indexes each, the system manages 2,500 global indexes.
    *   **Noisy Neighbor Risk:** A massive sync from Store A can consume disk I/O, slightly slowing down searches for Store B.
    *   **Rigid Vector Config:** Every store must use the same embedding model and vector dimensions.

---

## 3. Strategy B: Isolated Collections (Collection-per-Tenant)
Every merchant gets their own dedicated Qdrant collection (e.g., `store_123_prod_v1`).

*   **Pros:**
    *   **Absolute Isolation:** Store A's indexing or data volume has zero impact on Store B.
    *   **Unlimited Customization:** Merchants can have hundreds of custom indexes without affecting the global system.
    *   **Instant Clean-up:** Deleting a store is a simple `delete_collection` call.
    *   **Flexibility:** Different stores can use different vector models (e.g., Google GenAI vs. OpenAI vs. Cohere).
*   **Cons:**
    *   **High Resource Overhead:** Qdrant consumes baseline RAM and file descriptors for *every* active collection. 1,000 collections require significantly more RAM than 1 shared collection.
    *   **Startup Latency:** Warming up the system on reboot becomes a sequential (or complex parallel) task.
    *   **Schema Drift:** Managing versioning across 1,000 separate collections is harder than managing one.

---

## 4. Strategy C: The Hybrid "Tiered" Approach (Recommended)
This strategy balances efficiency with extreme scalability by categorizing tenants into "Tiers."

### Tier 1: Shared "SaaS" Pool
*   **Target:** Small to Medium merchants (<50k products).
*   **Architecture:** Shared collection with a limit of 5-10 custom metadata indexes per store.
*   **Performance:** Optimized for cost-efficiency.

### Tier 2: Isolated "Enterprise" Tier
*   **Target:** Large merchants (>500k products) or those requiring "High-Security" isolation.
*   **Architecture:** Dedicated collection per store.
*   **Performance:** Optimized for maximum speed and total customizability.

---

## 5. Technical Implementation: The "Collection Router"
To implement this, the `QdrantBaseService` must be updated to resolve the `collection_name` dynamically.

```python
# Proposed Logic for Service Layer
async def get_collection_for_store(store_id: str) -> str:
    # 1. Check if store has a dedicated collection in the 'Tenant Registry'
    dedicated_name = await registry.get_isolated_collection(store_id)
    if dedicated_name:
        return dedicated_name
        
    # 2. Fallback to the shared pool
    return settings.COLLECTION_NAME
```

---

## 6. Decision Matrix for Promotion
When should a store be moved from Shared to Isolated?

| Metric | Shared Pool Limit | Action |
| :--- | :--- | :--- |
| **Product Count** | > 100,000 | Promote to Isolated |
| **Custom Indexes** | > 15 | Promote to Isolated |
| **Search Volume** | > 50 req/sec | Promote to Isolated |
| **Legal/Compliance** | Required | Isolated from Day 1 |

---

## 7. Operational Concerns
1.  **Warm-up Logic:** The `lifespan` startup must be modified to "lazy-load" or prioritize warming up Tier 2 collections first.
2.  **Migration Pipeline:** We need a tool to "Export from Shared -> Import to Isolated" for stores that outgrow the shared pool.
3.  **RAM Monitoring:** We must monitor "RAM per Collection" metrics to avoid OOM (Out of Memory) errors as the number of Tier 2 stores grows.
