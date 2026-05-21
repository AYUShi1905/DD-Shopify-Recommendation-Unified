from typing import List, Dict, Any
from collections import Counter

def build_shopper_profile(
    purchased_hits: List[Dict[str, Any]], 
    cart_hits: List[Dict[str, Any]], 
    viewed_hits: List[Dict[str, Any]]
) -> str:
    """
    Transforms aggregated product data into a natural language profile string.
    Follows Meilisearch official documentation strategy.
    """
    parts = []

    # Aggregator for brands, categories and prices
    all_brands = []
    all_categories = []
    prices = []

    def process_hits(hits, weight):
        for h in hits:
            brand = h.get("brand")
            category = h.get("category")
            # Extract price from metadata or top-level (handle potential list from schemas.py)
            metadata = h.get("metadata", {})
            raw_price = metadata.get("price") if isinstance(metadata, dict) else h.get("price", 0)
            
            # If price is a list (as defined in ProductMetadata), take the first value
            if isinstance(raw_price, list):
                price = float(raw_price[0]) if raw_price else 0.0
            else:
                price = float(raw_price) if raw_price is not None else 0.0
            
            if brand: all_brands.extend([brand] * weight)
            if category: all_categories.extend([category] * weight)
            if price: prices.append(float(price))

    process_hits(purchased_hits, 3)
    process_hits(cart_hits, 2)
    process_hits(viewed_hits, 1)

    # 1. Top Categories
    if all_categories:
        top_cats = [item for item, count in Counter(all_categories).most_common(2)]
        parts.append(f"Frequently buys {' and '.join(top_cats)}.")

    # 2. Favorite Brands
    if all_brands:
        top_brands = [item for item, count in Counter(all_brands).most_common(3)]
        parts.append(f"Prefers {', '.join(top_brands)}.")

    # 3. Price Sensitivity
    if prices:
        avg_price = sum(prices) / len(prices)
        if avg_price < 50:
            parts.append("Budget-conscious shopper.")
        elif avg_price < 200:
            parts.append("Mid-range budget.")
        else:
            parts.append("Prefers premium products.")

    # 4. Recent Activity (Viewed items)
    if viewed_hits:
        recent_titles = [h.get("title") for h in viewed_hits[:3] if h.get("title")]
        if recent_titles:
            parts.append(f"Recently interested in {', '.join(recent_titles)}.")

    return " ".join(parts)

def get_shopper_boost_terms(
    purchased_hits: List[Dict[str, Any]], 
    cart_hits: List[Dict[str, Any]], 
    viewed_hits: List[Dict[str, Any]]
) -> List[str]:
    """
    Extracts the most frequent BRANDS to be used as search boosts.
    We avoid boosting categories in the query string to prevent keyword clashes 
    (e.g., boosting 'kids' when searching for 'girls').
    """
    all_brands = []
    
    for hits in [purchased_hits, cart_hits, viewed_hits]:
        for h in hits:
            brand = h.get("brand")
            if brand: all_brands.append(brand)
            
    if not all_brands:
        return []
        
    # Return top 3 most common brands
    return [item for item, count in Counter(all_brands).most_common(3)]
