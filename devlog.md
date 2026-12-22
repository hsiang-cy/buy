# Devlog

- **Init**: Local-only workspace (`uv` + `jj`), `.gitignore` excludes `.browsers/`, `.venv/`.
- **Browser**: Switched from Node Chrome to Python Playwright Chromium (`.browsers/playwright`, `.browsers/playwright-profile`); added `shopee-login` CLI; blocked media/games/trackers.
- **API Discovery**: Verified `/api/v4/search/search_items` (`item_card_displayed_asset` + `item_data`) and `/api/v4/pdp/get_pc` (`item.models`, `shop_detailed`, `product_shipping`).
- **Scraper & Models**: Dual-layer fetch (API JSON intercept + BeautifulSoup `lxml` fallback); compact JSON output; opt-in images (`include_images=False`); auto-stop on `login_required` / `captcha_required`.
- **Search Enhancements**: Added `shop_id`/`shop_name` for free-shipping bundling; added `sort_by`, price range, `rating_filter`, `official_only`, `preferred_only`, `free_shipping`, `shop_id`, `page_num`.
- **MCP & Skill**: Built `MCPServer` (`mcp` 2.x) exposing `shopee_search` and `shopee_get_item`; added `.agents/skills/shopee-compare/SKILL.md`.
- **Cleanup & i18n**: Removed Node/JS artifacts; parameterized `SHOPEE_DOMAIN` and `SHOPEE_LOCALE` for multi-language/region use.
- **Docs & CDP**: Added `README.md`; added localhost-only `SHOPEE_CDP_URL` option to reuse an existing browser without touching user tabs.
- **v0.2.0**: Defaulted headless mode (`SHOPEE_HEADLESS=true`); auto-preferred system Chrome/Edge with isolated profile; added variant `original_price`, opt-in `include_specs` / `include_description`, and `__version__`.
- **Lint & Skill**: Added strict `ruff` + `ty` (`all = "error"`); added grill-me-style clarification mode with quick-search bypass in `SKILL.md`.
- **Defaults & Prompting**: Defaulted `shopee_search` to full first page (`limit=None`); defaulted item description cap to 100 chars (`description_max_len`); skill now proactively asks Mode A vs Mode B before searching.
- **UX & Setup**: Removed `--no-sandbox` banner; switched headless to `--headless=new` with desktop UA; added `shopee-setup` CLI to auto-configure `.mcp.json` and install skill; streamlined `README.md`.
- **Headed Handoff**: Auto-switch from headless to a visible browser window on `captcha_required` / `login_required` so the user can handle verification manually.
