from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any, Union

class ProductMetadata(BaseModel):
    model_config = ConfigDict(extra="allow")

    # Numeric Attributes (Indexed as Range)
    price: Optional[Union[float, List[float]]] = None
    discount: Optional[float] = None
    rating: Optional[float] = None
    weight: Optional[Union[float, List[float]]] = None
    
    # Variant / Physical Attributes (Indexed as Keyword)
    color: Optional[Union[str, List[str]]] = None
    size: Optional[Union[str, List[str]]] = None
    material: Optional[Union[str, List[str]]] = None
    gender: Optional[Union[str, List[str]]] = None
    age_group: Optional[Union[str, List[str]]] = None
    season: Optional[Union[str, List[str]]] = None
    collection: Optional[Union[str, List[str]]] = None
    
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
    metadata: Union[ProductMetadata, Dict[str, Any]] = Field(default_factory=dict)

class SyncResponse(BaseModel):
    status: str
    message: str
    count: Optional[int] = 0

class SyncQueuedResponse(BaseModel):
    status: str = "queued"
    message: str
    sync_id: str
    store_id: str
    total_products: int
    total_batches: int
    batch_size: int

class SyncStatusResponse(BaseModel):
    sync_id: str
    store_id: str
    status: str
    total_products: int
    total_batches: int
    completed_batches: int
    failed_batches: int
    synced_products: int
    skipped_deleted: int
    last_error: Optional[str] = None

class DebugRequest(BaseModel):
    product_ids: List[str]

class SearchRequest(BaseModel):
    query_text: str
    filters: Optional[Dict[str, Any]] = {}
    limit: Optional[int] = 10

class SimilarRequest(BaseModel):
    filters: Optional[Dict[str, Any]] = {}
    limit: Optional[int] = 10
    diversity_penalty: float = Field(default=0.0, ge=0.0, le=1.0)

class ComplementaryRequest(BaseModel):
    filters: Optional[Dict[str, Any]] = {}
    limit: Optional[int] = 10
    diversity_penalty: float = Field(default=0.0, ge=0.0, le=1.0)

class RecommendRequest(BaseModel):
    viewed_ids: Optional[List[str]] = Field(default_factory=list)
    added_to_cart_ids: Optional[List[str]] = Field(default_factory=list)
    purchased_ids: Optional[List[str]] = Field(default_factory=list)
    filters: Optional[Dict[str, Any]] = {}
    limit: Optional[int] = 10
    diversity_penalty: float = Field(default=0.0, ge=0.0, le=1.0)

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

class EmbeddingHealth(BaseModel):
    status: str
    latency_ms: float

class QdrantHealth(BaseModel):
    status: str
    optimizer_status: str
    segments_count: int

class DependenciesHealth(BaseModel):
    embedding: EmbeddingHealth
    qdrant: QdrantHealth

class HealthResponse(BaseModel):
    system: str
    dependencies: DependenciesHealth

class BulkAttributeNormalizationRequest(BaseModel):
    # Dynamic dictionary: { "attribute_name": ["val1", "val2", ...] }
    attributes: Dict[str, List[str]]

class BulkAttributeNormalizationResponse(BaseModel):
    status: str
    normalized_groups: Dict[str, Dict[str, List[str]]]

class StoreOnboardRequest(BaseModel):
    # Mapping of custom attribute name to type: "keyword", "float", "integer", "boolean"
    custom_attributes: Optional[Dict[str, str]] = Field(default_factory=dict)

class StoreOnboardResponse(BaseModel):
    status: str
    message: str
    store_id: str
    collection: str
    filterable_attributes: List[str]

class StoreAttributeRequest(BaseModel):
    attribute_name: str
    type: str = Field(description="One of: 'keyword', 'float', 'integer', 'boolean'")

class StoreAttributeResponse(BaseModel):
    status: str
    message: str
    store_id: str
    attribute_name: str
    type: str

class StoreAttributesResponse(BaseModel):
    store_id: str
    collection: str
    filterable_attributes: Dict[str, str]
