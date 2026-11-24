# SHAPIFY AI: Merchant Best Practices & Data Quality Guide

This guide outlines how to ensure your store delivers the best possible AI-driven recommendations and search results for your customers.

---

## 1. The “Digital Fingerprint”: What the AI Needs to See

Unlike traditional keyword-only search, our engine creates a high-dimensional **Digital Fingerprint** using Google Generative AI embeddings (`gemini-embedding-001`) based on your core product data:

### Advisable (The “Gold Standard”)

* **Title:** Use clear, descriptive names.  
  *Example:* “Men’s Lightweight Waterproof Trail Runner” is far better than “Trail Shoe v2.”

* **Description:** Provide at least 2–3 sentences.  
  Include materials, use cases, cut/fit, and unique selling points. The AI uses this text to identify conceptual and aesthetic matches.

* **Category & Brand:** Ensure accuracy.  
  These help the AI understand context (e.g., distinguishing “Apple” the fruit from “Apple” the tech brand).

* **Tags:** Add stylistic or functional attributes not covered in the title.  
  *Examples:* “minimalist,” “vintage,” “eco-friendly,” “water-resistant.”

### Required (Minimum Criteria)

* Every product must include:
  * A **Title**
  * A **unique Product ID**  
    Without these, the product cannot be indexed into search or vector databases.

---

## 2. Commerce Metadata: Powering Smart Filters

Metadata doesn’t define *what* a product is—it controls *when* and *how* it appears in search and recommendation carousels:

* **Price & Availability:** Essential for a good customer experience. Avoid recommending out-of-stock items or items far outside the customer's budget.
* **Attributes (Color, Size, Material, Gender):** These enable precise storefront filtering (e.g., “Show similar shoes, but only in Size 10 and Navy”).
* **Standardized Units:** Ensure weights and sizes follow consistent units (e.g., all sizes in US/EU standard notation).

---

## 3. Storefront Search: Instant & Typo-Tolerant (Meilisearch)

The search bar is powered directly by **Meilisearch**, delivering instant (<10ms) responses:

* **Typo Tolerance:** Customers can misspell words (e.g., "dnm jaket" or "nikke sneakers"), and the search engine will still return the intended products.
* **Search-as-you-Type:** Results update dynamically with each keystroke as prefix matching kicks in.
* **Faceted Filtering:** Combine free-text queries with attribute filters (e.g., `query="running shoes"` + `price: {max: 100}` + `is_available: true`).

---

## 4. User Interactions: The Engine of Personalization (Qdrant)

The system learns individual customer preferences in real time by analyzing behavior using a weighted intent model:

* **Purchase (Weight: 5.0x):** Strongest signal of intent and customer taste.
* **Add to Cart (Weight: 3.0x):** High interest and strong consideration.
* **View (Weight: 1.0x):** General interest or browsing behavior.

As more interactions are recorded, the **User Interest Vector** in Qdrant evolves to reflect the customer's individual aesthetic and functional preferences.

---

## 5. Why You Might Get “Bad” Recommendations (Troubleshooting)

If recommendations appear irrelevant or repetitive, it is usually due to one of these common catalog issues:

### A. The “Thin Content” Trap
* **Cause:** Titles are vague (e.g., “SKU-9921”) and descriptions are empty or missing.
* **Effect:** The AI lacks meaningful context and returns broad or seemingly random matches.

### B. The “Cold Start” Problem
* **Cause:** New store or newly launched product with zero shopper interaction history.
* **Effect:** Recommendations remain broad until views and cart events are tracked.

### C. The “Narrow Catalog” Cluster
* **Cause:** Very limited or highly repetitive product range (e.g., only selling black socks).
* **Effect:** Difficulty generating diverse recommendations.  
  *(Tip: MMR diversity penalty helps, but requires catalog variety to be effective.)*

### D. Stale Stock / Price Data
* **Cause:** Inactive sync jobs leaving out-of-stock items marked as available.
* **Effect:** Inaccurate recommendations (e.g., recommending unavailable sizes or outdated prices).

---

## 6. Summary Checklist for Merchants

* [ ] Are product titles clear, specific, and descriptive?
* [ ] Do products have rich descriptions detailing materials and use cases?
* [ ] Is stock availability (`is_available`) synced in real time?
* [ ] Are shopper views, cart additions, and purchases being reported to `/recommend`?
