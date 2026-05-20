from qdrant_client.http import models as q_models
from typing import Dict, Any, List, Optional
import logging

logger = logging.getLogger(__name__)

# List of fields that live at the root level of the payload
ROOT_FIELDS = ["store_id", "product_id", "title", "description", "brand", "category", "tags"]
# List of metadata fields that were lowercased during ingestion
LC_METADATA_FIELDS = ["color", "size", "material", "gender", "age_group", "season", "collection"]

def translate_filters(store_id: str, input_filters: Optional[Dict[str, Any]] = None) -> q_models.Filter:
    """
    Translates standardized merchant filters into a Qdrant Filter object.
    Automatically prepends 'metadata.' to fields not in ROOT_FIELDS.
    """
    must_conditions = []

    # 1. Enforce Tenant Isolation (Root Level)
    must_conditions.append(
        q_models.FieldCondition(
            key="store_id",
            match=q_models.MatchValue(value=store_id)
        )
    )

    if not input_filters:
        return q_models.Filter(must=must_conditions)

    for key, value in input_filters.items():
        # Determine if this is a field that needs lowercasing
        should_lowercase = key in LC_METADATA_FIELDS

        # Determine the correct indexed key (Root vs Metadata)
        indexed_key = key if key in ROOT_FIELDS else f"metadata.{key}"

        # Handle Boolean match
        if isinstance(value, bool):
            must_conditions.append(
                q_models.FieldCondition(
                    key=indexed_key,
                    match=q_models.MatchValue(value=value)
                )
            )

        # Handle Array (Match any of the values)
        elif isinstance(value, list):
            processed_values = [v.strip().lower() if isinstance(v, str) and should_lowercase else v for v in value]
            must_conditions.append(
                q_models.FieldCondition(
                    key=indexed_key,
                    match=q_models.MatchAny(any=processed_values)
                )
            )

        # Handle Range (Min/Max object)
        elif isinstance(value, dict):
            range_params = {}
            if "min" in value:
                range_params["gte"] = value["min"]
            if "max" in value:
                range_params["lte"] = value["max"]
            
            if range_params:
                must_conditions.append(
                    q_models.FieldCondition(
                        key=indexed_key,
                        range=q_models.Range(**range_params)
                    )
                )

        # Handle Singular value (Exact Match for strings)
        else:
            processed_value = value.strip().lower() if isinstance(value, str) and should_lowercase else value
            must_conditions.append(
                q_models.FieldCondition(
                    key=indexed_key,
                    match=q_models.MatchValue(value=processed_value)
                )
            )

    return q_models.Filter(must=must_conditions)

def translate_filters_meili(store_id: str, input_filters: Optional[Dict[str, Any]] = None) -> str:
    """
    Translates standardized merchant filters into a Meilisearch filter string.
    Parity with Qdrant's translate_filters.
    """
    meili_filters = [f"store_id = '{store_id}'"]

    if not input_filters:
        return meili_filters[0]

    for key, value in input_filters.items():
        should_lowercase = key in LC_METADATA_FIELDS
        indexed_key = key if key in ROOT_FIELDS else f"metadata.{key}"

        if isinstance(value, bool):
            meili_filters.append(f"{indexed_key} = {str(value).lower()}")

        elif isinstance(value, list):
            processed_values = []
            for v in value:
                if isinstance(v, str):
                    v_clean = v.strip().lower() if should_lowercase else v
                    processed_values.append(f"'{v_clean}'")
                else:
                    processed_values.append(str(v))
            
            vals_str = ", ".join(processed_values)
            meili_filters.append(f"{indexed_key} IN [{vals_str}]")

        elif isinstance(value, dict):
            # Numeric ranges: { "min": 10, "max": 100 }
            if "min" in value:
                meili_filters.append(f"{indexed_key} >= {value['min']}")
            if "max" in value:
                meili_filters.append(f"{indexed_key} <= {value['max']}")

        else:
            if isinstance(value, str):
                processed_value = value.strip().lower() if should_lowercase else value
                meili_filters.append(f"{indexed_key} = '{processed_value}'")
            else:
                meili_filters.append(f"{indexed_key} = {value}")

    return " AND ".join(meili_filters)
