#!/usr/bin/env python3
"""
Ping Qdrant & Query Similar Products Utility

This script connects to Qdrant, pings it to ensure it is awake (waking it up if it is inactive/sleeping),
and executes a similarity query for a sample product (or a specified product ID).
It can be run manually whenever Qdrant goes down due to inactivity.

Usage:
    python ping_qdrant.py [--store-id STORE_ID] [--product-id PRODUCT_ID] [--limit LIMIT]
"""

import os
import sys
import uuid
import argparse
from pathlib import Path
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.http import models as q_models

def load_environment():
    """Locates and loads the .env file from the root or the app/ directory."""
    root_dir = Path(__file__).parent.resolve()
    env_paths = [root_dir / ".env", root_dir / "app" / ".env"]
    
    env_loaded = False
    for path in env_paths:
        if path.exists():
            load_dotenv(dotenv_path=path)
            print(f"Loaded configuration from: {path}")
            env_loaded = True
            break
            
    if not env_loaded:
        print("Note: No .env file found at root or app/ directories. Using system environment variables.")

def main():
    # Load environment variables
    load_environment()

    # Retrieve values from env or defaults
    default_url = os.getenv("QDRANT_URL", "http://localhost:6333")
    default_api_key = os.getenv("QDRANT_API_KEY")
    default_collection = os.getenv("COLLECTION_NAME", "Shopify-recommendation-unified")

    # Command line arguments
    parser = argparse.ArgumentParser(description="Ping Qdrant and perform a similarity search to keep it active.")
    parser.add_argument("--url", "-u", default=default_url, help=f"Qdrant URL (default: {default_url})")
    parser.add_argument("--api-key", "-k", default=default_api_key, help="Qdrant API Key (default: loaded from env)")
    parser.add_argument("--collection", "-c", default=default_collection, help=f"Collection name (default: {default_collection})")
    parser.add_argument("--store-id", "-s", help="Optional Shopify Store ID to restrict search or sample collection")
    parser.add_argument("--product-id", "-p", help="Optional Product ID to search similarity for (needs store-id as well)")
    parser.add_argument("--limit", "-l", type=int, default=5, help="Number of similar products to return (default: 5)")
    
    args = parser.parse_args()

    print("=" * 60)
    print("QDRANT ACTIVE KEEP-ALIVE & TESTING SCRIPT")
    print("=" * 60)
    print(f"Qdrant URL:      {args.url}")
    print(f"Collection:      {args.collection}")
    print(f"Auth Key:        {'Present' if args.api_key else 'None'}")
    print("-" * 60)

    # Initialize client
    try:
        client = QdrantClient(url=args.url, api_key=args.api_key)
    except Exception as e:
        print(f"[-] CRITICAL: Failed to initialize Qdrant Client object: {e}")
        sys.exit(1)

    # 1. Ping collection
    print("[*] Contacting Qdrant and retrieving collection info...")
    try:
        collection_info = client.get_collection(args.collection)
        print(f"[+] Connection SUCCESSFUL!")
        print(f"[+] Collection status: {collection_info.status}")
        print(f"[+] Total points:      {collection_info.points_count}")
        print(f"[+] Optimizer status:  {collection_info.optimizer_status}")
    except Exception as e:
        print(f"[-] ERROR: Failed to retrieve collection info from Qdrant: {e}")
        print("\nPossible solutions:")
        print("  1. Verify Qdrant server is running/accessible.")
        print("  2. Verify your QDRANT_URL and QDRANT_API_KEY environment variables in .env.")
        print("  3. Verify the COLLECTION_NAME exists (run 'python app/migrate_indexes.py' to initialize).")
        sys.exit(1)

    # 2. Retrieve sample product or target product
    store_id = args.store_id
    product_id = args.product_id
    target_vector = None
    target_title = None

    if store_id and product_id:
        print(f"[*] Fetching user-specified product '{product_id}' for store '{store_id}'...")
        # Calculate UUID5 internal ID
        internal_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{store_id}_{product_id}"))
        
        try:
            points = client.retrieve(
                collection_name=args.collection,
                ids=[internal_id],
                with_payload=True,
                with_vectors=True
            )
            if points:
                target_point = points[0]
                target_vector = target_point.vector
                target_title = (target_point.payload or {}).get("title", "Unknown Title")
                print(f"[+] Found user-specified product: '{target_title}'")
            else:
                print(f"[-] Product ID '{product_id}' for Store ID '{store_id}' was not found in database.")
                print("[*] Falling back to sampling a product from database...")
        except Exception as e:
            print(f"[-] Error retrieving specified product: {e}")
            print("[*] Falling back to sampling a product from database...")

    if not target_vector:
        print("[*] Retrieving a sample product from collection...")
        scroll_filter = None
        if store_id:
            scroll_filter = q_models.Filter(
                must=[
                    q_models.FieldCondition(
                        key="store_id",
                        match=q_models.MatchValue(value=store_id)
                    )
                ]
            )
        
        try:
            scroll_result = client.scroll(
                collection_name=args.collection,
                scroll_filter=scroll_filter,
                limit=1,
                with_payload=True,
                with_vectors=True
            )
            points = scroll_result[0]
            if points:
                target_point = points[0]
                payload = target_point.payload or {}
                store_id = payload.get("store_id")
                product_id = payload.get("product_id")
                target_title = payload.get("title", "Unknown Title")
                target_vector = target_point.vector
                print(f"[+] Sample product found:")
                print(f"    - Store ID:   {store_id}")
                print(f"    - Product ID: {product_id}")
                print(f"    - Title:      {target_title}")
            else:
                print(f"[-] No points found matching criteria in collection '{args.collection}'.")
                print("[+] Qdrant database is awake and connected, but holds no queryable records.")
                sys.exit(0)
        except Exception as e:
            print(f"[-] Error scrolling collection: {e}")
            print("[-] Unable to retrieve sample product for similarity query.")
            sys.exit(1)

    # 3. Query Similar Products
    print(f"[*] Executing similarity search query (Nearest Neighbor) in vector space...")
    try:
        # Exclude target product itself, and restrict to the same store
        exclude_filter = q_models.Filter(
            must_not=[
                q_models.FieldCondition(
                    key="product_id",
                    match=q_models.MatchValue(value=product_id)
                )
            ],
            must=[
                q_models.FieldCondition(
                    key="store_id",
                    match=q_models.MatchValue(value=store_id)
                )
            ]
        )

        results = client.query_points(
            collection_name=args.collection,
            query=q_models.NearestQuery(nearest=target_vector),
            query_filter=exclude_filter,
            limit=args.limit,
            with_payload=True
        )

        print(f"[+] Similarity search returned {len(results.points)} results:")
        print("-" * 60)
        for i, hit in enumerate(results.points):
            hit_payload = hit.payload or {}
            title = hit_payload.get("title", "No Title")
            brand = hit_payload.get("brand", "No Brand")
            category = hit_payload.get("category", "No Category")
            p_id = hit_payload.get("product_id")
            score = hit.score
            print(f"{i+1:2d}. [Score: {score:.4f}] Product: {title} ({brand} - {category}) | ID: {p_id}")
        print("-" * 60)
        print("[+] Request completed successfully! Qdrant is fully active and responsive.")
    except Exception as e:
        print(f"[-] Error running similarity search: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
