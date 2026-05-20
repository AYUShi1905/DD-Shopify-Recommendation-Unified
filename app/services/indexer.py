import logging
import uuid
import time
from typing import List
from qdrant_client.http import models as q_models
from services.qdrant_base import QdrantBaseService
from services.embedding import embedding_service
from services.store_schema import store_schema
from services.meilisearch_base import MeilisearchBaseService
from models.schemas import ProductUpsert
from core.config import settings

logger = logging.getLogger(__name__)

class IndexerService(QdrantBaseService):
    """
    Handles all write-based operations: Ingestion, Deletion, and Collection Setup.
    Enforces the Tri-tier Schema Standard across Qdrant and Meilisearch.
    """
    def __init__(self):
        super().__init__()
        self.meili = MeilisearchBaseService()
    
    async def ensure_collection(self):
        """Ensures the shared collection exists with optimized indexes."""
        try:
            collections = await self.client.get_collections()
            exists = any(c.name == self.collection_name for c in collections.collections)
            
            if not exists:
                logger.info(f"Initializing collection: {self.collection_name}")
                
                await self.client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=q_models.VectorParams(
                        size=self.vector_size,
                        distance=q_models.Distance.COSINE
                    ),
                    hnsw_config=q_models.HnswConfigDiff(
                        m=0,           
                        payload_m=16   
                    )
                )
                
                # Setup Payload Indexes
                await self._setup_payload_indexes()
                logger.info(f"Collection {self.collection_name} ready with commerce indexes.")
                
        except Exception as e:
            logger.error(f"Failed to ensure collection: {str(e)}")
            raise

    async def _setup_payload_indexes(self):
        """Standardized payload indexing for high-performance filtering."""
        # 1. Mandatory Tenant Index
        await self.client.create_payload_index(
            collection_name=self.collection_name,
            field_name="store_id",
            field_schema=q_models.KeywordIndexParams(type="keyword", is_tenant=True)
        )
        
        # 2. Categorical Root & Metadata Indexes
        categorical_fields = [
            "product_id", "brand", "category", "tags",
            "metadata.color", "metadata.size", "metadata.material", 
            "metadata.gender", "metadata.age_group", "metadata.season", "metadata.collection"
        ]
        for field in categorical_fields:
            await self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name=field,
                field_schema="keyword"
            )
            
        # 3. Numeric & Boolean Metadata Indexes
        numeric_fields = ["metadata.price", "metadata.discount", "metadata.rating", "metadata.weight"]
        for field in numeric_fields:
            await self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name=field,
                field_schema="float"
            )
            
        await self.client.create_payload_index(
            collection_name=self.collection_name,
            field_name="metadata.is_available",
            field_schema="bool"
        )

    async def ingest_products(self, store_id: str, products: List[ProductUpsert]):
        """
        The Unified Ingestion Pipeline (Original - Qdrant Only).
        Moves complex logic from the API layer to the service layer.
        """
        if not products:
            return 0

        start_total = time.time()
        logger.info(f"INGESTION PIPELINE: Store={store_id}, Count={len(products)}")

        # 1. Extract Core Text for Vectorization & Update Store Schema
        texts = []
        new_categories = []
        for p in products:
            if p.category:
                new_categories.append(p.category)
            tags_str = ", ".join(p.tags) if p.tags else ""
            texts.append(
                f"Title: {p.title}. Brand: {p.brand or ''}. "
                f"Category: {p.category or ''}. Description: {p.description or ''}. "
                f"Tags: {tags_str}"
            )

        store_schema.update_categories(store_id, new_categories)

        # 2. Generate Embeddings (Embedding latency is already logged in service)
        embeddings = await embedding_service.get_embeddings(texts)

        # 3. Build Point Structs
        points = []
        list_metadata_fields = ["color", "size", "material", "gender", "age_group", "season", "collection", "weight", "price"]
        
        for i, p in enumerate(products):
            # Deterministic UUID based on store + product pair
            point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{store_id}_{p.product_id}"))
            
            # Normalize metadata lists: lowercase (for strings), trim, deduplicate
            metadata_dict = p.metadata.model_dump(exclude_none=True)
            for field in list_metadata_fields:
                if field in metadata_dict and isinstance(metadata_dict[field], list):
                    seen = set()
                    normalized_list = []
                    for item in metadata_dict[field]:
                        if isinstance(item, str):
                            clean_item = item.strip().lower()
                            if clean_item and clean_item not in seen:
                                normalized_list.append(clean_item)
                                seen.add(clean_item)
                        elif isinstance(item, (int, float)):
                            if item not in seen:
                                normalized_list.append(item)
                                seen.add(item)
                    metadata_dict[field] = normalized_list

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
            
            points.append(
                q_models.PointStruct(
                    id=point_id,
                    vector=embeddings[i],
                    payload=payload
                )
            )

        # 4. Upsert to Qdrant
        start_upsert = time.time()
        await self.client.upsert(
            collection_name=self.collection_name,
            points=points
        )
        upsert_ms = (time.time() - start_upsert) * 1000
        total_ms = (time.time() - start_total) * 1000
        
        logger.info(
            f"INGESTION COMPLETED: "
            f"Store={store_id}, "
            f"Count={len(products)}, "
            f"UpsertLatency={upsert_ms:.2f}ms, "
            f"TotalLatency={total_ms:.2f}ms"
        )
        return len(products)

    async def ingest_products_v2(self, store_id: str, products: List[ProductUpsert]):
        """
        The Unified Ingestion Pipeline V2 (Dual-Write).
        Syncs data to both Meilisearch (for Search) and Qdrant (for Recommendations).
        Sequential Sync with Rollback Logic.
        """
        if not products:
            return 0

        start_total = time.time()
        logger.info(f"INGESTION PIPELINE V2: Store={store_id}, Count={len(products)}")

        # 1. Extract Core Text for Vectorization & Update Store Schema
        texts = []
        new_categories = []
        for p in products:
            if p.category:
                new_categories.append(p.category)
            tags_str = ", ".join(p.tags) if p.tags else ""
            texts.append(
                f"Title: {p.title}. Brand: {p.brand or ''}. "
                f"Category: {p.category or ''}. Description: {p.description or ''}. "
                f"Tags: {tags_str}"
            )

        store_schema.update_categories(store_id, new_categories)

        # 2. Generate Embeddings (Once)
        embeddings = await embedding_service.get_embeddings(texts)

        # 3. Build Point Structs (Qdrant) and Documents (Meilisearch)
        points = []
        meili_docs = []
        list_metadata_fields = ["color", "size", "material", "gender", "age_group", "season", "collection", "weight", "price"]
        
        for i, p in enumerate(products):
            # Deterministic UUID based on store + product pair
            point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{store_id}_{p.product_id}"))
            
            # Normalize metadata lists: lowercase (for strings), trim, deduplicate
            metadata_dict = p.metadata.model_dump(exclude_none=True)
            for field in list_metadata_fields:
                if field in metadata_dict and isinstance(metadata_dict[field], list):
                    seen = set()
                    normalized_list = []
                    for item in metadata_dict[field]:
                        if isinstance(item, str):
                            clean_item = item.strip().lower()
                            if clean_item and clean_item not in seen:
                                normalized_list.append(clean_item)
                                seen.add(clean_item)
                        elif isinstance(item, (int, float)):
                            if item not in seen:
                                normalized_list.append(item)
                                seen.add(item)
                    metadata_dict[field] = normalized_list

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
            
            # Qdrant Point
            points.append(
                q_models.PointStruct(
                    id=point_id,
                    vector=embeddings[i],
                    payload=payload
                )
            )

            # Meilisearch Document (includes vector for Hybrid Search)
            doc = payload.copy()
            doc["id"] = point_id # Meilisearch requires an 'id'
            doc["_vectors"] = {"default": embeddings[i]}
            meili_docs.append(doc)

        # 4. STEP A: Sync to Meilisearch
        start_meili = time.time()
        try:
            meili_index = self.meili.client.index(self.meili.index_name)
            await meili_index.add_documents(meili_docs, primary_key="id")
            meili_ms = (time.time() - start_meili) * 1000
        except Exception as e:
            logger.error(f"SYNC FAILED (Meilisearch): {str(e)}")
            raise Exception(f"Meilisearch Ingestion failed: {str(e)}")

        # 5. STEP B: Sync to Qdrant (with Rollback)
        start_qdrant = time.time()
        try:
            await self.client.upsert(
                collection_name=self.collection_name,
                points=points
            )
            qdrant_ms = (time.time() - start_qdrant) * 1000
        except Exception as e:
            logger.error(f"SYNC FAILED (Qdrant): {str(e)} - TRIGGERING ROLLBACK...")
            # ROLLBACK: Remove from Meilisearch
            try:
                await meili_index.delete_documents([d["id"] for d in meili_docs])
                logger.info("ROLLBACK SUCCESSFUL: Data removed from Meilisearch.")
            except Exception as re:
                logger.error(f"ROLLBACK FAILED: Could not remove data from Meilisearch: {str(re)}")
            
            raise Exception(f"Qdrant Ingestion failed (Rollback triggered): {str(e)}")

        total_ms = (time.time() - start_total) * 1000
        logger.info(
            f"INGESTION COMPLETED V2: "
            f"Store={store_id}, "
            f"Count={len(products)}, "
            f"MeiliLatency={meili_ms:.2f}ms, "
            f"QdrantLatency={qdrant_ms:.2f}ms, "
            f"TotalLatency={total_ms:.2f}ms"
        )
        return len(products)

    async def delete_product(self, store_id: str, product_id: str):
        """Removes a single product from both Qdrant and Meilisearch."""
        start_time = time.time()
        point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{store_id}_{product_id}"))
        
        # 1. Delete from Qdrant
        await self.client.delete(
            collection_name=self.collection_name,
            points_selector=q_models.PointIdsList(points=[point_id])
        )
        
        # 2. Delete from Meilisearch
        try:
            meili_index = self.meili.client.index(self.meili.index_name)
            await meili_index.delete_document(point_id)
        except Exception as e:
            logger.warning(f"Failed to delete product {product_id} from Meilisearch: {str(e)}")

        latency_ms = (time.time() - start_time) * 1000
        logger.info(f"DELETE PRODUCT: Store={store_id}, Product={product_id}, Latency={latency_ms:.2f}ms")

    async def delete_store(self, store_id: str):
        """
        Securely removes all product data associated with a specific store from both engines.
        """
        start_time = time.time()
        logger.info(f"DELETION PIPELINE: Wiping entire store data for '{store_id}'")
        
        # 1. Delete from Qdrant
        await self.client.delete(
            collection_name=self.collection_name,
            points_selector=q_models.FilterSelector(
                filter=q_models.Filter(
                    must=[
                        q_models.FieldCondition(
                            key="store_id",
                            match=q_models.MatchValue(value=store_id)
                        )
                    ]
                )
            )
        )
        
        # 2. Delete from Meilisearch
        try:
            meili_index = self.meili.client.index(self.meili.index_name)
            await meili_index.delete_documents_by_filter(f"store_id = '{store_id}'")
        except Exception as e:
            logger.warning(f"Failed to wipe store {store_id} from Meilisearch: {str(e)}")

        latency_ms = (time.time() - start_time) * 1000
        logger.info(f"DELETE STORE: Store={store_id}, Latency={latency_ms:.2f}ms")

product_indexer = IndexerService()
