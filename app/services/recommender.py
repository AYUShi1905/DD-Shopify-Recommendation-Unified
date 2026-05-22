import logging
import uuid
import time
from typing import List, Dict, Any, Optional
from qdrant_client.http import models as q_models
from services.qdrant_base import QdrantBaseService
from services.discovery import product_discovery
from core.config import settings

logger = logging.getLogger(__name__)

class RecommenderService(QdrantBaseService):
    """
    Handles Personalized Recommendations using Weighted User Intent.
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
        Calculates a 'User Interest Vector' by weighting interactions.
        """
        start_total = time.time()
        # 1. Deduplicate & Validate IDs (internal lookup)
        all_pids = list(set((viewed_ids or []) + (added_to_cart_ids or []) + (purchased_ids or [])))
        if not all_pids:
            return []

        # 2. Retrieve existing points to get their vectors
        existing_points = await product_discovery.get_points_by_ids(store_id, all_pids)
        if not existing_points:
            return []

        existing_internal_ids = {str(p.id) for p in existing_points}

        # Mapping for easy lookup
        id_to_internal = {
            pid: str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{store_id}_{pid}")) 
            for pid in all_pids
        }

        # 3. Build Weighted Positive IDs list for Qdrant Recommend API
        # Apply Recency Decay to interaction weights
        positive_ids = []
        
        # Combine all history for recency calculation (recent last)
        all_interactions = (viewed_ids or []) + (added_to_cart_ids or []) + (purchased_ids or [])
        num_interactions = len(all_interactions)
        
        for i, pid in enumerate(all_interactions):
            # Base weight
            base = 0
            if pid in (purchased_ids or []): base = settings.WEIGHT_PURCHASE
            elif pid in (added_to_cart_ids or []): base = settings.WEIGHT_CART
            elif pid in (viewed_ids or []): base = settings.WEIGHT_VIEW
            
            # Recency multiplier: 1.0 (oldest) up to 3.0 (most recent)
            recency_factor = 1.0 + (2.0 * (i / max(1, num_interactions - 1)))
            total_weight = int(base * recency_factor)
            
            internal_id = id_to_internal.get(pid)
            if internal_id in existing_internal_ids:
                positive_ids.extend([internal_id] * total_weight)

        if not positive_ids:
            return []

        # 4. Prepare Filter & Pipeline Params
        from utils.filters import translate_filters
        q_filter = translate_filters(store_id, filters)
        
        apply_diversity = diversity_penalty > 0.0
        fetch_limit = limit or settings.TOP_K
        query_limit = fetch_limit * 5 if apply_diversity else fetch_limit

        # 5. Execute Recommendation via Qdrant
        start_qdrant = time.time()
        results = await self.client.query_points(
            collection_name=self.collection_name,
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
        mmr_ms = 0.0
        if apply_diversity and hits:
            start_mmr = time.time()
            from utils.mmr import calculate_mmr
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
                f"PERSONALIZED RECOMMENDATION: "
                f"Store={store_id}, "
                f"Qdrant={qdrant_ms:.2f}ms, "
                f"MMR={mmr_ms:.2f}ms, "
                f"Total={total_ms:.2f}ms"
            )
            return [{"product_id": pid, "score": score} for pid, score in diverse_results]

    async def get_personalized_recommendations_v3(
        self,
        store_id: str,
        viewed_ids: List[str] = None,
        added_to_cart_ids: List[str] = None,
        purchased_ids: List[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Vectorless Recommendation (V3).
        Uses Weighted scoring (Recent Views = 5, Cart = 3, Purchase = 2).
        Multi-Pool Meilisearch queries with the 80/20 Relevance/Serendipity rule.
        """
        start_total = time.time()
        
        # 1. Gather historical data from Meilisearch
        all_history_ids = list(set((viewed_ids or []) + (added_to_cart_ids or []) + (purchased_ids or [])))
        if not all_history_ids:
            return []

        history_hits = await product_discovery.meili.get_documents_by_ids(all_history_ids)
        if not history_hits:
            return []

        # 2. Weighted Context Extraction
        # We assign higher points to brands/categories from recent views with Recency Decay.
        # The last N items get exponentially higher weight.
        id_weights = {}
        
        # Combine all history, keeping order of appearance (recent last)
        all_interactions = (viewed_ids or []) + (added_to_cart_ids or []) + (purchased_ids or [])
        
        # Apply decay: index from the end gets higher weight
        num_interactions = len(all_interactions)
        for i, pid in enumerate(all_interactions):
            # Base weight: View=5, Cart=3, Purchase=2
            base = 0
            if pid in (purchased_ids or []): base = 2
            elif pid in (added_to_cart_ids or []): base = 3
            elif pid in (viewed_ids or []): base = 5
            
            # Recency multiplier: 1.0 (oldest) up to 3.0 (most recent)
            recency_factor = 1.0 + (2.0 * (i / max(1, num_interactions - 1)))
            id_weights[pid] = id_weights.get(pid, 0) + (base * recency_factor)

        from collections import Counter
        brand_scores = Counter()
        cat_scores = Counter()

        for hit in history_hits:
            pid = hit.get("product_id")
            weight = id_weights.get(pid, 1)
            brand = hit.get("brand")
            cat = hit.get("category")
            if brand: brand_scores[brand] += weight
            if cat: cat_scores[cat] += weight
        
        top_brand = brand_scores.most_common(1)[0][0] if brand_scores else None
        top_category = cat_scores.most_common(1)[0][0] if cat_scores else None
        
        logger.info(f"V3 PROFILE: Top Brand='{top_brand}' ({brand_scores.get(top_brand):.2f} pts), Top Cat='{top_category}' ({cat_scores.get(top_category):.2f} pts)")

        # 3. Build Multi-Pool Queries & Filters (Hybrid Approach)
        # Pool 1: 80% Relevance (Query for ranking, OR filter for strictness)
        query_80 = f"{top_brand or ''} {top_category or ''}".strip()
        p1_filters = []
        if top_brand: p1_filters.append(f"brand = '{top_brand}'")
        if top_category: p1_filters.append(f"category = '{top_category}'")
        filter_80 = f"({' OR '.join(p1_filters)})" if p1_filters else None
        
        # Pool 2: 20% Serendipity (Query for ranking, Category match + Brand exclusion filter)
        query_20 = f"{top_category or ''}".strip()
        p2_filters = []
        if top_category: p2_filters.append(f"category = '{top_category}'")
        if top_brand: p2_filters.append(f"brand != '{top_brand}'")
        filter_20 = f"({' AND '.join(p2_filters)})" if p2_filters else None

        # 4. Execute Parallel Multi-Search
        from utils.filters import translate_filters_meili
        base_filter = translate_filters_meili(store_id, filters)
        
        # We fetch more than limit to allow for interleaving and deduplication
        fetch_limit = limit * 2 
        
        # Pool 1 Search (Hybrid: Query + Strict OR Filter)
        final_filter_80 = f"({base_filter}) AND ({filter_80})" if base_filter and filter_80 else (filter_80 or base_filter)
        logger.info(f"V3 RECOM POOL 1 (80%): Query='{query_80}', Filters='{final_filter_80}'")
        search_80 = await product_discovery.meili.client.index(product_discovery.meili.index_name).search(
            query_80,
            filter=final_filter_80,
            limit=fetch_limit
        )
        
        # Pool 2 Search (Hybrid: Query + Strict Category Filter)
        final_filter_20 = f"({base_filter}) AND ({filter_20})" if base_filter and filter_20 else (filter_20 or base_filter)
        logger.info(f"V3 RECOM POOL 2 (20%): Query='{query_20}', Filters='{final_filter_20}'")
        search_20 = await product_discovery.meili.client.index(product_discovery.meili.index_name).search(
            query_20,
            filter=final_filter_20,
            limit=fetch_limit
        )

        # 5. Interleave & Deduplicate
        hits_80 = search_80.hits
        hits_20 = search_20.hits
        
        combined_results = []
        seen_ids = set(all_history_ids) # Don't recommend what they've already interacted with
        
        idx_80 = 0
        idx_20 = 0
        
        while len(combined_results) < limit and (idx_80 < len(hits_80) or idx_20 < len(hits_20)):
            # Add 4 from 80% pool
            for _ in range(4):
                if idx_80 < len(hits_80):
                    hit = hits_80[idx_80]
                    pid = hit.get("product_id")
                    if pid not in seen_ids:
                        combined_results.append({"product_id": pid, "score": hit.get("_rankingScore", 0.0)})
                        seen_ids.add(pid)
                    idx_80 += 1
                if len(combined_results) >= limit: break
            
            if len(combined_results) >= limit: break

            # Add 1 from 20% pool
            if idx_20 < len(hits_20):
                hit = hits_20[idx_20]
                pid = hit.get("product_id")
                if pid not in seen_ids:
                    combined_results.append({"product_id": pid, "score": hit.get("_rankingScore", 0.0)})
                    seen_ids.add(pid)
                idx_20 += 1

        total_ms = (time.time() - start_total) * 1000
        logger.info(f"V3 RECOMMENDATION COMPLETED: Store={store_id}, Total={total_ms:.2f}ms")
        return combined_results

product_recommender = RecommenderService()
