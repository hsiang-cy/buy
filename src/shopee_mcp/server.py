"""FastMCP server exposing token-efficient Shopee Taiwan search and item tools."""

from __future__ import annotations

import asyncio
import atexit
import contextlib
import json

from mcp.server.mcpserver import MCPServer

from shopee_mcp.browser import browser_manager
from shopee_mcp.scraper import SortBy, get_item, search_products

mcp = MCPServer("shopee")


@mcp.tool()
async def shopee_search(
    query: str,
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
    include_images: bool = False,
) -> str:
    """Search Shopee products and return a concise JSON list for price comparison.

    Args:
        query: Search keyword (e.g. "無線滑鼠").
        sort_by: Sort order: "relevancy", "sales", "price_asc", "price_desc", or "ctime".
        min_price: Optional minimum price in TWD.
        max_price: Optional maximum price in TWD.
        rating_filter: Optional minimum star rating (1-5).
        official_only: Only show Shopee Mall (商城) items.
        preferred_only: Only show Shopee Preferred (優選賣家) items.
        free_shipping: Filter for free-shipping eligible items.
        shop_id: Optional seller shop_id to search within a specific shop (useful for bundling free shipping).
        page_num: 0-indexed result page number (default 0).
        limit: Optional max number of results (default None = all items on the first page).
        include_images: Include product thumbnail URLs (default False to save tokens).
    """
    result = await search_products(
        query,
        sort_by=sort_by,
        min_price=min_price,
        max_price=max_price,
        rating_filter=rating_filter,
        official_only=official_only,
        preferred_only=preferred_only,
        free_shipping=free_shipping,
        shop_id=shop_id,
        page_num=page_num,
        limit=limit,
        include_images=include_images,
    )
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))


@mcp.tool()
async def shopee_get_item(
    url: str,
    include_images: bool = False,
    include_specs: bool = False,
    include_description: bool = False,
    description_max_len: int = 100,
) -> str:
    """Get a single Shopee product's variant prices, stock, and shipping summary.

    Args:
        url: Shopee product URL (e.g. "https://shopee.tw/product/8908342/1208304671").
        include_images: Include up to 5 product image URLs (default False to save tokens).
        include_specs: Include product specification attributes table (default False to save tokens).
        include_description: Include truncated product description (default False to save tokens).
        description_max_len: Max characters for product description when include_description=True (default 100).
    """
    result = await get_item(
        url,
        include_images=include_images,
        include_specs=include_specs,
        include_description=include_description,
        description_max_len=description_max_len,
    )
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))


def _cleanup() -> None:
    with contextlib.suppress(Exception):
        asyncio.run(browser_manager.close())


atexit.register(_cleanup)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
