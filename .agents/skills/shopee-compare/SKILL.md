---
name: shopee-compare
description: Use when searching products, comparing prices, checking variant prices/stock, or finding deals on Shopee Taiwan (蝦皮購物) via the shopee-tw MCP server.
---

# Shopee Price Comparison Workflow

Use the `shopee-tw` MCP tools (`shopee_search` and `shopee_get_item`) to search and compare products on Shopee with minimal token usage.

## Mode Selection: Ask Before Searching (Mode A vs. Mode B)

Before running the first `shopee_search`, **proactively ask the user** which mode they want (unless they already explicitly stated a mode):
- **Mode A（精準釐清）**：先透過幾個簡短問題追根究柢確認需求，再精準搜尋比價。
- **Mode B（直接先查）**：不管了，先直接查第一頁商品，再慢慢挑。

### Mode A: Clarify First ("Grill-Me")
When the user asks to buy/compare something vague (e.g., "想買無線滑鼠", "推薦維他命", "找個行動電源"), **interview the user relentlessly but concisely** before running searches—similar to a `/grill-me` session:
- Ask **1–2 high-leverage questions per turn** (never dump a 10-question wall of text).
- Walk down the decision tree until the buying criteria are concrete:
  1. **Use case & must-have specs** (e.g., 辦公 vs 電競、重量、接口、容量/錠數、相容性).
  2. **Budget range** (min/max TWD).
  3. **Variant / quantity preference** (單入 vs 多入組、特定尺寸/口味).
  4. **Seller & shipping constraints** (只要商城/優選？需要同店湊免運？急用看台灣現貨？).
- Offer a recommended default with each question so the user can answer effortlessly.
- If the user says "先幫我查" / "不管了先看" / "你先搜我再慢慢挑" at any point, **immediately switch to Mode B**.

### Mode B: Quick Search ("不管了，你先查詢，我再慢慢抉擇")
Switch to this mode immediately when:
- The user explicitly asks to search first and decide later, OR
- The user already gave specific model/specs/budget.
In this mode, skip the interview, run a broad `shopee_search` right away, present a concise comparison of top options (grouped by price tier or key spec differences), and then ask which direction they want to drill into.

## Standard Search & Compare Workflow

1. **Broad Search (`shopee_search`)**:
   - Start with `shopee_search(query=..., sort_by="relevancy" | "sales" | "price_asc" | "price_desc" | "ctime")` — omit `limit` by default to retrieve **all items on the first page** (pass `limit` only if you specifically want fewer results).
   - Keep `include_images=False` (default) unless the user explicitly asks to inspect product photos.
   - Use `min_price` / `max_price`, `rating_filter`, `official_only`, `preferred_only`, or `free_shipping` to narrow down results.
   - Each result includes `shop_id` and `shop_name`; if the user wants to bundle items from the same seller for free shipping, pass `shop_id=...` to search within that seller's shop.

2. **Verify Real Variant Prices (`shopee_get_item`)**:
   - Shopee search results often display the cheapest bait variant (e.g., a cable or single accessory) instead of the main product price.
   - Before recommending top candidates (top 2–4 items), call `shopee_get_item(url=...)` to inspect actual `models` (variant/quantity name, price, original_price, stock) and `shipping`.
   - Keep `include_specs=False` and `include_description=False` by default; enable them only when the user needs product specifications or description details.
   - When `include_description=True`, the description is truncated to **100 characters by default** (`description_max_len=100`); only pass a larger `description_max_len` (e.g., `500`) if the user explicitly needs the full/longer description.

3. **Present Concise Comparison**:
   - Summarize results in a compact table: product name, actual variant price (TWD), stock status, sold count, rating, shipping, and clean product link.

## Runtime Mode & Error Handling

- **Headless by default**: The MCP server runs headless by default (`SHOPEE_HEADLESS=true`) so it does not pop up browser windows during normal searches. Only switch to headed mode (`SHOPEE_HEADLESS=false`) or run `uv run shopee-login` when signing in or resolving a CAPTCHA.
- If any tool returns `status: "login_required"`, stop immediately and ask the user to sign in (either run `uv run shopee-login`, or sign in within their browser if using `SHOPEE_CDP_URL`).
- If any tool returns `status: "captcha_required"`, stop immediately and ask the user to complete verification manually in a headed browser window (`SHOPEE_HEADLESS=false` or `uv run shopee-login`). Never retry in a loop or attempt to bypass verification.
