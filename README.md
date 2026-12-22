# shopee-mcp

供 AI Agent 使用的 **蝦皮（Shopee）搜尋與比價 MCP Server**。

透過本地管理的 Playwright Chromium 攔截蝦皮前端 API JSON（並搭配 BeautifulSoup 備援），將商品搜尋結果與各規格實際價格清洗為極簡 JSON，大幅降低 AI Agent 的 Token 消耗。

---

## 功能特色

* **商品搜尋與篩選（`shopee_search`）**：
  * 支援排序：相關度（`relevancy`）、銷量（`sales`）、價格低到高（`price_asc`）、價格高到低（`price_desc`）、最新上架（`ctime`）。
  * 支援篩選：價格區間（`min_price` / `max_price`）、最低星等（`rating_filter`）、商城限定（`official_only`）、優選賣家（`preferred_only`）、免運（`free_shipping`）。
  * **賣家資訊與同店搜尋**：回傳 `shop_id` 與 `shop_name`，並可指定 `shop_id` 在同一賣場內搜尋商品（方便湊免運）。
* **商品規格與運費查詢（`shopee_get_item`）**：
  * 取得單一商品的各規格/數量實際價格、原價、庫存與運費摘要，避免被搜尋頁的「引流最低價規格」誤導。
  * 支援選用參數 `include_specs`（商品規格屬性表）與 `include_description`（精簡商品描述），預設關閉以節省 Token。
* **極簡輸出（Token Efficiency）**：
  * 僅回傳比價決策所需欄位，自動過濾廣告、追蹤參數、影片與遊戲素材。
  * **圖片預設關閉**（`include_images=False`），需要時才開啟以節省 Token。
* **跨區域與多語系支援**：可透過環境變數切換不同國家站點（如 `shopee.tw`、`shopee.sg`、`shopee.com.my`）與語系。
* **完全本地隔離**：相依套件、瀏覽器核心與登入 Profile 皆存放於專案目錄內，不污染系統全域環境。

---

## 環境需求

* Python `>= 3.11`
* [`uv`](https://docs.astral.sh/uv/)

---

## 安裝步驟

### 1. 下載專案並安裝 Python 依賴

可依需求選擇安裝位置（兩者皆為本地隔離，不污染全域 Python 環境）：

* **方式一：安裝於獨立目錄（多專案共用，推薦）**
  * Windows (PowerShell)：
    ```powershell
    git clone https://github.com/hsiang-cy/buy.git "$HOME\.shopee-mcp"
    cd "$HOME\.shopee-mcp"
    uv sync
    ```
  * macOS / Linux (bash/zsh)：
    ```bash
    git clone https://github.com/hsiang-cy/buy.git ~/.shopee-mcp
    cd ~/.shopee-mcp
    uv sync
    ```
* **方式二：安裝於當前工作目錄內（完全限於該目錄，不影響家目錄或全域）**
  ```bash
  git clone https://github.com/hsiang-cy/buy.git ./.shopee-mcp
  cd ./.shopee-mcp
  uv sync
  ```
  > 若放進其他 Git 專案內，建議將 `.shopee-mcp/` 加入該專案的 `.gitignore`。

### 2. 一鍵配置 MCP 與 Skill

執行以下指令，自動在工作目錄建立（或更新）`.mcp.json` 並安裝 `shopee-compare` skill：

```bash
uv run shopee-setup
```

> 若你是安裝在獨立目錄（如 `~/.shopee-mcp`），可指定目標工作目錄：`uv run shopee-setup /path/to/your/workspace`。

### 3. 首次登入蝦皮

執行以下指令開啟獨立瀏覽器視窗並手動登入，登入狀態會保存於 `.browsers/playwright-profile`（自動使用系統 Chrome / Edge，與你平常的瀏覽器完全隔離）：

```bash
uv run shopee-login
```

登入完成後，依終端機提示關閉視窗，重新載入 MCP Client 即可開始使用。後續預設以**無頭模式（背景執行）**運作，不會跳出視窗。

---

## 進階選項

* **電腦沒有 Chrome / Edge 時**：可將獨立的 Playwright Chromium 安裝在專案內：
  * Windows：` $env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.browsers\playwright"; uv run playwright install chromium`
  * macOS / Linux：`PLAYWRIGHT_BROWSERS_PATH="$PWD/.browsers/playwright" uv run playwright install chromium`
* **沿用日常 Chrome / Edge（`SHOPEE_CDP_URL`）**：若不想重新登入，可在啟動日常瀏覽器時開啟本機遠端除錯（`--remote-debugging-port=9222` 或 `chrome://inspect/#remote-debugging`），並在 `.mcp.json` 加入 `"SHOPEE_CDP_URL": "http://127.0.0.1:9222"`（僅限 localhost，不干擾既有分頁，結束時不關閉瀏覽器）。

---

## 設定 MCP Client

在你的 MCP Client 設定檔（例如 `.mcp.json`）加入以下設定，並將 `--directory` 改為你的實際專案路徑：

```json
{
  "mcpServers": {
    "shopee": {
      "command": "uv",
      "args": [
        "--directory",
        "/path/to/buy",
        "run",
        "shopee-mcp"
      ],
      "env": {
        "SHOPEE_DOMAIN": "shopee.tw",
        "SHOPEE_LOCALE": "zh-TW",
        "SHOPEE_HEADLESS": "true",
        "SHOPEE_INCLUDE_IMAGES": "false"
      }
    }
  }
}
```

### 環境變數說明

| 變數名稱 | 預設值 | 說明 |
| --- | --- | --- |
| `SHOPEE_DOMAIN` | `shopee.tw` | 蝦皮站點網域（例如 `shopee.tw`、`shopee.sg`、`shopee.com.my`） |
| `SHOPEE_LOCALE` | `zh-TW` | 瀏覽器語系設定（例如 `zh-TW`、`en-US`） |
| `SHOPEE_HEADLESS` | `true` | 是否使用無頭模式（預設背景執行不跳視窗；遇到人機驗證時可暫改 `false`） |
| `SHOPEE_INCLUDE_IMAGES` | `false` | 全域控制是否回傳商品圖片 URL |
| `SHOPEE_PROFILE_DIR` | `.browsers/playwright-profile` | 自訂瀏覽器 Profile 存放路徑 |
| `SHOPEE_CDP_URL` | *(空)* | 本機 CDP 位址（如 `http://127.0.0.1:9222`），設定後直接連到現有瀏覽器（僅限 localhost） |

---

## 注意事項

* **人機驗證（CAPTCHA）**：本工具不會自動破解或繞過人機驗證。若偵測到驗證頁或登入失效，工具會立即回傳 `captcha_required` 或 `login_required`，請於瀏覽器視窗手動完成驗證或重新執行 `uv run shopee-login`。
* **Profile 鎖定**：同一個 `.browsers/playwright-profile` 目錄同一時間只能由一個 Chromium 程序使用，執行 MCP Server 時請勿同時開啟 `shopee-login`。
