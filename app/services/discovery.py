import logging
import uuid
import time
from typing import List, Dict, Any, Optional
from qdrant_client.http import models as q_models
from services.qdrant_base import QdrantBaseService
from services.embedding import embedding_service
from services.intelligence import discovery_intelligence
from services.store_schema import store_schema
from services.reranker import reranker_service
from services.meilisearch_base import MeilisearchBaseService
from meilisearch_python_sdk.models.search import Hybrid
from utils.filters import translate_filters, translate_filters_meili
from utils.mmr import calculate_mmr
from core.config import settings

logger = logging.getLogger(__name__)

class DiscoveryService(QdrantBaseService):
    """
    Handles all read-based discovery: Semantic Search, Similarity, and Complementary.
    Uses Meilisearch for Hybrid Search and Qdrant for Recommendations/Similarity.
    """
    def __init__(self):
        super().__init__()
        self.meili = MeilisearchBaseService()

    async def search_by_text(
        self, 
        store_id: str, 
        query_text: str, 
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        diversity_penalty: float = 0.0,
        rerank: bool = True
    ) -> List[Dict[str, Any]]:
        """Executes semantic search via Qdrant (Original)."""
        # 1. Internal Vectorization (Track Latency)
        start_time = time.time()
        query_vectors = await embedding_service.get_embeddings([query_text])
        embed_ms = (time.time() - start_time) * 1000
        query_vector = query_vectors[0]

        # 2. Filter Translation
        q_filter = translate_filters(store_id, filters)

        # 3. Search & Re-rank
        return await self._execute_search_pipeline(
            query_vector=query_vector,
            q_filter=q_filter,
            limit=limit,
            diversity_penalty=diversity_penalty,
            query_text=query_text if rerank else None,
            embed_ms=embed_ms
        )

    async def search_hybrid(
        self, 
        store_id: str, 
        query_text: str, 
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        rerank: bool = True,
        personalize: bool = True,
        viewed_ids: List[str] = None,
        added_to_cart_ids: List[str] = None,
        purchased_ids: List[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Executes Vectorless Personalized Search via Meilisearch.
        Uses Brand Boosting in Stage 1 and Profile-based Reranking in Stage 2.
        """
        start_total = time.time()
        
        # 1. Gather Personalization Data
        boost_query = query_text
        personalization_context = None
        
        if personalize and (viewed_ids or added_to_cart_ids or purchased_ids):
            from utils.personalization import get_shopper_boost_terms, build_shopper_profile
            
            # Fetch product details for history items
            all_history_ids = list(set((viewed_ids or []) + (added_to_cart_ids or []) + (purchased_ids or [])))
            history_hits = await self.meili.get_documents_by_ids(all_history_ids)
            
            # Map hits back to their original groups
            hit_map = {h.get("product_id"): h for h in history_hits}
            v_hits = [hit_map[pid] for pid in (viewed_ids or []) if pid in hit_map]
            c_hits = [hit_map[pid] for pid in (added_to_cart_ids or []) if pid in hit_map]
            p_hits = [hit_map[pid] for pid in (purchased_ids or []) if pid in hit_map]
            
            # Stage 1 Boost: Brands only (Safe)
            boost_terms = get_shopper_boost_terms(p_hits, c_hits, v_hits)
            if boost_terms:
                boost_query = f"{query_text} {' '.join(boost_terms)}"
                logger.info(f"Applying Brand Boost: Original='{query_text}', Boosted='{boost_query}'")
            
            # Stage 2 Context: Full Profile (Intelligent)
            personalization_context = build_shopper_profile(p_hits, c_hits, v_hits)

        # 2. Execute Search via Meilisearch
        results = await self._execute_meili_search(
            store_id=store_id,
            query_text=boost_query,
            filters=filters,
            limit=limit,
            rerank=rerank,
            personalization_context=personalization_context,
            original_query=query_text # Pass original query for better reranking
        )

        total_ms = (time.time() - start_total) * 1000
        logger.info(f"V3 SEARCH COMPLETED: Store={store_id}, Total={total_ms:.2f}ms")
        return results

    async def _execute_meili_search(
        self,
        store_id: str,
        query_text: str,
        filters: Optional[Dict[str, Any]],
        limit: int,
        rerank: bool,
        personalization_context: Optional[str] = None,
        original_query: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Internal pipeline for Meilisearch Search + Reranking."""
        start_search = time.time()
        
        # 1. Format Filter (Meilisearch syntax)
        meili_filter_str = translate_filters_meili(store_id, filters)

        # 2. Search Call (Standard SDK)
        index = self.meili.client.index(self.meili.index_name)
        logger.info(f"MEILISEARCH EXECUTION: Query='{query_text}', Filters='{meili_filter_str}'")
        search_results = await index.search(
            query_text, 
            filter=meili_filter_str, 
            limit=50 if (rerank or personalization_context) else limit
        )
        hits = search_results.hits
        search_ms = (time.time() - start_search) * 1000

        # 3. Neural Reranking (Stage 2)
        rerank_ms = 0.0
        if rerank and hits:
            start_rerank = time.time()
            try:
                # Use the original clean query for the reranker, combined with the profile
                target_query = original_query or query_text
                if personalization_context:
                    # We blend the profile into the reranker to influence the outcome
                    rerank_query = f"Query: {target_query}. User Profile: {personalization_context}"
                else:
                    rerank_query = target_query
                
                logger.info(f"RERANKER EXECUTION: Query Intent='{rerank_query}'")
                
                documents = [
                    f"Title: {h.get('title', '')}. "
                    f"Brand: {h.get('brand', '')}. "
                    f"Category: {h.get('category', '')}. "
                    f"Description: {h.get('description', '')}."
                    for h in hits
                ]
                rerank_top_n = max(20, limit)
                reranked_indices = await reranker_service.rerank(rerank_query, documents, top_n=rerank_top_n)
                hits = [hits[i] for i in reranked_indices]
            except Exception as e:
                logger.error(f"Reranker failed: {e}")
            
            rerank_ms = (time.time() - start_rerank) * 1000

        logger.info(f"SEARCH LATENCIES: Meili={search_ms:.2f}ms, Rerank={rerank_ms:.2f}ms")
        return [{"product_id": h.get("product_id"), "score": 0.0} for h in hits][:limit]

    async def smart_search_by_text(
        self, 
        store_id: str, 
        query_text: str, 
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        diversity_penalty: float = 0.0,
        rerank: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Executes an AI-enhanced search via Qdrant (Original Logic).
        """
        start_total = time.time()

        # 1. AI Intelligence Layer
        available_categories = store_schema.get_categories(store_id)
        ai_insight = await discovery_intelligence.preprocess_search(query_text, available_categories)

        expanded_query = ai_insight.get("expanded_query", query_text)
        llm_categories = ai_insight.get("categories", [])
        intelligence_ms = ai_insight.get("latency_ms", 0.0)

        merged_filters = (filters or {}).copy()
        if llm_categories and "category" not in merged_filters:
            merged_filters["category"] = llm_categories

        # 3. Internal Vectorization of Expanded Query
        start_embed = time.time()
        query_vectors = await embedding_service.get_embeddings([expanded_query])
        embed_ms = (time.time() - start_embed) * 1000
        query_vector = query_vectors[0]

        # 4. Filter Translation
        q_filter = translate_filters(store_id, merged_filters)

        # 5. Search & Re-rank
        latencies = {}
        results = await self._execute_search_pipeline(
            query_vector=query_vector,
            q_filter=q_filter,
            limit=limit,
            diversity_penalty=diversity_penalty,
            query_text=query_text if rerank else None,
            embed_ms=embed_ms,
            silent=True,
            latency_collector=latencies
        )

        # 6. Graceful Fallback
        fallback_ms = 0.0
        if not results and llm_categories and "category" in merged_filters:
            start_fallback = time.time()
            merged_filters.pop("category", None)
            q_filter_fallback = translate_filters(store_id, merged_filters)
            
            fallback_latencies = {}
            results = await self._execute_search_pipeline(
                query_vector=query_vector,
                q_filter=q_filter_fallback,
                limit=limit,
                diversity_penalty=diversity_penalty,
                query_text=query_text if rerank else None,
                embed_ms=0,
                silent=True,
                latency_collector=fallback_latencies
            )
            fallback_ms = (time.time() - start_fallback) * 1000

        total_ms = (time.time() - start_total) * 1000
        logger.info(f"SMART SEARCH V2 COMPLETE: Store={store_id}, Total={total_ms:.2f}ms")
        return results

    async def search_by_similarity(
        self,
        store_id: str,
        product_id: str,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        diversity_penalty: float = 0.0
    ) -> List[Dict[str, Any]]:
        """Finds items similar to a specific product_id."""
        start_total = time.time()
        # 1. Retrieve Target Vector
        target_points = await self.get_points_by_ids(store_id, [product_id])
        if not target_points:
            return []
        
        target_vector = target_points[0].vector
        q_filter = translate_filters(store_id, filters)

        # 2. Exclude Self
        if not q_filter.must_not: q_filter.must_not = []
        q_filter.must_not.append(q_models.FieldCondition(key="product_id", match=q_models.MatchValue(value=product_id)))

        results = await self._execute_search_pipeline(
            query_vector=target_vector,
            q_filter=q_filter,
            limit=limit,
            diversity_penalty=diversity_penalty
        )
        
        total_ms = (time.time() - start_total) * 1000
        logger.info(f"SIMILARITY SEARCH: Store={store_id}, Product={product_id}, Latency={total_ms:.2f}ms")
        return results

    async def get_complementary_products(
        self,
        store_id: str,
        product_id: str,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        diversity_penalty: float = 0.0
    ) -> List[Dict[str, Any]]:
        """'Complete the Look' - returns one item per complementary category."""
        start_total = time.time()
        target_points = await self.get_points_by_ids(store_id, [product_id])
        if not target_points: return []
        
        target_point = target_points[0]
        target_vector = target_point.vector
        target_category = target_point.payload.get("category")

        q_filter = translate_filters(store_id, filters)
        if not q_filter.must_not: q_filter.must_not = []
        
        # Exclude Self & Category
        q_filter.must_not.append(q_models.FieldCondition(key="product_id", match=q_models.MatchValue(value=product_id)))
        if target_category:
            q_filter.must_not.append(q_models.FieldCondition(key="category", match=q_models.MatchValue(value=target_category)))

        results = await self._execute_search_pipeline(
            query_vector=target_vector,
            q_filter=q_filter,
            limit=limit,
            diversity_penalty=diversity_penalty,
            group_by="category" # Ensure variety
        )

        total_ms = (time.time() - start_total) * 1000
        logger.info(f"COMPLEMENTARY RECOMMENDATION: Store={store_id}, Product={product_id}, Latency={total_ms:.2f}ms")
        return results

    async def _execute_search_pipeline(
        self, 
        query_vector: List[float], 
        q_filter: q_models.Filter, 
        limit: int, 
        diversity_penalty: float,
        group_by: Optional[str] = None,
        query_text: Optional[str] = None,
        embed_ms: float = 0.0,
        silent: bool = False,
        latency_collector: Dict[str, float] = None
    ) -> List[Dict[str, Any]]:
        """Unified internal pipeline for search, grouping, and MMR."""
        apply_diversity = diversity_penalty > 0.0
        apply_reranker = query_text is not None

        fetch_limit = limit or settings.TOP_K
        
        if apply_reranker:
            query_limit = 50 # Stage 1 net for reranker
        elif apply_diversity:
            query_limit = fetch_limit * 5
        else:
            query_limit = fetch_limit

        # Need vectors if we are going to do diversity on reranked hits, 
        # or if apply_diversity is true
        with_vectors = apply_diversity or apply_reranker

        # Stage 1: Fast Retrieval (Track Latency)
        start_qdrant = time.time()
        if group_by:
            results = await self.client.query_points_groups(
                collection_name=self.collection_name,
                query=q_models.NearestQuery(nearest=query_vector),
                query_filter=q_filter,
                limit=query_limit,
                group_by=group_by,
                group_size=1,
                with_vectors=with_vectors
            )
            hits = [g.hits[0] for g in results.groups if g.hits]
        else:
            results = await self.client.query_points(
                collection_name=self.collection_name,
                query=q_models.NearestQuery(nearest=query_vector),
                query_filter=q_filter,
                limit=query_limit,
                with_vectors=with_vectors
            )
            hits = results.points
        qdrant_ms = (time.time() - start_qdrant) * 1000

        rerank_ms = 0.0
        if apply_reranker and hits:
            # Stage 2: Neural Reranking (Track Latency)
            start_rerank = time.time()
            try:
                documents = [
                    f"Title: {h.payload.get('title', '')}. "
                    f"Brand: {h.payload.get('brand', '')}. "
                    f"Category: {h.payload.get('category', '')}. "
                    f"Description: {h.payload.get('description', '')}."
                    for h in hits
                ]
                rerank_top_n = max(20, fetch_limit * 5) if apply_diversity else max(20, fetch_limit)
                
                reranked_indices = await reranker_service.rerank(query_text, documents, top_n=rerank_top_n)
                hits = [hits[i] for i in reranked_indices]
            except Exception as e:
                logger.error(f"Reranker failed, falling back to Qdrant scores: {e}")
                hits = hits[:20]
            rerank_ms = (time.time() - start_rerank) * 1000

        mmr_ms = 0.0
        if apply_diversity and hits:
            # Stage 3: MMR Diversity (Track Latency)
            start_mmr = time.time()
            diverse_results = calculate_mmr(
                candidate_ids=[h.payload.get("product_id") for h in hits],
                candidate_vectors=[h.vector for h in hits],
                candidate_scores=[h.score for h in hits],
                limit=fetch_limit,
                diversity_penalty=diversity_penalty
            )
            mmr_ms = (time.time() - start_mmr) * 1000
            
            if latency_collector is not None:
                latency_collector["qdrant"] = qdrant_ms
                latency_collector["rerank"] = rerank_ms
                latency_collector["mmr"] = mmr_ms
            
            if not silent:
                logger.info(
                    f"SEARCH FLOW LATENCY: "
                    f"Embedding={embed_ms:.2f}ms, "
                    f"VectorFetch={qdrant_ms:.2f}ms, "
                    f"Reranker={rerank_ms:.2f}ms, "
                    f"MMR={mmr_ms:.2f}ms"
                )
            
            return [{"product_id": pid, "score": score} for pid, score in diverse_results]
        
        if latency_collector is not None:
            latency_collector["qdrant"] = qdrant_ms
            latency_collector["rerank"] = rerank_ms
            latency_collector["mmr"] = mmr_ms
            
        if not silent:
            logger.info(
                f"SEARCH FLOW LATENCY: "
                f"Embedding={embed_ms:.2f}ms, "
                f"VectorFetch={qdrant_ms:.2f}ms, "
                f"Reranker={rerank_ms:.2f}ms, "
                f"MMR={mmr_ms:.2f}ms"
            )
        
        return [{"product_id": h.payload.get("product_id"), "score": h.score} for h in hits][:fetch_limit]

    async def get_points_by_ids(self, store_id: str, product_ids: List[str]):
        """Helper to fetch raw points for a set of product IDs."""
        internal_ids = [str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{store_id}_{pid}")) for pid in product_ids]
        return await self.client.retrieve(
            collection_name=self.collection_name,
            ids=internal_ids,
            with_payload=True,
            with_vectors=True
        )

product_discovery = DiscoveryService()
