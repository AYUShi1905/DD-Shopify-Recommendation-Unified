import logging
import uuid
import time
from typing import List, Dict, Any, Optional
from fastapi import HTTPException
from qdrant_client.http import models as q_models
from services.qdrant_base import QdrantBaseService
from services.meilisearch_base import MeilisearchBaseService
from services.admin import admin_service
from utils.filters import translate_filters, translate_filters_meili
from utils.tenant import get_tenant_collection_name
from utils.mmr import calculate_mmr
from core.config import settings

logger = logging.getLogger(__name__)

class DiscoveryService(QdrantBaseService):
    """
    Discovery Service:
    - Meilisearch: Powers instant, typo-tolerant storefront keyword search on store_{store_id}.
    - Qdrant: Powers product-to-product vector similarity and complementary recommendations on store_{store_id}.
    """
    def __init__(self):
        super().__init__()
        self.meili = MeilisearchBaseService()

    async def search_by_text(
        self, 
        store_id: str, 
        query_text: str, 
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Executes instant storefront search via store's isolated Meilisearch index.
        Provides sub-10ms response times, typo tolerance, prefix matching, and multi-tenant isolation.
        """
        if not await admin_service.store_exists(store_id):
            raise HTTPException(
                status_code=404,
                detail=f"Store '{store_id}' is not onboarded. Call POST /admin/{store_id}/onboard first."
            )

        coll_name = get_tenant_collection_name(store_id)
        start_time = time.time()
        
        # 1. Translate filters to Meilisearch format
        meili_filter_str = translate_filters_meili(store_id, filters)

        # 2. Query Meilisearch
        try:
            index = self.meili.client.index(coll_name)
            search_results = await index.search(
                query_text, 
                filter=meili_filter_str, 
                limit=limit or settings.TOP_K
            )
            hits = search_results.hits
            latency_ms = (time.time() - start_time) * 1000
            
            logger.info(
                f"MEILISEARCH SEARCH: "
                f"Store={store_id} ({coll_name}), "
                f"Query='{query_text}', "
                f"Hits={len(hits)}, "
                f"Latency={latency_ms:.2f}ms"
            )
            return [
                {
                    "product_id": h.get("product_id"), 
                    "score": float(h.get("_rankingScore", 1.0))
                } 
                for h in hits
            ][:limit]
        except Exception as e:
            logger.error(f"Meilisearch search error for store {store_id} ({coll_name}): {str(e)}")
            raise

    async def search_by_similarity(
        self,
        store_id: str,
        product_id: str,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        diversity_penalty: float = 0.0
    ) -> List[Dict[str, Any]]:
        """
        Finds items similar to target product_id using Qdrant vector similarity in store's collection.
        Supports MMR diversity re-ranking.
        """
        if not await admin_service.store_exists(store_id):
            raise HTTPException(
                status_code=404,
                detail=f"Store '{store_id}' is not onboarded. Call POST /admin/{store_id}/onboard first."
            )

        coll_name = get_tenant_collection_name(store_id)
        start_total = time.time()
        
        # 1. Retrieve Target Product Vector from Qdrant
        target_points = await self.get_points_by_ids(store_id, [product_id])
        if not target_points:
            logger.warning(f"Similarity target product {product_id} not found in store {store_id}")
            return []
        
        target_vector = target_points[0].vector
        q_filter = translate_filters(store_id, filters)

        # 2. Exclude target product itself from results
        if not q_filter.must_not:
            q_filter.must_not = []
        q_filter.must_not.append(
            q_models.FieldCondition(key="product_id", match=q_models.MatchValue(value=product_id))
        )

        apply_diversity = diversity_penalty > 0.0
        fetch_limit = limit or settings.TOP_K
        query_limit = fetch_limit * 5 if apply_diversity else fetch_limit

        # 3. Vector Nearest Neighbor Search in Qdrant
        start_qdrant = time.time()
        results = await self.client.query_points(
            collection_name=coll_name,
            query=q_models.NearestQuery(nearest=target_vector),
            query_filter=q_filter,
            limit=query_limit,
            with_vectors=apply_diversity
        )
        qdrant_ms = (time.time() - start_qdrant) * 1000
        hits = results.points

        # 4. Apply MMR Diversity if requested
        if apply_diversity and hits:
            start_mmr = time.time()
            diverse_results = calculate_mmr(
                candidate_ids=[h.payload.get("product_id") for h in hits],
                candidate_vectors=[h.vector for h in hits],
                candidate_scores=[h.score for h in hits],
                limit=fetch_limit,
                diversity_penalty=diversity_penalty
            )
            mmr_ms = (time.time() - start_mmr) * 1000
            total_ms = (time.time() - start_total) * 1000
            logger.info(
                f"SIMILARITY SEARCH (MMR): Store={store_id} ({coll_name}), Product={product_id}, "
                f"Qdrant={qdrant_ms:.2f}ms, MMR={mmr_ms:.2f}ms, Total={total_ms:.2f}ms"
            )
            return [{"product_id": pid, "score": score} for pid, score in diverse_results]

        total_ms = (time.time() - start_total) * 1000
        logger.info(
            f"SIMILARITY SEARCH: Store={store_id} ({coll_name}), Product={product_id}, "
            f"Qdrant={qdrant_ms:.2f}ms, Total={total_ms:.2f}ms"
        )
        return [{"product_id": h.payload.get("product_id"), "score": h.score} for h in hits][:fetch_limit]

    async def get_complementary_products(
        self,
        store_id: str,
        product_id: str,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        diversity_penalty: float = 0.0
    ) -> List[Dict[str, Any]]:
        """
        'Complete the Look' recommendations via Qdrant on store's isolated collection.
        Finds products from different categories that complement the target product.
        """
        if not await admin_service.store_exists(store_id):
            raise HTTPException(
                status_code=404,
                detail=f"Store '{store_id}' is not onboarded. Call POST /admin/{store_id}/onboard first."
            )

        coll_name = get_tenant_collection_name(store_id)
        start_total = time.time()
        target_points = await self.get_points_by_ids(store_id, [product_id])
        if not target_points:
            return []
        
        target_point = target_points[0]
        target_vector = target_point.vector
        target_category = target_point.payload.get("category")

        q_filter = translate_filters(store_id, filters)
        if not q_filter.must_not:
            q_filter.must_not = []
        
        # Exclude Self & target product's Category
        q_filter.must_not.append(
            q_models.FieldCondition(key="product_id", match=q_models.MatchValue(value=product_id))
        )
        if target_category:
            q_filter.must_not.append(
                q_models.FieldCondition(key="category", match=q_models.MatchValue(value=target_category))
            )

        apply_diversity = diversity_penalty > 0.0
        fetch_limit = limit or settings.TOP_K
        query_limit = fetch_limit * 5 if apply_diversity else fetch_limit

        # Query points grouped by category for cross-category variety
        results = await self.client.query_points_groups(
            collection_name=coll_name,
            query=q_models.NearestQuery(nearest=target_vector),
            query_filter=q_filter,
            limit=query_limit,
            group_by="category",
            group_size=1,
            with_vectors=apply_diversity
        )
        hits = [g.hits[0] for g in results.groups if g.hits]

        if apply_diversity and hits:
            diverse_results = calculate_mmr(
                candidate_ids=[h.payload.get("product_id") for h in hits],
                candidate_vectors=[h.vector for h in hits],
                candidate_scores=[h.score for h in hits],
                limit=fetch_limit,
                diversity_penalty=diversity_penalty
            )
            total_ms = (time.time() - start_total) * 1000
            logger.info(f"COMPLEMENTARY RECOMMENDATION (MMR): Store={store_id} ({coll_name}), Product={product_id}, Latency={total_ms:.2f}ms")
            return [{"product_id": pid, "score": score} for pid, score in diverse_results]

        total_ms = (time.time() - start_total) * 1000
        logger.info(f"COMPLEMENTARY RECOMMENDATION: Store={store_id} ({coll_name}), Product={product_id}, Latency={total_ms:.2f}ms")
        return [{"product_id": h.payload.get("product_id"), "score": h.score} for h in hits][:fetch_limit]

    async def get_points_by_ids(self, store_id: str, product_ids: List[str]):
        """Helper to fetch raw points with vectors from Qdrant for a set of product IDs in store's collection."""
        coll_name = get_tenant_collection_name(store_id)
        internal_ids = [str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{store_id}_{pid}")) for pid in product_ids]
        try:
            return await self.client.retrieve(
                collection_name=coll_name,
                ids=internal_ids,
                with_payload=True,
                with_vectors=True
            )
        except Exception as e:
            logger.warning(f"Point retrieval failed for {coll_name}: {str(e)}")
            return []

product_discovery = DiscoveryService()
