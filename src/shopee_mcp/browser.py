"""Singleton Playwright persistent browser manager for Shopee Taiwan."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from playwright.async_api import Browser, BrowserContext, Page, Playwright, Route, async_playwright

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
    return os.environ.get("SHOPEE_HEADLESS", "true").strip().lower() not in {
        "0",
        "false",
        "no",
    }


def _get_locale() -> str:
    return os.environ.get("SHOPEE_LOCALE", "zh-TW").strip() or "zh-TW"


def get_shopee_domain() -> str:
    return os.environ.get("SHOPEE_DOMAIN", "shopee.tw").strip().strip("/") or "shopee.tw"


def _get_profile_dir() -> Path:
    env_dir = os.environ.get("SHOPEE_PROFILE_DIR")
    return Path(env_dir) if env_dir is not None and env_dir != "" else DEFAULT_PROFILE_DIR


def _get_cdp_url() -> str | None:
    raw = os.environ.get("SHOPEE_CDP_URL", "").strip()
    if not raw:
        return None
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https", "ws", "wss"}:
        raise ValueError("SHOPEE_CDP_URL must use http(s) or ws(s) scheme.")
    if parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError(
            "SHOPEE_CDP_URL must point to localhost (127.0.0.1 / localhost / ::1) for security."
        )
    return raw


class BrowserManager:
    """Manages a single persistent Chromium context or a local CDP connection."""

    def __init__(self) -> None:
        self._playwright: Playwright | None = None
        self._cdp_browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._is_cdp: bool = False
        self._is_headless: bool = False
        self._lock = asyncio.Lock()

    async def get_context(self, *, headless: bool | None = None, block_noise: bool = True) -> BrowserContext:
        async with self._lock:
            if self._context is not None:
                return self._context

            cdp_url = _get_cdp_url()
            if cdp_url is not None:
                self._playwright = await async_playwright().start()
                self._cdp_browser = await self._playwright.chromium.connect_over_cdp(cdp_url)
                self._is_cdp = True
                self._context = (
                    self._cdp_browser.contexts[0]
                    if self._cdp_browser.contexts
                    else await self._cdp_browser.new_context()
                )
                return self._context

            _ensure_local_browsers_path()
            profile_dir = _get_profile_dir()
            profile_dir.mkdir(parents=True, exist_ok=True)

            self._playwright = await async_playwright().start()
            use_headless = _is_headless() if headless is None else headless
            extra_args = ["--disable-blink-features=AutomationControlled"]
            if use_headless:
                extra_args.append("--headless=new")

            launch_kwargs: dict[str, Any] = {
                "user_data_dir": str(profile_dir),
                "headless": use_headless,
                "locale": _get_locale(),
                "viewport": {"width": 1280, "height": 860},
                "ignore_default_args": ["--enable-automation", "--no-sandbox"],
                "args": extra_args,
            }
            if use_headless:
                launch_kwargs["user_agent"] = (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/134.0.0.0 Safari/537.36"
                )
            env_chrome = os.environ.get("SHOPEE_CHROME_PATH")
            if env_chrome is not None and Path(env_chrome).is_file():
                launch_kwargs["executable_path"] = env_chrome
                self._context = await self._playwright.chromium.launch_persistent_context(
                    **launch_kwargs
                )
            else:
                # Prefer system-installed Chrome / Edge (with isolated profile) to avoid
                # requiring a separate 150MB+ Chromium download, falling back to bundled Chromium.
                use_bundled = os.environ.get("SHOPEE_USE_BUNDLED_CHROMIUM", "false").strip().lower() in {
                    "1",
                    "true",
                    "yes",
                }
                channels: list[str | None] = [None] if use_bundled else ["chrome", "msedge", None]
                last_err: Exception | None = None
                for ch in channels:
                    try:
                        opts = dict(launch_kwargs)
                        if ch is not None:
                            opts["channel"] = ch
                        self._context = await self._playwright.chromium.launch_persistent_context(
                            **opts
                        )
                        last_err = None
                        break
                    except Exception as exc:
                        last_err = exc
                if self._context is None:
                    raise last_err or RuntimeError("Failed to launch browser context")

            ctx = self._context
            self._is_headless = use_headless
            if block_noise:
                await ctx.route("**/*", self._route_filter)
            return ctx

    async def open_headed_for_manual_action(self, url: str) -> bool:
        """Switch to a visible (headed) browser window and open `url` for manual verification/login."""
        if not self._is_cdp and self._is_headless:
            await self.close()
        ctx = await self.get_context(headless=False, block_noise=False)
        page = await ctx.new_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        return True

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

    async def new_page(self, *, block_noise: bool = True) -> Page:
        ctx = await self.get_context(block_noise=block_noise)
        page = await ctx.new_page()
        # In CDP mode, apply route filtering only to pages opened by this tool
        # so the user's own browser tabs are never affected.
        if self._is_cdp and block_noise:
            await page.route("**/*", self._route_filter)
        return page

    async def close(self) -> None:
        async with self._lock:
            if self._context is not None:
                try:
                    # Never close the user's browser window when connected via CDP.
                    if not self._is_cdp:
                        await self._context.close()
                finally:
                    self._context = None
            self._cdp_browser = None
            self._is_cdp = False
            if self._playwright is not None:
                try:
                    await self._playwright.stop()
                finally:
                    self._playwright = None


browser_manager = BrowserManager()
