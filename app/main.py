import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from api.sync import router as sync_router
from api.search import router as search_router
from api.recommend import router as recommend_router
from api.admin import router as admin_router
from api.health import router as health_router
from services.indexer import product_indexer
from services.meilisearch_base import MeilisearchBaseService
from core.config import settings
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from utils.limiter import limiter
from fastapi.responses import PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware

# Configure Structured Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
# Silence verbose third-party logs
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

logger = logging.getLogger("main")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # STARTUP: Pre-initialize Qdrant & Meilisearch indexes
    logger.info("SYSTEM STARTUP: Validating Database Connections...")
    meili_service = MeilisearchBaseService()
    try:
        # 1. Initialize Qdrant Collection & Payload Indexes
        await product_indexer.ensure_collection()
        
        # 2. Initialize Meilisearch Index
        await meili_service.ensure_index()
        
        logger.info(f"SYSTEM READY: Shared indexes for '{settings.COLLECTION_NAME}' are active and optimized.")
    except Exception as e:
        logger.error(f"SYSTEM CRITICAL: Failed to initialize databases at startup: {str(e)}")
    
    yield
    
    # SHUTDOWN: Clean up resources
    logger.info("SYSTEM SHUTDOWN: Closing connections...")
    await product_indexer.close()
    await meili_service.close()

app = FastAPI(
    title="Unified Shopify Recommendation Engine",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize Limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Register Routers
app.include_router(sync_router, prefix="/sync", tags=["Sync"])
app.include_router(search_router, prefix="/search", tags=["Search"])
app.include_router(recommend_router, prefix="/recommend", tags=["Recommend"])
app.include_router(admin_router, prefix="/admin", tags=["Admin"])
app.include_router(health_router, prefix="/health", tags=["Health"])

@app.get("/")
async def root():
    logger.info("Root endpoint accessed.")
    return {"message": "Unified Shopify Recommendation Engine API is running - Clean Modernized Core Active"}

@app.get("/ping", response_class=PlainTextResponse)
async def ping():
    return "Server is alive."

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
