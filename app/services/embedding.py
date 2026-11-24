import logging
import time
from typing import List, Dict, Any, Optional
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from core.config import settings

logger = logging.getLogger(__name__)

class GoogleGenAIEmbeddingsService:
    """
    Vectorization service powered by Google Generative AI (gemini-embedding-001)
    via LangChain (langchain-google-genai).
    Produces 768-dimensional text embeddings matching the Qdrant schema.
    """
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.model_name = settings.GEMINI_EMBEDDING_MODEL
        self.dimension = settings.VECTOR_DIMENSION
        self._client: Optional[GoogleGenerativeAIEmbeddings] = None

        if not self.api_key:
            logger.warning("GEMINI_API_KEY is not set. Google GenAI embedding service requests will fail.")
        else:
            self._init_client()

    def _init_client(self):
        self._client = GoogleGenerativeAIEmbeddings(
            model=self.model_name,
            output_dimensionality=self.dimension,
            google_api_key=self.api_key
        )
        logger.info(f"Google GenAI Embeddings client initialized ({self.model_name}, dim={self.dimension}).")

    @property
    def client(self) -> GoogleGenerativeAIEmbeddings:
        if self._client is None:
            if not settings.GEMINI_API_KEY:
                raise ValueError("GEMINI_API_KEY is not configured.")
            self.api_key = settings.GEMINI_API_KEY
            self._init_client()
        return self._client

    async def get_embeddings(self, texts: List[str]) -> List[List[float]]:
        """
        Batch vectorizes text fields via Google GenAI.
        Logs latency and document count.
        """
        if not texts:
            return []

        start_time = time.time()
        try:
            embeddings = await self.client.aembed_documents(texts)
            latency_ms = (time.time() - start_time) * 1000
            logger.info(
                f"GOOGLE GENAI VECTORIZATION: "
                f"Latency={latency_ms:.2f}ms, "
                f"Count={len(texts)}"
            )
            return embeddings
        except Exception as e:
            logger.error(f"Error during Google GenAI vectorization: {str(e)}")
            raise

    async def get_query_embedding(self, text: str) -> List[float]:
        """
        Vectorizes a single query string via Google GenAI.
        """
        if not text:
            return [0.0] * self.dimension

        start_time = time.time()
        try:
            embedding = await self.client.aembed_query(text)
            latency_ms = (time.time() - start_time) * 1000
            logger.info(
                f"GOOGLE GENAI QUERY VECTORIZATION: "
                f"Latency={latency_ms:.2f}ms"
            )
            return embedding
        except Exception as e:
            logger.error(f"Error during Google GenAI query vectorization: {str(e)}")
            raise

    async def check_health(self) -> Dict[str, Any]:
        """
        Checks Google GenAI API health by measuring latency for a minimal query embedding.
        """
        if not settings.GEMINI_API_KEY and not self.api_key:
            return {"status": "unhealthy", "latency_ms": 0.0, "error": "API Key missing"}

        start_time = time.time()
        try:
            await self.client.aembed_query("health_check")
            latency = (time.time() - start_time) * 1000
            return {"status": "healthy", "latency_ms": round(latency, 2)}
        except Exception as e:
            logger.error(f"Google GenAI health check failed: {str(e)}")
            return {"status": "unhealthy", "latency_ms": 0.0, "error": str(e)}

    async def close(self):
        """No persistent connection pool requires explicit close for LangChain Google GenAI."""
        pass

embedding_service = GoogleGenAIEmbeddingsService()
