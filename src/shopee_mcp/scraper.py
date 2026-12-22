"""Dual-layer Shopee Taiwan scraper: API JSON interception + BeautifulSoup fallback."""

from __future__ import annotations

import re
from typing import Any, Literal
from urllib.parse import urlencode

from bs4 import BeautifulSoup
from playwright.async_api import Page, Response

from shopee_mcp.browser import browser_manager, get_shopee_domain
from shopee_mcp.models import (
    _clean_product_url,
    _truncate,
    normalize_item_detail,
    normalize_search_item,
    should_include_images,
)

SortBy = Literal["relevancy", "sales", "price_asc", "price_desc", "ctime"]

SORT_QUERY_MAP: dict[str, dict[str, str]] = {
    "relevancy": {"sortBy": "relevancy"},
    "sales": {"sortBy": "sales"},
    "ctime": {"sortBy": "ctime"},
    "price_asc": {"sortBy": "price", "order": "asc"},
    "price_desc": {"sortBy": "price", "order": "desc"},
}

ITEM_URL_RE = re.compile(r"(?:-i\.|/product/)(\d+)[./](\d+)")


def _detect_block_status(url: str) -> dict[str, Any] | None:
    lower = url.lower()
    if "/buyer/login" in lower or "is_logged_in=false" in lower:
        return {
            "status": "login_required",
            "message": "Shopee login session expired or not logged in. Please sign in manually in the opened browser window, then retry.",
        }
    if "/verify/captcha" in lower or "/verify/traffic" in lower or "/verify/" in lower:
        return {
            "status": "captcha_required",
            "message": "Shopee triggered human/traffic verification. Please complete it manually in the opened browser window, then retry.",
        }
    return None


async def _handle_block(block: dict[str, Any], target_url: str) -> dict[str, Any]:
    """Auto-switch to a headed browser window so the user can manually complete login/CAPTCHA."""
    result = dict(block)
    try:
        opened = await browser_manager.open_headed_for_manual_action(target_url)
        result["headed_window_opened"] = opened
    except Exception:
        result["headed_window_opened"] = False
    return result


def _parse_search_dom_fallback(html: str, limit: int | None = None) -> list[dict[str, Any]]:
    """Fallback BeautifulSoup parser when API JSON interception misses."""
    soup = BeautifulSoup(html, "lxml")
    items: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    for a in soup.find_all("a", href=True):
        href = a.get("href")
        if not isinstance(href, str):
            continue
        m = ITEM_URL_RE.search(href)
        if not m:
            continue
        shop_id, item_id = m.group(1), m.group(2)
        key = (shop_id, item_id)
        if key in seen:
            continue
        seen.add(key)

        text = a.get_text(" ", strip=True)
        if not text:
            continue

        price_match = re.search(r"\$\s*([\d,]+)", text)
        price = int(price_match.group(1).replace(",", "")) if price_match else None

        entry: dict[str, Any] = {
            "name": _truncate(text),
            "url": _clean_product_url(shop_id, item_id),
        }
        if price is not None:
            entry["price"] = price
        items.append(entry)
        if limit is not None and len(items) >= limit:
            break

    return items


