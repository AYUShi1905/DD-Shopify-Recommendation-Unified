import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from api.sync import router as sync_router
from api.search import router as search_router
from api.recommend import router as recommend_router
from api.admin import router as admin_router
from api.health import router as health_router
from api.utils import router as utils_router
from services.indexer import product_indexer
from services.meilisearch_base import MeilisearchBaseService
from services.queue import queue_service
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
logging.getLogger("httpx2").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

logger = logging.getLogger("main")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # STARTUP: Validate Qdrant & Meilisearch Cluster Connectivity
    logger.info("SYSTEM STARTUP: Validating Database Connections...")
    meili_service = MeilisearchBaseService()
    try:
        qdrant_colls = await product_indexer.client.get_collections()
        active_store_colls = [c.name for c in qdrant_colls.collections if c.name.startswith("store_")]
        
        meili_indexes = await meili_service.client.get_indexes()
        active_meili = [idx.uid for idx in (meili_indexes or []) if idx.uid.startswith("store_")]
        
        logger.info(
            f"SYSTEM READY: Multi-Tenant Core Active. "
            f"Active Qdrant Stores: {len(active_store_colls)}, "
            f"Active Meilisearch Stores: {len(active_meili)}"
        )
    except Exception as e:
        logger.error(f"SYSTEM CRITICAL: Failed to validate database clusters at startup: {str(e)}")

    try:
        await queue_service.init_pool()
    except Exception as e:
        logger.error(f"SYSTEM CRITICAL: Failed to connect Redis/arq queue pool at startup: {str(e)}")
    
    yield
    
    # SHUTDOWN: Clean up resources
    logger.info("SYSTEM SHUTDOWN: Closing connections...")
    await queue_service.close_pool()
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
app.include_router(utils_router, prefix="/utils", tags=["Utils"])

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
