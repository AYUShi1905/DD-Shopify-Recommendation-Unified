from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    # Qdrant Configuration
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_API_KEY: Optional[str] = None
    COLLECTION_NAME: str = "Shopify-recommendation-unified"
    
    # Meilisearch Configuration
    MEILI_URL: str = "http://localhost:7700"
    MEILI_API_KEY: Optional[str] = None
    
    # Jina AI Configuration
    JINA_API_KEY: Optional[str] = None
    JINA_EMBEDDING_URL: str = "https://api.jina.ai/v1/embeddings"
    JINA_EMBEDDING_MODEL: str = "jina-embeddings-v2-base-en"
    JINA_RERANKER_MODEL: str = "jina-reranker-v2-base-multilingual"
    
    # Gemini AI Configuration
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-3.1-flash-lite-preview"
    
    # Groq AI Configuration
    GROQ_API_KEY: Optional[str] = None
    GROQ_MODEL: str = "llama-3.1-8b-instant"
    
    # Admin Configuration
    ADMIN_API_KEY: str  # Change in production
    
    # Recommendation Weights
    WEIGHT_VIEW: float = 1.0
    WEIGHT_CART: float = 3.0
    WEIGHT_PURCHASE: float = 5.0
    
    # System Configuration
    VECTOR_DIMENSION: int = 768
    TOP_K: int = 10
    
    # Rate Limiting (Tenant-Only)
    RATE_LIMIT_STOREFRONT: str = "300/minute"  # store_id based (5 req/sec)
    RATE_LIMIT_SYNC: str = "20/minute"         # store_id based

    
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
