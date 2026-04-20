# Future Proposal: Score-Fused Personalized Search (Strategy B)

> **STATUS: DRAFT / PROPOSED**
> This architecture outlines the next evolution of search: moving from "Universal" results to "Individualized" results.

## 1. Executive Summary
Currently, our search engine is "User Blind"—it returns the same results for every person who types the same query. This proposal introduces a **Score-Fused Personalization Layer** that merges semantic search relevance with a user's unique interaction history (Views, Cart, Purchases) to create a truly personalized search experience.

---

## 2. The Problem: The "One-Size-Fits-All" Search
In e-commerce, two users searching for "running shoes" often have very different intents:
*   **User A (The Professional):** Has previously purchased high-end Nike and Adidas gear.
*   **User B (The Budget Shopper):** Primarily views and carts items under $40 from generic brands.

Currently, both users see the exact same list of products. This leads to missed conversion opportunities and a less intuitive shopping experience.

---

## 3. The Solution: Mathematical Score Fusion
We will implement a dual-scoring pipeline that calculates a final "Personalized Relevance Score" for every search result.

### Stage 1: Fast Retrieval (The Net)
*   **Action**: Perform a standard semantic search in Qdrant to retrieve the **Top 50** candidates based on the search query.
*   **Purpose**: Ensure all candidates are linguistically relevant to the user's search intent.

### Stage 2: The Fusion (The Nudge)
For each of the 50 candidates, we calculate two independent scores:
1.  **Text Relevance Score (Jina Reranker)**: How well the product matches the *text* of the query (0.0 to 1.0).
2.  **Behavioral Relevance Score (Vector Similarity)**: How similar the product is to the user's **Interest Vector** (calculated from their past interactions) (0.0 to 1.0).

### The Fusion Formula
We then combine these scores using a weighted average:
`Final Score = (Text_Score * W_text) + (Behavior_Score * W_behavior)`
*   *Recommended Weights: W_text = 0.7, W_behavior = 0.3*

---

## 4. Architectural Flow
The Personalization Layer sits within the existing `DiscoveryService` pipeline.

```text
[ User Query + User ID ] 
           |
           v
[ Qdrant Search ] ----> (Returns Top 50 candidates + their Vectors)
           |
           v
[ Parallel Scoring ]
  /                \
[ Jina Reranker ]    [ User Interest Similarity ]
(Text Relevance)     (Behavioral Relevance)
  \                /
           v
[ Score Fusion Engine ] -> (Calculates Weighted Final Score)
           |
           v
[ MMR Diversity ] --------> (Final top 10 results)
```

---

## 5. Expected Impact
*   **Conversion Rate (CVR)**: Expected increase of **10% to 15%** as users find products they are more likely to buy faster.
*   **Click-Through Rate (CTR)**: Higher engagement on the #1 and #2 spots.
*   **Customer Retention**: The search feels "smarter" and more aligned with the user's personal style and preferences over time.

---

## 6. Technical Implementation Details
*   **User Interest Vector**: Reuse the logic from `RecommenderService` to generate a weighted vector (Purchases: 5.0, Cart: 3.0, Views: 1.0).
*   **Efficiency**: Since we already have the product vectors for the Top 50 candidates (for MMR), calculating the cosine similarity against the User Interest Vector adds minimal latency (<5ms).
*   **Intent Safety**: By keeping the `W_text` weight high (0.7), we ensure that the search results never drift too far from what the user actually typed.

---

## 7. Configuration & Tuning
To make the system flexible, we should allow store owners to tune the "Personalization Strength":
*   **Subtle (W_behavior = 0.1)**: Search is mostly universal, only slight nudges.
*   **Balanced (W_behavior = 0.3)**: Ideal for most fashion/lifestyle stores.
*   **Aggressive (W_behavior = 0.5)**: High personalization, best for niche hobby stores.
