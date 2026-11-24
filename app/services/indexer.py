import logging
import uuid
import time
import re
from typing import List, Any
from fastapi import HTTPException
from qdrant_client.http import models as q_models
from services.qdrant_base import QdrantBaseService
from services.embedding import embedding_service
from services.meilisearch_base import MeilisearchBaseService
from services.admin import admin_service
from models.schemas import ProductUpsert
from utils.tenant import get_tenant_collection_name
from core.config import settings

logger = logging.getLogger(__name__)

def sanitize_metadata_value(val: Any) -> Any:
    """
    Cleans strings with currency symbols or whitespace before indexing,
    coercing clean numeric representations where possible.
    """
    if isinstance(val, str):
        # If it looks like a currency or float/int string (e.g., "$89.50", " 49.99 ")
        stripped = val.strip()
        cleaned_num = re.sub(r'^[^\d\-+]+', '', stripped).strip()
        if cleaned_num:
            try:
                if '.' in cleaned_num:
                    return float(cleaned_num)
                return int(cleaned_num)
            except ValueError:
                pass
        return stripped
    elif isinstance(val, list):
        return [sanitize_metadata_value(item) for item in val]
    return val

class IndexerService(QdrantBaseService):
    """
    Unified Ingestion & Deletion Pipeline.
    Dual-writes to isolated Meilisearch indexes and Qdrant collections (store_{store_id}).
    """
    def __init__(self):
        super().__init__()
        self.meili = MeilisearchBaseService()

    async def ingest_products(self, store_id: str, products: List[ProductUpsert]) -> int:
        """
        Unified Dual-Write Ingestion Pipeline into store's isolated collection.
        1. Verifies store is onboarded (HTTP 404 guard).
        2. Generates 768-dim Google GenAI embeddings.
        3. Ingests clean text & metadata into Meilisearch index: store_{store_id}.
        4. Upserts vectors & payload into Qdrant collection: store_{store_id}.
        5. Triggers automatic rollback from Meilisearch if Qdrant write fails.
        """
        if not products:
            return 0

        # Guard: Ensure store is onboarded first
        if not await admin_service.store_exists(store_id):
            raise HTTPException(
                status_code=404,
                detail=f"Store '{store_id}' is not onboarded. Call POST /admin/{store_id}/onboard first."
            )

        coll_name = get_tenant_collection_name(store_id)
        start_total = time.time()
        logger.info(f"UNIFIED INGESTION PIPELINE: Store={store_id} ({coll_name}), Count={len(products)}")

        # 1. Extract Core Text for Vectorization
        texts = []
        for p in products:
            tags_str = ", ".join(p.tags) if p.tags else ""
            texts.append(
                f"Title: {p.title}. Brand: {p.brand or ''}. "
                f"Category: {p.category or ''}. Description: {p.description or ''}. "
                f"Tags: {tags_str}"
            )

        # 2. Generate 768-dim Google GenAI Embeddings
        embeddings = await embedding_service.get_embeddings(texts)

        # 3. Build Point Structs (Qdrant) and Documents (Meilisearch)
        points = []
        meili_docs = []
        list_metadata_fields = ["color", "size", "material", "gender", "age_group", "season", "collection", "weight", "price"]

        for i, p in enumerate(products):
            point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{store_id}_{p.product_id}"))

            # Normalize and sanitize metadata
            raw_metadata = p.metadata.model_dump(exclude_none=True) if hasattr(p.metadata, "model_dump") else dict(p.metadata)
            metadata_dict = {}

            for k, v in raw_metadata.items():
                sanitized_v = sanitize_metadata_value(v)
                # Lowercase string categories / list variants
                if k in list_metadata_fields:
                    if isinstance(sanitized_v, list):
                        seen = set()
                        normalized_list = []
                        for item in sanitized_v:
                            if isinstance(item, str):
                                clean_item = item.strip().lower()
                                if clean_item and clean_item not in seen:
                                    normalized_list.append(clean_item)
                                    seen.add(clean_item)
                            elif isinstance(item, (int, float)):
                                if item not in seen:
                                    normalized_list.append(item)
                                    seen.add(item)
                        sanitized_v = normalized_list
                    elif isinstance(sanitized_v, str):
                        sanitized_v = sanitized_v.strip().lower()

                metadata_dict[k] = sanitized_v

            payload = {
                "store_id": store_id,
                "product_id": p.product_id,
                "title": p.title,
                "description": p.description,
                "brand": p.brand,
                "category": p.category,
                "tags": p.tags,
                "metadata": metadata_dict
            }

            # Qdrant PointStruct
            points.append(
                q_models.PointStruct(
                    id=point_id,
                    vector=embeddings[i],
                    payload=payload
                )
            )

            # Meilisearch Document
            doc = payload.copy()
            doc["id"] = point_id
            doc["_vectors"] = {"default": embeddings[i]}
            meili_docs.append(doc)

        # 4. STEP A: Sync to Meilisearch
        start_meili = time.time()
        try:
            meili_index = self.meili.client.index(coll_name)
            await meili_index.add_documents(meili_docs, primary_key="id")
            meili_ms = (time.time() - start_meili) * 1000
        except Exception as e:
            logger.error(f"SYNC FAILED (Meilisearch {coll_name}): {str(e)}")
            raise Exception(f"Meilisearch Ingestion failed: {str(e)}")

        # 5. STEP B: Sync to Qdrant (with Rollback from Meilisearch if Qdrant fails)
        start_qdrant = time.time()
        try:
            await self.client.upsert(
                collection_name=coll_name,
                points=points
            )
            qdrant_ms = (time.time() - start_qdrant) * 1000
        except Exception as e:
            logger.error(f"SYNC FAILED (Qdrant {coll_name}): {str(e)} - TRIGGERING ROLLBACK...")
            try:
                await meili_index.delete_documents([d["id"] for d in meili_docs])
                logger.info("ROLLBACK SUCCESSFUL: Rollback removed newly added data from Meilisearch.")
            except Exception as re:
                logger.error(f"ROLLBACK FAILED: Could not remove data from Meilisearch: {str(re)}")
            raise Exception(f"Qdrant Ingestion failed (Rollback triggered): {str(e)}")

        total_ms = (time.time() - start_total) * 1000
        logger.info(
            f"UNIFIED INGESTION COMPLETED: "
            f"Store={store_id} ({coll_name}), "
            f"Count={len(products)}, "
            f"MeiliLatency={meili_ms:.2f}ms, "
            f"QdrantLatency={qdrant_ms:.2f}ms, "
            f"TotalLatency={total_ms:.2f}ms"
        )
        return len(products)

    async def delete_product(self, store_id: str, product_id: str):
        """Removes a single product from both Qdrant and Meilisearch isolated pools."""
        if not await admin_service.store_exists(store_id):
            raise HTTPException(
                status_code=404,
                detail=f"Store '{store_id}' is not onboarded."
            )

        coll_name = get_tenant_collection_name(store_id)
        start_time = time.time()
        point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{store_id}_{product_id}"))

        # 1. Delete from Qdrant
        await self.client.delete(
            collection_name=coll_name,
            points_selector=q_models.PointIdsList(points=[point_id])
        )

        # 2. Delete from Meilisearch
        try:
            meili_index = self.meili.client.index(coll_name)
            await meili_index.delete_document(point_id)
        except Exception as e:
            logger.warning(f"Failed to delete product {product_id} from Meilisearch {coll_name}: {str(e)}")

        latency_ms = (time.time() - start_time) * 1000
        logger.info(f"DELETE PRODUCT: Store={store_id}, Product={product_id}, Latency={latency_ms:.2f}ms")

    async def delete_store(self, store_id: str):
        """Drops the entire store collection and index cleanly via admin service."""
        return await admin_service.delete_store(store_id)

product_indexer = IndexerService()
