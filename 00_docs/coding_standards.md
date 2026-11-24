# Unified Recommendation Engine: Coding Standards & Architecture

## 1. Architectural Principles
We follow a **Layered Service Architecture**. The goal is to keep the codebase modular, testable, and scalable.

### A. The "Thin Controller" Rule
API Route handlers (`app/api/*.py`) must be "thin." Their only responsibilities are:
*   Request validation (via Pydantic).
*   Calling the appropriate Service method.
*   Formatting the success response or raising an `HTTPException`.
*   **Prohibited:** API routes must NOT contain business logic, raw Qdrant/Meilisearch queries, or direct embedding calls.

### B. Service-Oriented Logic
Business logic resides exclusively in the `app/services/` layer:
*   `services/indexer.py`: Catalog ingestion, updates, and deletions across Meilisearch and Qdrant.
*   `services/discovery.py`: Storefront text search (Meilisearch) and product similarity discovery (Qdrant).
*   `services/recommender.py`: User personalization and weighted interest vectors (Qdrant + MMR).
*   `services/embedding.py`: Text vectorization via Google Generative AI (`gemini-embedding-001`) with LangChain.
*   `services/qdrant_base.py` & `services/meilisearch_base.py`: Client connection pooling and index setup.

---

## 2. Technical Standards

### A. Error Handling & Exceptions
*   **No "Catch-All" blocks:** Avoid broad `except Exception:` in business logic. Log detailed context before raising an `HTTPException`.
*   **Logging:** Every failure must be logged with context (e.g., `store_id`, `product_id`).

### B. Type Safety & Validation
*   **Strict Typing:** Use Python type hints for all function signatures and variables.
*   **Schema Evolution:** Dynamic merchant metadata is supported out of the box via `metadata: Dict[str, Any]` and `ProductMetadata(extra="allow")`. When adding fields to predefined schemas, ensure they are `Optional` to maintain backward compatibility.
*   **Tenant Isolation:** All queries must include the mandatory `store_id` filter.

### C. Performance & Concurrency
*   **Async Everywhere:** All I/O bound operations (DB, API, Network) MUST use `async/await`.
*   **Batching:** Use batch operations for Qdrant upserts, Meilisearch document batches, and Google GenAI embeddings.
*   **Connection Pooling:** Use persistent, shared singleton clients (`AsyncQdrantClient`, `AsyncClient`, `GoogleGenerativeAIEmbeddings`) initialized at startup via the FastAPI `lifespan`.

---

## 3. Multi-Tenancy & Security
*   **Partition Key:** The `store_id` is the mandatory partition key. No query should ever execute without a `store_id` filter.
*   **Credential Protection:** Never hardcode or log API keys or secrets. Use environment variables managed via `core/config.py`.

---

## 4. Documentation & Style
*   **Docstrings:** Every public function/method must have a clear docstring explaining its purpose, parameters, and return value.
*   **Naming:** 
    *   Functions/Variables: `snake_case`
    *   Classes: `PascalCase`
    *   Constants: `UPPER_SNAKE_CASE`
*   **DRY (Don't Repeat Yourself):** Reusable utilities (like filter translations or MMR math) belong in `app/utils/`.