async def search_products(
    query: str,
    *,
    sort_by: SortBy = "relevancy",
    min_price: int | None = None,
    max_price: int | None = None,
    rating_filter: int | None = None,
    official_only: bool = False,
    preferred_only: bool = False,
    free_shipping: bool = False,
    shop_id: int | None = None,
    page_num: int = 0,
    limit: int | None = None,
    include_images: bool | None = None,
) -> dict[str, Any]:
    """Search Shopee products and return a token-efficient list."""
    effective_limit = max(1, min(int(limit), 100)) if limit is not None else None
    page_num = max(0, int(page_num))
    use_images = should_include_images(include_images)

    params: dict[str, Any] = {"keyword": query}
    params.update(SORT_QUERY_MAP.get(sort_by, SORT_QUERY_MAP["relevancy"]))
    if min_price is not None:
        params["minPrice"] = int(min_price)
    if max_price is not None:
        params["maxPrice"] = int(max_price)
    if rating_filter is not None:
        rf = max(1, min(int(rating_filter), 5))
        params["ratingFilter"] = rf
    if official_only:
        params["mall"] = "true"
    if preferred_only:
        params["shopee_verified"] = "true"
    if free_shipping:
        params["freeShipping"] = "true"
    if shop_id is not None:
        params["shop"] = int(shop_id)
    if page_num > 0:
        params["page"] = page_num

    search_url = f"https://{get_shopee_domain()}/search?{urlencode(params)}"
    captured_payload: dict[str, Any] | None = None

    page: Page = await browser_manager.new_page()
    try:
        async def on_response(resp: Response) -> None:
            nonlocal captured_payload
            if captured_payload is not None:
                return
            if "/api/v4/search/search_items" in resp.url and resp.status == 200:
                try:
                    data = await resp.json()
                    if isinstance(data, dict) and data.get("items"):
                        captured_payload = data
                except Exception:
                    pass

        page.on("response", on_response)
        await page.goto(search_url, wait_until="domcontentloaded", timeout=30_000)

        # Wait briefly for search_items API or network idle
        for _ in range(20):
            if captured_payload is not None:
                break
            block = _detect_block_status(page.url)
            if block is not None:
                await page.close()
                return await _handle_block(block, search_url)
            await page.wait_for_timeout(500)

        block = _detect_block_status(page.url)
        if block is not None:
            await page.close()
            return await _handle_block(block, search_url)

        items: list[dict[str, Any]] = []
        source = "api"

        if captured_payload is not None and isinstance(captured_payload.get("items"), list):
            for raw in captured_payload["items"]:
                if not isinstance(raw, dict):
                    continue
                norm = normalize_search_item(raw, include_images=use_images)
                if norm is None:
                    continue
                items.append(norm)
                if effective_limit is not None and len(items) >= effective_limit:
                    break
        else:
            source = "dom_fallback"
            html = await page.content()
            items = _parse_search_dom_fallback(html, limit=effective_limit)

        return {
            "status": "ok",
            "query": query,
            "count": len(items),
            "source": source,
            "items": items,
        }
    finally:
        if not page.is_closed():
            await page.close()


def _normalize_input_item_url(url: str) -> str:
    m = ITEM_URL_RE.search(url)
    if m:
        return _clean_product_url(m.group(1), m.group(2))
    return url.split("?")[0]


async def get_item(
    url: str,
    *,
    include_images: bool | None = None,
    include_specs: bool = False,
    include_description: bool = False,
    description_max_len: int = 100,
) -> dict[str, Any]:
    """Fetch a single Shopee product's variants, prices, stock, and shipping summary."""
    clean_url = _normalize_input_item_url(url)
    use_images = should_include_images(include_images)
    captured_pdp: dict[str, Any] | None = None

    page: Page = await browser_manager.new_page()
    try:
        async def on_response(resp: Response) -> None:
            nonlocal captured_pdp
            if captured_pdp is not None:
                return
            if "/api/v4/pdp/get_pc" in resp.url and resp.status == 200:
                try:
                    data = await resp.json()
                    if isinstance(data, dict) and isinstance(data.get("data"), dict):
                        captured_pdp = data
                except Exception:
                    pass

        page.on("response", on_response)
        await page.goto(clean_url, wait_until="domcontentloaded", timeout=30_000)

        for _ in range(20):
            if captured_pdp is not None:
                break
            block = _detect_block_status(page.url)
            if block is not None:
                await page.close()
                return await _handle_block(block, clean_url)
            await page.wait_for_timeout(500)

        block = _detect_block_status(page.url)
        if block is not None:
            await page.close()
            return await _handle_block(block, clean_url)

        if captured_pdp is not None:
            res = normalize_item_detail(
                captured_pdp,
                fallback_url=clean_url,
                include_images=use_images,
                include_specs=include_specs,
                include_description=include_description,
                description_max_len=description_max_len,
            )
            res["source"] = "api"
            return res

        # BeautifulSoup fallback
        html = await page.content()
        soup = BeautifulSoup(html, "lxml")
        title_str = (
            soup.title.string
            if soup.title is not None and soup.title.string is not None
            else ""
        )
        title = _truncate(title_str, 100)
        text = soup.get_text(" ", strip=True)
        price_match = re.search(r"\$\s*([\d,]+)", text)
        res = {
            "status": "ok",
            "source": "dom_fallback",
            "name": title,
            "url": clean_url,
        }
        if price_match:
            res["price"] = int(price_match.group(1).replace(",", ""))
        return res
    finally:
        if not page.is_closed():
            await page.close()
