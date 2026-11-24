# Project Architecture & UML Diagrams

This document contains visual diagrams for the **Unified Shopify Recommendation Engine** using [Mermaid.js](https://mermaid.js.org/).

---

### 1. Component Architecture
High-level overview showing the separation of responsibilities between the FastAPI application, Meilisearch, Qdrant, and Google GenAI.

```mermaid
graph TD
    subgraph Shopify_Storefront [Shopify Storefront / Merchant Admin]
        Shopper[Shopper Client]
        Merchant[Merchant Store]
    end

    subgraph FastAPI_Microservice [FastAPI Microservice Application]
        SyncRouter[Sync API: /sync]
        SearchRouter[Search API: /search]
        RecommendRouter[Recommend API: /recommend]
        AdminRouter[Admin API: /admin]
        HealthRouter[Health API: /health]
        
        Indexer[Indexer Service]
        Discovery[Discovery Service]
        Recommender[Recommender Service]
        Embeddings[Embedding Service: LangChain]
    end

    subgraph Search_Store [Search Engine: Meilisearch]
        MeiliIndex[(Meilisearch Catalog Index)]
    end

    subgraph Vector_Store [Vector Database: Qdrant]
        Collection[(Qdrant Shared Collection)]
        TenantPartition[[Tenant Partition Key: store_id]]
        MetadataIndexes[[Nested Payload Indexes]]
    end

    subgraph External_AI [External AI Services]
        GoogleGenAI((Google GenAI API: gemini-embedding-001))
    end

    Merchant -->|Ingest Catalog| SyncRouter
    Shopper -->|Search Query| SearchRouter
    Shopper -->|Interactions / History| RecommendRouter

    SyncRouter --> Indexer
    SearchRouter --> Discovery
    RecommendRouter --> Recommender

    Indexer -->|Batch Vectorization| Embeddings
    Embeddings -->|Async REST aembed_documents| GoogleGenAI
    Indexer -->|Sync Documents| MeiliIndex
    Indexer -->|Upsert Vectors & Payload| Collection

    Discovery -->|Instant Text Search & Facets| MeiliIndex
    Discovery -->|Similar & Complementary Queries| Collection
    Recommender -->|Weighted RecommendQuery| Collection

    Collection --- TenantPartition
    Collection --- MetadataIndexes
```

---

### 2. Storefront Search Flow (Meilisearch)
Illustrates the sub-10ms instant keyword search with typo-tolerance and faceted filters.

```mermaid
sequenceDiagram
    autonumber
    participant Shopper
    participant API as FastAPI (POST /search/{store_id})
    participant Meili as Meilisearch Engine

    Shopper->>API: POST /search/{store_id} (query_text, filters, limit)
    Note over API: Translate standardized filters into Meilisearch filter string
    API->>Meili: index.search(query_text, filter=filter_str, limit=limit)
    Meili-->>API: Scored Hits (Typo-tolerant, Prefix-matched)
    API-->>Shopper: SearchResponse (List of product_ids and scores)
```

---

### 3. Personalized Recommendation Flow (Qdrant + MMR)
Illustrates how customer interaction history is weighted and converted into personalized recommendations with diversity.

```mermaid
sequenceDiagram
    autonumber
    participant Shopper
    participant API as FastAPI (POST /recommend/{store_id})
    participant RecService as Recommender Service
    participant Qdrant as Qdrant Vector DB

    Shopper->>API: POST /recommend/{store_id} (viewed_ids, added_to_cart_ids, purchased_ids)
    API->>RecService: get_personalized_recommendations()
    
    rect rgb(245, 245, 245)
        Note over RecService: 1. ID Pre-Validation
        RecService->>Qdrant: retrieve(internal_ids)
        Qdrant-->>RecService: Existing Valid Points
    end

    rect rgb(245, 245, 245)
        Note over RecService: 2. Build Weighted Positive IDs
        Note over RecService: Purchased: 5x | Cart: 3x | Viewed: 1x
    end

    RecService->>Qdrant: query_points(RecommendQuery, positive=positive_ids, strategy=AVERAGE_VECTOR)
    Qdrant-->>RecService: Nearest Neighbor Points + Vectors

    rect rgb(245, 245, 245)
        Note over RecService: 3. (Optional) MMR Diversity Re-ranking via NumPy
    end

    RecService-->>API: Ranked Recommendations
    API-->>Shopper: SearchResponse (List of product_ids and scores)
```

---

### 4. Dual-Write Ingestion Pipeline Flow
Illustrates how product catalogs are synchronized across both storage engines simultaneously.

```mermaid
sequenceDiagram
    autonumber
    participant Merchant
    participant API as FastAPI (POST /sync/{store_id}/products)
    participant Indexer as Indexer Service
    participant Embed as Google GenAI (LangChain)
    participant Meili as Meilisearch
    participant Qdrant as Qdrant VDB

    Merchant->>API: POST /sync/{store_id}/products (ProductUpsert JSON)
    API->>Indexer: ingest_products(store_id, products)
    
    Note over Indexer: 1. Extract Search Core Text (Title, Brand, Category, Tags, Description)
    Indexer->>Embed: aembed_documents(texts)
    Embed-->>Indexer: 768-dim Vectors (gemini-embedding-001)

    par Parallel Ingestion
        Indexer->>Meili: add_documents(meili_docs, primary_key="id")
        Indexer->>Qdrant: upsert(collection_name, points)
    end

    Meili-->>Indexer: Success
    Qdrant-->>Indexer: Success
    Indexer-->>API: Sync Count
    API-->>Merchant: SyncResponse (status="success", count=N)
```

---

### 5. Data Model (Class Diagram)
Represents the **Tri-tier Structured Design** decoupling identity, search core, and commerce metadata.

```mermaid
classDiagram
    class ProductUpsert {
        +String product_id
        +String title
        +String description
        +String brand
        +String category
        +List~String~ tags
        +ProductMetadata metadata
    }

    class ProductMetadata {
        +List~Float~ price
        +Optional~Float~ discount
        +Optional~Float~ rating
        +List~Float~ weight
        +List~String~ color
        +List~String~ size
        +List~String~ material
        +List~String~ gender
        +List~String~ age_group
        +List~String~ season
        +List~String~ collection
        +Boolean is_available
    }

    class SearchRequest {
        +String query_text
        +Optional~Dict~ filters
        +Optional~Int~ limit
    }

    class SimilarRequest {
        +Optional~Dict~ filters
        +Optional~Int~ limit
        +Float diversity_penalty
    }

    class RecommendRequest {
        +List~String~ viewed_ids
        +List~String~ added_to_cart_ids
        +List~String~ purchased_ids
        +Optional~Dict~ filters
        +Optional~Int~ limit
        +Float diversity_penalty
    }

    class ComplementaryRequest {
        +Optional~Dict~ filters
        +Optional~Int~ limit
        +Float diversity_penalty
    }

    ProductUpsert *-- ProductMetadata : contains
```
