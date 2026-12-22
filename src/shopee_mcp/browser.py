"""Singleton Playwright persistent browser manager for Shopee Taiwan."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Optional

from playwright.async_api import BrowserContext, Page, Playwright, Route, async_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BROWSERS_DIR = PROJECT_ROOT / ".browsers" / "playwright"
DEFAULT_PROFILE_DIR = PROJECT_ROOT / ".browsers" / "playwright-profile"

# Resource types / URL patterns to block for faster loading and less noise
BLOCKED_RESOURCE_TYPES = {"media"}
BLOCKED_URL_PATTERNS = (
    "shopee.tw/games",
    "games.shopee",
    "doubleclick.net",
    "google-analytics.com",
    "googletagmanager.com",
    "facebook.net",
    "facebook.com/tr",
)


def _ensure_local_browsers_path() -> None:
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(DEFAULT_BROWSERS_DIR))


def _is_headless() -> bool:
    return os.environ.get("SHOPEE_HEADLESS", "false").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def _get_locale() -> str:
    return os.environ.get("SHOPEE_LOCALE", "zh-TW").strip() or "zh-TW"


def get_shopee_domain() -> str:
    return os.environ.get("SHOPEE_DOMAIN", "shopee.tw").strip().strip("/") or "shopee.tw"


def _get_profile_dir() -> Path:
    env_dir = os.environ.get("SHOPEE_PROFILE_DIR")
    return Path(env_dir) if env_dir else DEFAULT_PROFILE_DIR


class BrowserManager:
    """Manages a single persistent Chromium context shared across MCP tool calls."""

    def __init__(self) -> None:
        self._playwright: Optional[Playwright] = None
        self._context: Optional[BrowserContext] = None
        self._lock = asyncio.Lock()

    async def get_context(self, *, headless: Optional[bool] = None, block_noise: bool = True) -> BrowserContext:
        async with self._lock:
            if self._context is not None:
                return self._context

            _ensure_local_browsers_path()
            profile_dir = _get_profile_dir()
            profile_dir.mkdir(parents=True, exist_ok=True)

            self._playwright = await async_playwright().start()
            launch_kwargs: dict = {
                "user_data_dir": str(profile_dir),
                "headless": _is_headless() if headless is None else headless,
                "locale": _get_locale(),
                "viewport": {"width": 1280, "height": 860},
                "ignore_default_args": ["--enable-automation"],
                "args": [
                    "--disable-blink-features=AutomationControlled",
                ],
            }
            env_chrome = os.environ.get("SHOPEE_CHROME_PATH")
            if env_chrome and Path(env_chrome).is_file():
                launch_kwargs["executable_path"] = env_chrome

            self._context = await self._playwright.chromium.launch_persistent_context(
                **launch_kwargs
            )
            if block_noise:
                await self._context.route("**/*", self._route_filter)
            return self._context

    async def _route_filter(self, route: Route) -> None:
        req = route.request
        if req.resource_type in BLOCKED_RESOURCE_TYPES:
            await route.abort()
            return
        url = req.url.lower()
        if any(pat in url for pat in BLOCKED_URL_PATTERNS):
            await route.abort()
            return
        await route.continue_()

    async def new_page(self) -> Page:
        ctx = await self.get_context()
        return await ctx.new_page()

    async def close(self) -> None:
        async with self._lock:
            if self._context is not None:
                try:
                    await self._context.close()
                finally:
                    self._context = None
            if self._playwright is not None:
                try:
                    await self._playwright.stop()
                finally:
                    self._playwright = None


browser_manager = BrowserManager()
