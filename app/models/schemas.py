from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

class ProductMetadata(BaseModel):
    # Numeric Attributes (Indexed as Range)
    price: List[float] = Field(default_factory=list)
    discount: Optional[float] = None
    rating: Optional[float] = None
    weight: List[float] = Field(default_factory=list)
    
    # Variant / Physical Attributes (Indexed as Keyword)
    color: List[str] = Field(default_factory=list)
    size: List[str] = Field(default_factory=list)
    material: List[str] = Field(default_factory=list)
    gender: List[str] = Field(default_factory=list)
    age_group: List[str] = Field(default_factory=list)
    season: List[str] = Field(default_factory=list)
    collection: List[str] = Field(default_factory=list)
    
    # State Attributes (Indexed as Boolean)
    is_available: bool = True

class ProductUpsert(BaseModel):
    # 1. Core Identity
    product_id: str
    
    # 2. Search Core (Top-level fields used for Vectorization)
    title: str
    description: str
    brand: str
    category: str 
    tags: List[str]
    
    # 3. Commerce Metadata (Nested object for Filtering)
    metadata: ProductMetadata

class SyncResponse(BaseModel):
    status: str
    message: str
    count: Optional[int] = 0

class DebugRequest(BaseModel):
    product_ids: List[str]

class SearchRequest(BaseModel):
    query_text: str # Query text is required for semantic search
    filters: Optional[Dict[str, Any]] = {}
    limit: Optional[int] = 10
    diversity_penalty: float = Field(default=0.0, ge=0.0, le=1.0)
    semantic_ratio: float = Field(default=0.5, ge=0.0, le=1.0)
    rerank: bool = True

class SearchV3Request(BaseModel):
    query_text: str 
    filters: Optional[Dict[str, Any]] = {}
    limit: Optional[int] = 10
    rerank: bool = True
    personalize: bool = True # Toggle for vectorless personalization
    # Personalization History (Vectorless - V3 Only)
    viewed_ids: Optional[List[str]] = Field(default_factory=list)
    added_to_cart_ids: Optional[List[str]] = Field(default_factory=list)
    purchased_ids: Optional[List[str]] = Field(default_factory=list)

class SimilarRequest(BaseModel):
    filters: Optional[Dict[str, Any]] = {}
    limit: Optional[int] = 10
    diversity_penalty: float = Field(default=0.0, ge=0.0, le=1.0)
    semantic_ratio: float = Field(default=0.5, ge=0.0, le=1.0)

class ComplementaryRequest(BaseModel):
    filters: Optional[Dict[str, Any]] = {}
    limit: Optional[int] = 10
    diversity_penalty: float = Field(default=0.0, ge=0.0, le=1.0)
    semantic_ratio: float = Field(default=0.5, ge=0.0, le=1.0)

class RecommendRequest(BaseModel):
    viewed_ids: Optional[List[str]] = Field(default_factory=list)
    added_to_cart_ids: Optional[List[str]] = Field(default_factory=list)
    purchased_ids: Optional[List[str]] = Field(default_factory=list)
    filters: Optional[Dict[str, Any]] = {}
    limit: Optional[int] = 10
    diversity_penalty: float = Field(default=0.0, ge=0.0, le=1.0)

class RecommendV3Request(BaseModel):
    viewed_ids: Optional[List[str]] = Field(default_factory=list)
    added_to_cart_ids: Optional[List[str]] = Field(default_factory=list)
    purchased_ids: Optional[List[str]] = Field(default_factory=list)
    filters: Optional[Dict[str, Any]] = {}
    limit: Optional[int] = 10
    # Note: No rerank or diversity_penalty as this is Meilisearch-only v3

class ProductResponse(BaseModel):
    product_id: str
    score: float

class SearchResponse(BaseModel):
    status: str
    results: List[ProductResponse]

class StoreStatsResponse(BaseModel):
    store_id: str
    product_count: int
    status: str = "active"

class SystemInfo(BaseModel):
    version: str
    status: str
    uptime_status: str

class CollectionMetrics(BaseModel):
    name: str
    total_points: int
    indexed_vectors: int
    segments_count: int
    optimizer_status: str
    vectors_config: Any

class TenantInsight(BaseModel):
    total_active_stores: int
    top_5_tenants: List[Dict[str, Any]]

class SystemStatsResponse(BaseModel):
    system: SystemInfo
    collection_metrics: CollectionMetrics
    tenant_insight: TenantInsight

class JinaHealth(BaseModel):
    status: str
    latency_ms: float

class QdrantHealth(BaseModel):
    status: str
    optimizer_status: str
    segments_count: int

class DependenciesHealth(BaseModel):
    jina_ai: JinaHealth
    qdrant: QdrantHealth

class HealthResponse(BaseModel):
    system: str
    dependencies: DependenciesHealth

class CategoryNormalizationRequest(BaseModel):
    categories: List[str]

class CategoryNormalizationResponse(BaseModel):
    status: str
    normalized_groups: Dict[str, List[str]]

class AttributeNormalizationRequest(BaseModel):
    values: List[str]

class AttributeNormalizationResponse(BaseModel):
    status: str
    attribute: str
    normalized_groups: Dict[str, List[str]]

class BulkAttributeNormalizationRequest(BaseModel):
    color: Optional[List[str]] = Field(default_factory=list)
    size: Optional[List[str]] = Field(default_factory=list)
    material: Optional[List[str]] = Field(default_factory=list)
    gender: Optional[List[str]] = Field(default_factory=list)

class BulkAttributeNormalizationResponse(BaseModel):
    status: str
    color: Optional[Dict[str, List[str]]] = None
    size: Optional[Dict[str, List[str]]] = None
    material: Optional[Dict[str, List[str]]] = None
    gender: Optional[Dict[str, List[str]]] = None
