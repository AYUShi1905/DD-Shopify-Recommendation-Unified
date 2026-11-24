import logging
import uuid
import re
from typing import List, Dict, Any, Optional
from fastapi import HTTPException
from qdrant_client.http import models as q_models
from services.qdrant_base import QdrantBaseService
from services.meilisearch_base import MeilisearchBaseService
from utils.tenant import get_tenant_collection_name, validate_attribute_name
from core.config import settings

logger = logging.getLogger(__name__)

TYPE_MAP = {
    "keyword": "keyword",
    "str": "keyword",
    "string": "keyword",
    "float": "float",
    "number": "float",
    "int": "integer",
    "integer": "integer",
    "bool": "bool",
    "boolean": "bool"
}

class AdminService(QdrantBaseService):
    """
    Handles Multi-Tenant Lifecycle, Store Onboarding, Dynamic Attributes, and Debugging operations.
    """
    def __init__(self):
        super().__init__()
        self.meili = MeilisearchBaseService()

    async def store_exists(self, store_id: str) -> bool:
        """Checks if a tenant store collection exists in Qdrant."""
        try:
            coll_name = get_tenant_collection_name(store_id)
            collections = await self.client.get_collections()
            return any(c.name == coll_name for c in collections.collections)
        except Exception as e:
            logger.error(f"Failed to check store existence for {store_id}: {str(e)}")
            return False

    async def onboard_store(self, store_id: str, custom_attributes: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """
        Onboards a new tenant store by creating its dedicated Qdrant collection
        and Meilisearch index with default core indexes plus any custom merchant attributes.
        """
        coll_name = get_tenant_collection_name(store_id)
        custom_attributes = custom_attributes or {}

        # 1. Setup Qdrant Collection
        collections = await self.client.get_collections()
        exists = any(c.name == coll_name for c in collections.collections)

        if not exists:
            logger.info(f"Creating isolated Qdrant collection: {coll_name}")
            await self.client.create_collection(
                collection_name=coll_name,
                vectors_config=q_models.VectorParams(
                    size=self.vector_size,
                    distance=q_models.Distance.COSINE
                ),
                hnsw_config=q_models.HnswConfigDiff(
                    m=0,
                    payload_m=16
                )
            )

        # 2. Setup Default Qdrant Payload Indexes
        default_keywords = ["product_id", "brand", "category", "tags"]
        for field in default_keywords:
            try:
                await self.client.create_payload_index(
                    collection_name=coll_name,
                    field_name=field,
                    field_schema="keyword"
                )
            except Exception:
                pass

        # Default commerce indexes
        for field, schema in [("metadata.price", "float"), ("metadata.is_available", "bool")]:
            try:
                await self.client.create_payload_index(
                    collection_name=coll_name,
                    field_name=field,
                    field_schema=schema
                )
            except Exception:
                pass

        # 3. Setup Custom Attribute Indexes
        registered_attrs = {}
        for attr_name, attr_type in custom_attributes.items():
            clean_name = validate_attribute_name(attr_name)
            target_type = TYPE_MAP.get(attr_type.lower())
            if not target_type:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unsupported attribute type '{attr_type}' for '{attr_name}'. Supported: keyword, float, integer, boolean."
                )
            field_path = f"metadata.{clean_name}"
            try:
                await self.client.create_payload_index(
                    collection_name=coll_name,
                    field_name=field_path,
                    field_schema=target_type
                )
            except Exception:
                pass
            registered_attrs[clean_name] = target_type

        # 4. Setup Meilisearch Index
        try:
            meili_index = self.meili.client.index(coll_name)
            try:
                await self.meili.client.get_index(coll_name)
            except Exception:
                await self.meili.client.create_index(coll_name, primary_key="id")

            # Update Filterable Attributes
            filterable_list = [
                "product_id", "brand", "category", "tags",
                "metadata.price", "metadata.is_available"
            ]
            for clean_name in registered_attrs.keys():
                attr_path = f"metadata.{clean_name}"
                if attr_path not in filterable_list:
                    filterable_list.append(attr_path)

            await meili_index.update_filterable_attributes(filterable_list)
        except Exception as e:
            logger.error(f"Meilisearch onboarding error for {coll_name}: {str(e)}")

        return {
            "status": "success",
            "message": f"Store '{store_id}' successfully onboarded.",
            "store_id": store_id,
            "collection": coll_name,
            "filterable_attributes": filterable_list
        }

    async def add_store_attribute(self, store_id: str, attribute_name: str, attr_type: str) -> Dict[str, Any]:
        """
        Dynamically adds a new filterable attribute index to an existing store.
        """
        if not await self.store_exists(store_id):
            raise HTTPException(
                status_code=404,
                detail=f"Store '{store_id}' is not onboarded. Call POST /admin/{store_id}/onboard first."
            )

        coll_name = get_tenant_collection_name(store_id)
        clean_name = validate_attribute_name(attribute_name)
        target_type = TYPE_MAP.get(attr_type.lower())
        if not target_type:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported attribute type '{attr_type}'. Supported: keyword, float, integer, boolean."
            )

        field_path = f"metadata.{clean_name}"

        # 1. Add Qdrant Payload Index
        try:
            await self.client.create_payload_index(
                collection_name=coll_name,
                field_name=field_path,
                field_schema=target_type
            )
        except Exception as e:
            logger.warning(f"Qdrant attribute index warning for {field_path}: {str(e)}")

        # 2. Add to Meilisearch Filterable Attributes
        try:
            meili_index = self.meili.client.index(coll_name)
            current_filterables = await meili_index.get_filterable_attributes() or []
            if field_path not in current_filterables:
                current_filterables.append(field_path)
                await meili_index.update_filterable_attributes(current_filterables)
        except Exception as e:
            logger.error(f"Meilisearch attribute update failed: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Failed to update Meilisearch index: {str(e)}")

        return {
            "status": "success",
            "message": f"Attribute '{clean_name}' successfully added to store '{store_id}'.",
            "store_id": store_id,
            "attribute_name": clean_name,
            "type": target_type
        }

    async def get_store_attributes(self, store_id: str) -> Dict[str, Any]:
        """
        Retrieves all currently indexed filterable attributes and their types for a store.
        """
        if not await self.store_exists(store_id):
            raise HTTPException(
                status_code=404,
                detail=f"Store '{store_id}' is not onboarded. Call POST /admin/{store_id}/onboard first."
            )

        coll_name = get_tenant_collection_name(store_id)
        try:
            coll_info = await self.client.get_collection(coll_name)
            schema_map = {}
            if hasattr(coll_info, "payload_schema") and coll_info.payload_schema:
                for field, params in coll_info.payload_schema.items():
                    schema_map[field] = getattr(params, "data_type", str(params))

            return {
                "store_id": store_id,
                "collection": coll_name,
                "filterable_attributes": schema_map
            }
        except Exception as e:
            logger.error(f"Failed to fetch store attributes for {store_id}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to retrieve store attributes.")

    async def delete_store(self, store_id: str) -> Dict[str, Any]:
        """
        Drops the store's dedicated Qdrant collection and Meilisearch index cleanly.
        """
        coll_name = get_tenant_collection_name(store_id)
        
        # 1. Drop Qdrant Collection
        try:
            collections = await self.client.get_collections()
            if any(c.name == coll_name for c in collections.collections):
                await self.client.delete_collection(coll_name)
                logger.info(f"Dropped Qdrant collection: {coll_name}")
        except Exception as e:
            logger.error(f"Failed to delete Qdrant collection {coll_name}: {str(e)}")

        # 2. Drop Meilisearch Index
        try:
            await self.meili.client.index(coll_name).delete_if_exists()
            logger.info(f"Dropped Meilisearch index: {coll_name}")
        except Exception as e:
            logger.warning(f"Meilisearch index {coll_name} deletion warning: {str(e)}")

        return {
            "status": "success",
            "message": f"Store '{store_id}' data has been completely removed from all engines."
        }

    async def get_store_stats(self, store_id: str) -> Dict[str, Any]:
        """Retrieves product count and status for a specific tenant store."""
        coll_name = get_tenant_collection_name(store_id)
        try:
            collections = await self.client.get_collections()
            exists = any(c.name == coll_name for c in collections.collections)
            if not exists:
                return {
                    "store_id": store_id,
                    "product_count": 0,
                    "status": "not_onboarded"
                }

            coll_info = await self.client.get_collection(coll_name)
            count = coll_info.points_count or 0
            return {
                "store_id": store_id,
                "product_count": count,
                "status": "active" if count > 0 else "empty"
            }
        except Exception as e:
            logger.error(f"Failed to fetch stats for store {store_id}: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to retrieve store statistics.")

    async def get_global_system_stats(self) -> Dict[str, Any]:
        """Aggregates operational metrics across all tenant store collections."""
        try:
            collections_resp = await self.client.get_collections()
            store_collections = [c for c in collections_resp.collections if c.name.startswith("store_")]

            total_points = 0
            total_indexed = 0
            total_segments = 0
            top_tenants = []

            for c in store_collections:
                try:
                    info = await self.client.get_collection(c.name)
                    points = info.points_count or 0
                    total_points += points
                    total_indexed += (info.indexed_vectors_count or 0)
                    total_segments += (info.segments_count or 0)
                    top_tenants.append({
                        "store_id": c.name.replace("store_", "", 1),
                        "count": points
                    })
                except Exception:
                    pass

            top_tenants = sorted(top_tenants, key=lambda x: x["count"], reverse=True)[:5]

            return {
                "system": {
                    "version": "2.1.0 (Isolated Multi-Tenant Core)",
                    "status": "green",
                    "uptime_status": "healthy"
                },
                "collection_metrics": {
                    "name": "isolated_tenant_pools",
                    "total_points": total_points,
                    "indexed_vectors": total_indexed,
                    "segments_count": total_segments,
                    "optimizer_status": "ok",
                    "vectors_config": {
                        "size": self.vector_size,
                        "distance": "Cosine"
                    }
                },
                "tenant_insight": {
                    "total_active_stores": len(store_collections),
                    "top_5_tenants": top_tenants
                }
            }
        except Exception as e:
            logger.error(f"Global stats aggregation failed: {str(e)}")
            raise HTTPException(status_code=500, detail="Failed to retrieve system statistics.")

    async def get_debug_points(self, store_id: str, product_ids: List[str]) -> List[Dict[str, Any]]:
        """Fetches raw points including vector previews for development debugging."""
        coll_name = get_tenant_collection_name(store_id)
        if not await self.store_exists(store_id):
            raise HTTPException(
                status_code=404,
                detail=f"Store '{store_id}' is not onboarded. Call POST /admin/{store_id}/onboard first."
            )

        try:
            internal_ids = [str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{store_id}_{pid}")) for pid in product_ids]
            points = await self.client.retrieve(
                collection_name=coll_name,
                ids=internal_ids,
                with_payload=True,
                with_vectors=True
            )
            
            results = []
            for point in points:
                results.append({
                    "product_id": point.payload.get("product_id") if point.payload else None,
                    "point_id": point.id,
                    "payload": point.payload,
                    "vector_preview": point.vector[:10] if point.vector else None,
                    "vector_length": len(point.vector) if point.vector else 0
                })
            return results
        except Exception as e:
            logger.error(f"Debug retrieval failed: {str(e)}")
            raise

    async def get_health_status(self) -> Dict[str, Any]:
        """Basic cluster connectivity check."""
        try:
            collections = await self.client.get_collections()
            return {
                "status": "healthy",
                "optimizer_status": "ok",
                "segments_count": len(collections.collections)
            }
        except Exception as e:
            logger.error(f"Health check failed: {str(e)}")
            return {"status": "unhealthy", "error": str(e)}

admin_service = AdminService()
