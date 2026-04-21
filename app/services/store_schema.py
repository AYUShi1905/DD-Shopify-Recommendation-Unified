import logging
from typing import Dict, List, Set, Any
from qdrant_client.http import models as q_models

logger = logging.getLogger(__name__)

class StoreSchemaService:
    """
    Simple in-memory storage for store-specific metadata like categories.
    """
    def __init__(self):
        # store_id -> set of categories
        self._categories: Dict[str, Set[str]] = {}

    async def initialize_from_db(self, qdrant_client: Any, collection_name: str):
        """
        Scans the collection to populate the schema cache with existing data.
        Runs on server startup.
        """
        logger.info("Initializing Store Schema Cache from Qdrant...")
        try:
            # We use scroll to fetch unique store_id and category pairs
            # For large datasets, we fetch in chunks
            offset = None
            total_processed = 0
            
            while True:
                points, offset = await qdrant_client.scroll(
                    collection_name=collection_name,
                    limit=1000,
                    with_payload=["store_id", "category"],
                    with_vectors=False,
                    offset=offset
                )
                
                for point in points:
                    store_id = point.payload.get("store_id")
                    category = point.payload.get("category")
                    
                    if store_id and category:
                        if store_id not in self._categories:
                            self._categories[store_id] = set()
                        self._categories[store_id].add(category)
                
                total_processed += len(points)
                if not offset:
                    break
            
            # print(self._categories)
            logger.info(f"Schema Cache Initialized: Found {len(self._categories)} stores and processed {total_processed} points.")
            
        except Exception as e:
            logger.error(f"Failed to initialize store schema from DB: {str(e)}")

    def update_categories(self, store_id: str, categories: List[str]):
        """Updates the known categories for a store."""
        if not categories:
            return
            
        if store_id not in self._categories:
            self._categories[store_id] = set()
            
        for cat in categories:
            if cat:
                self._categories[store_id].add(cat)
        
        logger.info(f"Updated schema for store {store_id}. Total categories: {len(self._categories[store_id])}")

    def get_categories(self, store_id: str) -> List[str]:
        """Returns a list of unique categories for a store."""
        return list(self._categories.get(store_id, []))

store_schema = StoreSchemaService()
