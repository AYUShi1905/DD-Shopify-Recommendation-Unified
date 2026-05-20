import asyncio
import logging
from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as q_models
from meilisearch_python_sdk import AsyncClient
from meilisearch_python_sdk.models.settings import MeilisearchSettings
from core.config import settings

# Configure Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("migration")

async def migrate_qdrant(client: AsyncQdrantClient, collection_name: str):
    """Handles Qdrant-specific payload indexing."""
    logger.info(f"--- Starting Qdrant Migration: {collection_name} ---")

    # 1. Old indexes to REMOVE (Flattened ones)
    old_fields = [
        "product_type", "collection", "color", "size", "material", "gender", 
        "age_group", "season", "price", "discount", "rating", "weight", "is_available"
    ]
    
    for field in old_fields:
        try:
            await client.delete_payload_index(collection_name, field)
            logger.info(f"Deleted old index: {field}")
        except Exception:
            logger.debug(f"Old index {field} did not exist or could not be deleted.")

    # 2. NEW Nested Metadata Indexes to CREATE
    meta_categorical = ["color", "size", "material", "gender", "age_group", "season", "collection"]
    for field in meta_categorical:
        logger.info(f"Creating nested index: metadata.{field}")
        await client.create_payload_index(
            collection_name=collection_name,
            field_name=f"metadata.{field}",
            field_schema="keyword"
        )
    
    meta_numeric = ["price", "discount", "rating", "weight"]
    for field in meta_numeric:
        logger.info(f"Creating nested index: metadata.{field}")
        await client.create_payload_index(
            collection_name=collection_name,
            field_name=f"metadata.{field}",
            field_schema="integer" if field == "weight" else "float"
        )
    
    logger.info("Creating nested index: metadata.is_available")
    await client.create_payload_index(
        collection_name=collection_name,
        field_name="metadata.is_available",
        field_schema="bool"
    )

    # 3. Ensure Root Search Core Indexes
    root_categorical = ["product_id", "brand", "category", "tags"]
    for field in root_categorical:
        logger.info(f"Ensuring root index: {field}")
        await client.create_payload_index(
            collection_name=collection_name,
            field_name=field,
            field_schema="keyword"
        )

async def migrate_meilisearch():
    """Handles Meilisearch-specific index settings."""
    client = AsyncClient(settings.MEILI_URL, settings.MEILI_API_KEY)
    index_name = settings.COLLECTION_NAME
    logger.info(f"--- Starting Meilisearch Migration: {index_name} ---")

    try:
        # 1. Create index if it doesn't exist
        try:
            await client.get_index(index_name)
        except Exception:
            logger.info(f"Creating new Meilisearch index: {index_name}")
            await client.create_index(index_name, primary_key="id")
        
        index = client.index(index_name)
        
        # 2. Configure Settings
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
        logger.info(f"Meilisearch settings update triggered (Task ID: {task.task_uid})")
        
    except Exception as e:
        logger.error(f"Meilisearch migration FAILED: {str(e)}")
    finally:
        await client.close()

async def run_migrations():
    # Qdrant Migration
    q_client = AsyncQdrantClient(url=settings.QDRANT_URL, api_key=settings.QDRANT_API_KEY)
    try:
        await migrate_qdrant(q_client, settings.COLLECTION_NAME)
    finally:
        await q_client.close()

    # Meilisearch Migration
    await migrate_meilisearch()

    logger.info("### ALL MIGRATIONS COMPLETED SUCCESSFULLY ###")

if __name__ == "__main__":
    import sys
    import os
    sys.path.append(os.path.join(os.getcwd(), "app"))
    asyncio.run(run_migrations())
