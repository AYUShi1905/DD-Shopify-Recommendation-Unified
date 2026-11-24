import logging
import uuid
import time
from typing import List, Dict, Any, Optional
from fastapi import HTTPException
from qdrant_client.http import models as q_models
from services.qdrant_base import QdrantBaseService
from services.discovery import product_discovery
from services.admin import admin_service
from utils.filters import translate_filters
from utils.tenant import get_tenant_collection_name
from utils.mmr import calculate_mmr
from core.config import settings

logger = logging.getLogger(__name__)

class RecommenderService(QdrantBaseService):
    """
    Handles Personalized Recommendations using Qdrant Vector Recommendations
    on store's isolated collection with Weighted User Intent (Purchased 5x, Cart 3x, Viewed 1x),
    Recency Decay, and MMR Diversity.
    """

    async def get_personalized_recommendations(
        self,
        store_id: str,
        viewed_ids: List[str] = None,
        added_to_cart_ids: List[str] = None,
        purchased_ids: List[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        diversity_penalty: float = 0.0
    ) -> List[Dict[str, Any]]:
        """
        Calculates a 'User Interest Vector' by weighting customer interactions in the vector space
        within the store's dedicated Qdrant collection.
        """
        if not await admin_service.store_exists(store_id):
            raise HTTPException(
                status_code=404,
                detail=f"Store '{store_id}' is not onboarded. Call POST /admin/{store_id}/onboard first."
            )

        coll_name = get_tenant_collection_name(store_id)
        start_total = time.time()
        
        # 1. Deduplicate & Validate IDs
        all_pids = list(set((viewed_ids or []) + (added_to_cart_ids or []) + (purchased_ids or [])))
        if not all_pids:
            return []

        # 2. Retrieve existing points to get their vectors
        existing_points = await product_discovery.get_points_by_ids(store_id, all_pids)
        if not existing_points:
            logger.warning(f"None of the provided interaction IDs exist in store {store_id} ({coll_name})")
            return []

        existing_internal_ids = {str(p.id) for p in existing_points}

        id_to_internal = {
            pid: str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{store_id}_{pid}")) 
            for pid in all_pids
        }

        # 3. Build Weighted Positive IDs list for Qdrant Recommend API with Recency Decay
        positive_ids = []
        all_interactions = (viewed_ids or []) + (added_to_cart_ids or []) + (purchased_ids or [])
        num_interactions = len(all_interactions)
        
        for i, pid in enumerate(all_interactions):
            base = 0
            if pid in (purchased_ids or []): 
                base = settings.WEIGHT_PURCHASE
            elif pid in (added_to_cart_ids or []): 
                base = settings.WEIGHT_CART
            elif pid in (viewed_ids or []): 
                base = settings.WEIGHT_VIEW
            
            # Recency multiplier: 1.0 (oldest) up to 3.0 (most recent)
            recency_factor = 1.0 + (2.0 * (i / max(1, num_interactions - 1)))
            total_weight = int(base * recency_factor)
            
            internal_id = id_to_internal.get(pid)
            if internal_id in existing_internal_ids:
                positive_ids.extend([internal_id] * total_weight)

        if not positive_ids:
            return []

        # 4. Prepare Filters & Query Limits
        q_filter = translate_filters(store_id, filters)
        
        apply_diversity = diversity_penalty > 0.0
        fetch_limit = limit or settings.TOP_K
        query_limit = fetch_limit * 5 if apply_diversity else fetch_limit

        # 5. Execute Recommendation via Qdrant on store's isolated collection
        start_qdrant = time.time()
        results = await self.client.query_points(
            collection_name=coll_name,
            query=q_models.RecommendQuery(
                recommend=q_models.RecommendInput(
                    positive=positive_ids,
                    strategy=q_models.RecommendStrategy.AVERAGE_VECTOR
                )
            ),
            query_filter=q_filter,
            limit=query_limit,
            with_vectors=apply_diversity
        )
        qdrant_ms = (time.time() - start_qdrant) * 1000
        hits = results.points

        # 6. Apply MMR Diversity if requested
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
                f"PERSONALIZED RECOMMENDATION (MMR): Store={store_id} ({coll_name}), "
                f"Qdrant={qdrant_ms:.2f}ms, MMR={mmr_ms:.2f}ms, Total={total_ms:.2f}ms"
            )
            return [{"product_id": pid, "score": score} for pid, score in diverse_results]

        total_ms = (time.time() - start_total) * 1000
        logger.info(
            f"PERSONALIZED RECOMMENDATION: Store={store_id} ({coll_name}), "
            f"Qdrant={qdrant_ms:.2f}ms, Total={total_ms:.2f}ms"
        )
        return [{"product_id": h.payload.get("product_id"), "score": h.score} for h in hits][:fetch_limit]

product_recommender = RecommenderService()
