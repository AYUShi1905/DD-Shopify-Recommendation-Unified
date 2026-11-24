import logging
from typing import Optional
from qdrant_client import AsyncQdrantClient
from core.config import settings

logger = logging.getLogger(__name__)

class QdrantBaseService:
    """
    Base service for Qdrant operations. 
    Manages a shared singleton AsyncQdrantClient to optimize connection pooling.
    Supports HTTP(S) remote cluster, local storage path, or in-memory mode (:memory:).
    """
    _client: Optional[AsyncQdrantClient] = None

    def __init__(self):
        self.collection_name = settings.COLLECTION_NAME
        self.vector_size = settings.VECTOR_DIMENSION

    @property
    def client(self) -> AsyncQdrantClient:
        """Returns the shared singleton Qdrant client."""
        if QdrantBaseService._client is None:
            logger.info(f"Initializing shared AsyncQdrantClient singleton ({settings.QDRANT_URL})...")
            if settings.QDRANT_URL == ":memory:":
                QdrantBaseService._client = AsyncQdrantClient(location=":memory:")
            elif settings.QDRANT_URL.startswith("http://") or settings.QDRANT_URL.startswith("https://"):
                QdrantBaseService._client = AsyncQdrantClient(
                    url=settings.QDRANT_URL,
                    api_key=settings.QDRANT_API_KEY
                )
            else:
                QdrantBaseService._client = AsyncQdrantClient(path=settings.QDRANT_URL)
        return QdrantBaseService._client

    async def close(self):
        """Gracefully close the shared Qdrant client connection."""
        if QdrantBaseService._client:
            logger.info("Closing shared AsyncQdrantClient singleton...")
            await QdrantBaseService._client.close()
            QdrantBaseService._client = None
