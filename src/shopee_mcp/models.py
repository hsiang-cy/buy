"""Concise data models and normalization helpers for Shopee Taiwan MCP."""

from __future__ import annotations

import os
import re
from typing import Any

SHOPEE_IMAGE_CDN = "https://down-tw.img.susercontent.com/file/"
PRICE_SCALE = 100_000
MAX_NAME_LEN = 80
MAX_ITEM_IMAGES = 5


def should_include_images(include_images: bool | None = None) -> bool:
    if include_images is not None:
        return bool(include_images)
    return os.environ.get("SHOPEE_INCLUDE_IMAGES", "false").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def _to_twd(raw_price: object) -> int | None:
    if raw_price is None:
        return None
    if not isinstance(raw_price, int | float | str):
        return None
    try:
        val = int(raw_price)
    except (TypeError, ValueError):
        return None
    if val <= 0:
        return None
    # Shopee API stores TWD * 100000
    return val // PRICE_SCALE if val >= PRICE_SCALE else val


def _truncate(text: str | None, max_len: int = MAX_NAME_LEN) -> str:
    if text is None or not text:
        return ""
    cleaned = re.sub(r"\s+", " ", str(text)).strip()
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1] + "…"


def _format_image_url(image_hash: str | None) -> str | None:
    if image_hash is None or not image_hash:
        return None
    s = str(image_hash).strip()
    if not s:
        return None
    if s.startswith("http://") or s.startswith("https://"):
        return s
    return f"{SHOPEE_IMAGE_CDN}{s}"


def _clean_product_url(shop_id: int | str, item_id: int | str) -> str:
    domain = os.environ.get("SHOPEE_DOMAIN", "shopee.tw").strip().strip("/") or "shopee.tw"
    return f"https://{domain}/product/{shop_id}/{item_id}"


def normalize_search_item(raw: dict[str, Any], *, include_images: bool = False) -> dict[str, Any] | None:
    """Normalize a single item from /api/v4/search/search_items into a token-efficient dict."""
    asset = raw.get("item_card_displayed_asset") or {}
    data = raw.get("item_data") or {}
    basic = raw.get("item_basic") or {}

    item_id = data.get("itemid") or raw.get("itemid") or basic.get("itemid")
    shop_id = data.get("shopid") or raw.get("shopid") or basic.get("shopid")
    if not item_id or not shop_id:
        return None

    name = _truncate(asset.get("name") or basic.get("name"))
    if not name:
        return None

    # Price
    price_info = data.get("item_card_display_price") or asset.get("display_price") or {}
    price = _to_twd(price_info.get("price") or basic.get("price"))
    price_min = _to_twd(basic.get("price_min"))
    price_max = _to_twd(basic.get("price_max"))

    # Sold count
    sold_info = data.get("item_card_display_sold_count") or {}
    sold: Any = sold_info.get("historical_sold_count")
    if sold is None:
        sold = basic.get("historical_sold") or basic.get("sold")
    if sold is None:
        sold_text = (asset.get("sold_count") or {}).get("text")
        if sold_text:
            sold = sold_text

    # Rating
    rating_val = (data.get("item_rating") or basic.get("item_rating") or {}).get("rating_star")
    rating: float | None = None
    if rating_val is not None:
        try:
            r = round(float(rating_val), 1)
            if r > 0:
                rating = r
        except (TypeError, ValueError):
            pass

    # Location & Shop
    location = asset.get("shop_location") or basic.get("shop_location") or ""
    shop_name = _truncate(
        (data.get("shop_data") or {}).get("shop_name") or basic.get("shop_name"),
        40,
    )

    # Official / Preferred flag
    seller_flag = (asset.get("seller_flag") or {}).get("name") or ""
    is_official = bool(
        data.get("shopee_verified")
        or basic.get("is_official_shop")
        or basic.get("shopee_verified")
        or seller_flag in {"OFFICIAL_SHOP", "PREFERRED", "PREFERRED_PLUS"}
    )

    result: dict[str, Any] = {
        "name": name,
        "url": _clean_product_url(shop_id, item_id),
        "shop_id": int(shop_id),
    }
    if shop_name:
        result["shop_name"] = shop_name
    if price is not None:
        result["price"] = price
    if price_min is not None and price_min != price:
        result["price_min"] = price_min
    if price_max is not None and price_max != price:
        result["price_max"] = price_max
    if sold is not None:
        result["sold"] = sold
    if rating is not None:
        result["rating"] = rating
    if location:
        result["location"] = location
    if is_official:
        result["is_official"] = True

    if include_images:
        img_url = _format_image_url(asset.get("image") or basic.get("image"))
        if img_url is not None:
            result["image"] = img_url

    return result


