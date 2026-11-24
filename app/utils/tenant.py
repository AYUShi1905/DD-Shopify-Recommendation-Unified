import re

def get_tenant_collection_name(store_id: str) -> str:
    """
    Sanitizes store_id into a standardized Qdrant collection and Meilisearch index name.
    Example: 'urban-threads.myshopify.com' -> 'store_urban_threads_myshopify_com'
    """
    if not store_id or not store_id.strip():
        raise ValueError("store_id cannot be empty")
    clean_id = re.sub(r'[^a-zA-Z0-9_]', '_', store_id.strip().lower())
    clean_id = re.sub(r'_+', '_', clean_id).strip('_')
    return f"store_{clean_id}"

def validate_attribute_name(attribute_name: str) -> str:
    """
    Validates that a dynamic attribute name contains only alphanumeric and underscore characters.
    """
    if not attribute_name or not attribute_name.strip():
        raise ValueError("attribute_name cannot be empty")
    clean_name = attribute_name.strip().lower()
    if not re.match(r'^[a-zA-Z0-9_]{1,64}$', clean_name):
        raise ValueError(
            f"Invalid attribute name '{attribute_name}'. Must be 1-64 alphanumeric or underscore characters."
        )
    return clean_name
