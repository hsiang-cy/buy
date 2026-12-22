# AGENTS.md — 蝦皮搜尋與比價 MCP 工具開發指南

本文件定義此專案的架構設計、開發規範、除錯流程與實作步驟，供開發期間所有 Agent 遵循。

---

## 1. 專案目標與核心原則

* **目標**：打造一個供 AI Agent 使用的 **蝦皮（Shopee Taiwan）搜尋與比價 MCP Server**。
* **技術棧**：Python + `uv` + `mcp` (FastMCP) + `playwright` + `beautifulsoup4` + `lxml`。
* **不污染全域**：所有相依套件、瀏覽器核心、登入 Profile 與設定檔皆放在目前專案目錄內。
* **最終成品極簡輸出原則（Token Efficiency）**：
  * 開發期間不限制除錯資訊量；但 **MCP 工具回傳給下游 Agent 的結果必須高度精煉**。
  * 只回傳比價決策所需欄位，嚴禁回傳原始 HTML、未過濾的 API JSON、廣告推薦、長篇商品描述、追蹤參數（如 `?sp_atk=...`）、影片/遊戲雜訊或圖片 base64。
  * **圖片與媒體可控（預設關閉）**：蝦皮頁面包含大量圖片、影片與互動遊戲。開發期間可自由瀏覽，但最終 MCP 工具必須讓使用者選擇是否讓 Agent 看圖片（預設 `include_images=False`，亦可透過環境變數 `SHOPEE_INCLUDE_IMAGES` 全域控制），避免圖片消耗大量 token；同時在抓取時過濾/封鎖影片與遊戲等無關資源，加速載入。
  * 所有列表工具皆須有 `limit` 上限與欄位長度裁切。
* **安全與合規邊界**：
  * 嚴禁自動繞過、破解或嘗試解決人機驗證（CAPTCHA / anti-bot）。
  * 若偵測到人機驗證或登入失效，工具須立即停止並回傳明確狀態（例如 `status: "captcha_required"` 或 `"login_required"`），交由使用者在有頭瀏覽器視窗手動處理。

---

## 2. 本地環境與共用資源

* **本地 Chrome 核心**：`.browsers/chrome/win64-159.0.8154.112/chrome-win64/chrome.exe`
* **本地登入 Profile**：`.browsers/chrome-profile`（已保存繁體中文設定與蝦皮登入狀態，Playwright 直接透過 `launch_persistent_context` 沿用，不需重新下載瀏覽器或重登）。
* **除錯工具（開發期間使用）**：
  * `.\node_modules\.bin\agent-browser.cmd`
  * `.\node_modules\.bin\chrome-devtools-mcp.cmd`（設定見 `.mcp.json`）
* **注意**：同一個 `chrome-profile` 目錄同一時間只能被一個 Chrome 程序鎖定。除錯與執行程式時避免同時開啟兩個鎖定同一 Profile 的實例。

---

## 3. 系統架構與資料流

```text
Agent (MCP Client)
  │  MCP Tool Call (精簡參數)
  ▼
src/shopee_mcp/server.py      (FastMCP 入口：參數驗證、錯誤包裝、極簡回傳)
  │
  ├── src/shopee_mcp/browser.py    (單例 Persistent Context：沿用本地 Chrome 與 Profile)
  ├── src/shopee_mcp/scraper.py    (雙層擷取：主路徑 API JSON 攔截 + 備援 BeautifulSoup)
  └── src/shopee_mcp/models.py     (資料清洗與精煉 Schema，過濾雜訊與冗餘欄位)
```

### 雙層擷取策略
1. **主路徑 — API JSON 攔截（優先）**：
   * Playwright 導覽頁面時，透過 `page.on("response")` 監聽蝦皮前端的搜尋 / 商品詳情 API JSON。
   * 優點：速度快、不需等整頁圖片與 React 元件渲染、欄位結構穩定。
2. **備援路徑 — `page.content()` + BeautifulSoup (`lxml`)**：
   * 若 API 路徑變動或未攔截到 JSON，一次取回整份 HTML，在 Python 本地使用 `BeautifulSoup(..., "lxml")` 解析。
   * 避免使用 Playwright 逐一 `locator` 查詢造成大量跨進程 RPC 往返。

