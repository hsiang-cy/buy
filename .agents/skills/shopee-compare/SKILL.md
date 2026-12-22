---
name: shopee-compare
description: Use when searching products, comparing prices, checking variant prices/stock, or finding deals on Shopee Taiwan (蝦皮購物) via the shopee-tw MCP server.
---

# Shopee Taiwan Price Comparison Workflow

Use the `shopee-tw` MCP tools (`shopee_search` and `shopee_get_item`) to search and compare products on Shopee Taiwan with minimal token usage.

## Standard Workflow

1. **Broad Search (`shopee_search`)**:
   - Start with `shopee_search(query=..., sort_by="relevancy" | "sales" | "price_asc" | "price_desc" | "ctime", limit=10)`.
   - Keep `include_images=False` (default) unless the user explicitly asks to inspect product photos.
   - Use `min_price` / `max_price`, `rating_filter`, `official_only`, `preferred_only`, or `free_shipping` to narrow down results.
   - Each result includes `shop_id` and `shop_name`; if the user wants to bundle items from the same seller for free shipping, pass `shop_id=...` to search within that seller's shop.

2. **Verify Real Variant Prices (`shopee_get_item`)**:
   - Shopee search results often display the cheapest bait variant (e.g., a cable or single accessory) instead of the main product price.
   - Before recommending top candidates (top 2–4 items), call `shopee_get_item(url=...)` to inspect actual `models` (variant name, price, stock) and `shipping`.

3. **Present Concise Comparison**:
   - Summarize results in a compact table: product name, actual variant price (TWD), stock status, sold count, rating, shipping, and clean product link.

## Error & Safety Handling

- If any tool returns `status: "login_required"`, stop immediately and ask the user to sign in (either run `uv run shopee-login`, or sign in within their browser if using `SHOPEE_CDP_URL`).
- If any tool returns `status: "captcha_required"`, stop immediately and ask the user to complete verification manually in the headed browser window. Never retry in a loop or attempt to bypass verification.