def _summarize_shipping(shipping_raw: dict[str, Any]) -> str:
    if not shipping_raw:
        return ""
    parts: list[str] = []
    if shipping_raw.get("free_shipping"):
        parts.append("free_shipping")
    fee_info = shipping_raw.get("shipping_fee_info")
    if isinstance(fee_info, dict):
        fee_text = fee_info.get("text") or fee_info.get("price_text")
        if isinstance(fee_text, str) and fee_text.strip():
            parts.append(fee_text.strip())
    info_text = shipping_raw.get("shipping_info_text")
    if isinstance(info_text, str) and info_text.strip():
        parts.append(info_text.strip())
    elif isinstance(info_text, dict):
        tmpl = info_text.get("text_template")
        if isinstance(tmpl, str) and tmpl.strip():
            parts.append(tmpl.strip())
    if not parts:
        pre = shipping_raw.get("pre_selected_shipping_channel")
        if isinstance(pre, dict) and isinstance(pre.get("channel_name"), str):
            parts.append(pre["channel_name"])
    return _truncate(" / ".join(dict.fromkeys(p for p in parts if p)), 120)


def normalize_item_detail(
    payload: dict[str, Any],
    *,
    fallback_url: str,
    include_images: bool = False,
    include_specs: bool = False,
    include_description: bool = False,
    description_max_len: int = 100,
) -> dict[str, Any]:
    """Normalize /api/v4/pdp/get_pc payload into a token-efficient item dict."""
    raw_data = payload.get("data")
    data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else payload
    item = data.get("item") or {}
    shop = data.get("shop_detailed") or {}
    review = data.get("product_review") or {}
    shipping_raw = data.get("product_shipping") or {}
    images_raw = data.get("product_images") or {}

    shop_id = item.get("shop_id") or shop.get("shopid")
    item_id = item.get("item_id")
    url = _clean_product_url(shop_id, item_id) if (shop_id and item_id) else fallback_url

    rating_val = (item.get("item_rating") or {}).get("rating_star") or review.get("rating_star")
    rating: float | None = None
    if rating_val is not None:
        try:
            r = round(float(rating_val), 1)
            if r > 0:
                rating = r
        except (TypeError, ValueError):
            pass

    sold = review.get("historical_sold") or review.get("global_sold_count") or review.get("sold")

    models: list[dict[str, Any]] = []
    for m in item.get("models") or []:
        if not isinstance(m, dict):
            continue
        m_price = _to_twd(m.get("price"))
        m_orig = _to_twd(m.get("price_before_discount"))
        stock = m.get("normal_stock")
        if stock is None:
            stock = m.get("stock")
        entry: dict[str, Any] = {
            "name": _truncate(m.get("name") or "預設規格", 60),
        }
        if m_price is not None:
            entry["price"] = m_price
        if m_orig is not None and m_orig != m_price:
            entry["original_price"] = m_orig
        if stock is not None:
            entry["stock"] = int(stock)
        elif "has_stock" in m:
            entry["in_stock"] = bool(m["has_stock"])
        models.append(entry)

    result: dict[str, Any] = {
        "status": "ok",
        "name": _truncate(item.get("title") or item.get("name"), 100),
        "url": url,
    }
    if shop.get("name"):
        result["shop_name"] = _truncate(shop["name"], 60)
    if rating is not None:
        result["rating"] = rating
    if sold is not None:
        result["sold"] = sold
    if models:
        result["models"] = models
    shipping = _summarize_shipping(shipping_raw)
    if shipping:
        result["shipping"] = shipping

    if include_specs:
        raw_attrs = item.get("attributes") or (data.get("product_attributes") or {}).get("attrs") or []
        specs: dict[str, str] = {}
        for attr in raw_attrs:
            if not isinstance(attr, dict):
                continue
            k = _truncate(attr.get("name"), 40)
            v = _truncate(attr.get("value"), 80)
            if k and v:
                specs[k] = v
        if specs:
            result["specs"] = specs

    if include_description:
        max_len = max(20, int(description_max_len))
        desc = _truncate(item.get("description"), max_len)
        if desc:
            result["description"] = desc

    if include_images:
        raw_imgs = images_raw.get("images") or []
        img_urls = [
            u for h in raw_imgs[:MAX_ITEM_IMAGES] if (u := _format_image_url(h)) is not None
        ]
        if img_urls:
            result["images"] = img_urls

    return result