---

## 4. MCP 工具規格（最終成品）

### 4.1 `shopee_search`
搜尋商品並回傳精簡比價清單。
* **輸入參數**：
  * `query: str`（搜尋關鍵字）
  * `sort_by: Literal["relevancy", "sales", "price_asc", "price_desc", "ctime"] = "relevancy"`
  * `min_price: int | None = None`
  * `max_price: int | None = None`
  * `limit: int = 10`（預設 10，上限 30）
  * `include_images: bool = False`（預設不回傳圖片以節省 token；設為 `True` 時才附上精簡的商品縮圖 URL）
* **回傳欄位（每筆商品僅保留）**：
  * `name`（截斷至 80 字）
  * `price` / `price_min` / `price_max`（台幣整數）
  * `sold`（已售出數量）
  * `rating`（星等，小數點一位）
  * `location`（出貨地）
  * `is_official`（是否商城 / 優選）
  * `url`（乾淨商品連結：`https://shopee.tw/product/{shop_id}/{item_id}`）
  * `image`（僅在 `include_images=True` 時回傳單張主圖 URL，否則省略）

### 4.2 `shopee_get_item`
取得單一商品的各規格實際價格與運費，避免搜尋頁只顯示「引流最低價規格」造成比價失真。
* **輸入參數**：
  * `url: str`（蝦皮商品連結）
  * `include_images: bool = False`（預設不回傳圖片；設為 `True` 時才回傳精簡主圖/規格圖 URL，上限 5 張）
* **回傳欄位（精簡）**：
  * `name`、`shop_name`、`rating`、`sold`
  * `models`: `[{ "name": "規格名稱", "price": 價格, "stock": 庫存 }]`（過濾無關欄位）
  * `shipping`: 精簡運費摘要
  * `url`
  * `images`（僅在 `include_images=True` 時回傳，否則省略；不回傳影片與遊戲素材）

---

## 5. 開發與版本控制規範

1. **實測驅動開發（使用 `agent-browser` / `devtools`）**：
   * 在撰寫任何解析器之前，必須先用 `agent-browser` 或 `chrome-devtools-mcp` 實際開啟蝦皮頁面，檢查真實的 Network API URL、JSON 欄位與 DOM 結構，不憑空猜測。
2. **小步提交（Atomic Commits）**：
   * 每完成一個小步驟並驗證通過，立即使用 `jj` 提交一個清楚的變更。
   * 提交前確認 `.gitignore` 已排除敏感與大型目錄：`.browsers/`、`node_modules/`、`.venv/`、`__pycache__/`、`*.log`。
3. **可切換有頭 / 無頭模式**：
   * 預設使用有頭模式（`SHOPEE_HEADLESS=false`），方便開發除錯與手動處理人機驗證。

---

## 6. 分階段實作計畫

* **Step 0**：建立 `.gitignore`，初始化 `jj` 版本控制，提交 `AGENTS.md`。
* **Step 1**：使用 `uv` 初始化 Python 專案（`pyproject.toml`、`mcp`、`playwright`、`beautifulsoup4`、`lxml`）並提交。
* **Step 2**：實作 `browser.py`，驗證 Playwright 能直接啟動本地 Chrome + `.browsers/chrome-profile` 並維持登入狀態，提交。
* **Step 3**：透過 `agent-browser` / `chrome-devtools-mcp` 實測蝦皮搜尋頁與商品頁，記錄實際 API 端點與 JSON/DOM 結構。
* **Step 4**：實作 `models.py` 與 `scraper.py` 的搜尋功能（JSON 攔截 + BeautifulSoup 備援 + 驗證頁偵測），驗證輸出精簡度後提交。
* **Step 5**：實作 `scraper.py` 的商品詳情/規格抓取功能，驗證後提交。
* **Step 6**：實作 `server.py`（FastMCP）、更新 `.mcp.json`，完成端到端測試並提交。
