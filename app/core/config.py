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
    
    # Google Gemini AI Configuration (LangChain Embeddings & Chat)
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_EMBEDDING_MODEL: str = "models/gemini-embedding-001"
    GEMINI_CHAT_MODEL: str = "gemini-3.5-flash-lite"
    
    # Admin Configuration
    ADMIN_API_KEY: str = "admin_secret_key"
    
    # Recommendation Weights
    WEIGHT_VIEW: float = 1.0
    WEIGHT_CART: float = 3.0
    WEIGHT_PURCHASE: float = 5.0
    
    # System Configuration
    VECTOR_DIMENSION: int = 768
    TOP_K: int = 10
    
    # Rate Limiting (Tenant-Only)
    RATE_LIMIT_STOREFRONT: str = "300/minute"
    RATE_LIMIT_SYNC: str = "20/minute"

    model_config = SettingsConfigDict(env_file=(".env", "app/.env"), extra="ignore")

settings = Settings()
