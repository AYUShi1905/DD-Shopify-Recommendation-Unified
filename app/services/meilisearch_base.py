import logging
from meilisearch_python_sdk import AsyncClient
from meilisearch_python_sdk.models.settings import MeilisearchSettings
from core.config import settings
from typing import Optional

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
        """Ensures the index exists and has the correct settings for Hybrid Search."""
        try:
            # 1. Create index if it doesn't exist
            try:
                await self.client.get_index(self.index_name)
            except Exception:
                logger.info(f"Initializing Meilisearch index: {self.index_name}")
                await self.client.create_index(self.index_name, primary_key="id")
            
            index = self.client.index(self.index_name)
            
            # 2. Configure Settings
            # We want to enable Hybrid Search by configuring an embedder.
            # Since we provide vectors from Jina, we use 'userProvided'.
            settings_update = MeilisearchSettings(
                filterable_attributes=[
                    "store_id", "product_id", "brand", "category", "tags",
                    "metadata.color", "metadata.size", "metadata.material", 
                    "metadata.gender", "metadata.age_group", "metadata.season", 
                    "metadata.collection", "metadata.price", "metadata.discount", 
                    "metadata.rating", "metadata.weight", "metadata.is_available"
                ],
                searchable_attributes=[
                    "title", "description", "brand", "category", "tags"
                ],
                embedders={
                    "default": {
                        "source": "userProvided",
                        "dimensions": settings.VECTOR_DIMENSION
                    }
                }
            )
            
            task = await index.update_settings(settings_update)
            logger.info(f"Meilisearch index '{self.index_name}' settings update triggered: {task.task_uid}")
            
        except Exception as e:
            logger.error(f"Failed to ensure Meilisearch index: {str(e)}")

    async def close(self):
        await self.client.close()
