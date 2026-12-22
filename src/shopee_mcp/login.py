"""Interactive helper to open Shopee Taiwan in the managed Playwright browser for manual login."""

from __future__ import annotations

import asyncio

from shopee_mcp.browser import browser_manager, get_shopee_domain


async def _run_login() -> None:
    ctx = await browser_manager.get_context(headless=False, block_noise=False)
    page = ctx.pages[0] if ctx.pages else await ctx.new_page()
    await page.goto(f"https://{get_shopee_domain()}/buyer/login", wait_until="domcontentloaded")
    print("Shopee login window opened. Complete login and any verification in the browser.")
    print("Press Enter here after login completes to close and save session...")
    try:
        await asyncio.to_thread(input)
    except EOFError:
        pass
    finally:
        await browser_manager.close()
        print("已關閉瀏覽器並保存登入狀態。")


def main() -> None:
    asyncio.run(_run_login())


if __name__ == "__main__":
    main()
