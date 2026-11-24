import asyncio
from fastapi import APIRouter
from models.schemas import HealthResponse, EmbeddingHealth, QdrantHealth, DependenciesHealth
from services.embedding import embedding_service
from services.admin import admin_service

router = APIRouter()

@router.get("/", response_model=HealthResponse)
async def get_health():
    """
    Detailed health check endpoint assessing Google GenAI latency and Qdrant segment health.
    """
    embed_result, qdrant_result = await asyncio.gather(
        embedding_service.check_health(),
        admin_service.get_health_status()
    )

    system_status = "healthy"
    if embed_result.get("status") != "healthy" or qdrant_result.get("status") == "unhealthy":
        system_status = "degraded"

    embed_health = EmbeddingHealth(
        status=embed_result.get("status", "unknown"),
        latency_ms=embed_result.get("latency_ms", 0.0)
    )

    return HealthResponse(
        system=system_status,
        dependencies=DependenciesHealth(
            embedding=embed_health,
            jina_ai=embed_health,
            qdrant=QdrantHealth(
                status=qdrant_result.get("status", "unknown"),
                optimizer_status=qdrant_result.get("optimizer_status", "unknown"),
                segments_count=qdrant_result.get("segments_count", 0)
            )
        )
    )
