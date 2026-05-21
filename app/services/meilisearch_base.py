import logging
from meilisearch_python_sdk import AsyncClient
from core.config import settings

logger = logging.getLogger(__name__)

class MeilisearchBaseService:
    """
    Base service for Meilisearch operations.
    Handles client initialization and shared index logic.
    """
    def __init__(self):
        self.client = AsyncClient(settings.MEILI_URL, settings.MEILI_API_KEY)
        self.index_name = settings.COLLECTION_NAME

    async def ensure_index(self):
        """
        Ensures the index exists. 
        Settings migration is now handled by app/migrate_indexes.py.
        """
        try:
            try:
                await self.client.get_index(self.index_name)
            except Exception:
                logger.warning(f"Meilisearch index '{self.index_name}' not found. Please run 'python app/migrate_indexes.py'.")
        except Exception as e:
            logger.error(f"Failed to check Meilisearch index: {str(e)}")

    async def close(self):
        await self.client.close()

    async def get_documents_by_ids(self, product_ids: List[str]) -> List[Dict[str, Any]]:
        """Fetch multiple documents by their product_id from Meilisearch."""
        if not product_ids:
            return []
        
        index = self.client.index(self.index_name)
        # Using the IN operator for efficient batch retrieval
        filter_str = f"product_id IN [{', '.join([f'\"{pid}\"' for pid in product_ids])}]"
        
        # We use an empty query with a filter to retrieve specific IDs
        search_results = await index.search("", filter=filter_str, limit=len(product_ids))
        return search_results.hits
