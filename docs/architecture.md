# 系統架構介紹

快行食客 QuickBite Go 的系統架構、專案目錄結構，以及 Dash 在專案中的用法。

## 一、系統架構

整個系統是**一個 Python 程式**，顧客端、店家後台、平台管理後台都在同一個 Dash app 裡，用網址區分。

```
瀏覽器（手機／桌機）
   │  點擊、輸入 → Dash 送出 callback 請求
   ▼
畫面層  pages/ + components/    Dash 頁面與共用元件
   │  呼叫函式
   ▼
服務層  services/               篩選、排序、訂單、審核等規則（不依賴 Dash）
   │
   ▼
資料層  data/*.csv              店家與餐點原始資料，pandas 讀取，程式不修改
        instance/quickbite.db   SQLite：訂單、評價、帳號、店家修改、操作紀錄
```

- **規則與畫面分開**：過敏原過濾、訂單狀態等規則都在服務層，可以不開網頁直接測試。
- **店家修改即時生效**：店家改的內容存在 SQLite，讀取時疊加到 CSV 上，所以三端看到的是同一份資料。

## 二、專案目錄結構

```
app.py          程式入口：建立 Dash app、全站版面、底部導覽列
pages/          31 個頁面，一個檔案一頁
  customer/     顧客端 13 頁
  merchant/     店家後台 10 頁
  admin/        平台管理後台 7 頁
  not_found_404.py
components/     共用元件（餐點卡、標籤、面板）與登入狀態
services/       服務層：filtering 篩選、ranking 排序、orders 訂單、pickup 取餐 QR 等
data/           店家與餐點 CSV、示範帳號
assets/         CSS、少量 JavaScript、插畫與餐點照片（Dash 會自動載入 CSS 和 JS）
tests/          自動測試
tools/          產生餐點插畫的腳本
docs/           設計文件與 wireframe
```

## 三、Dash 怎麼用在專案裡

| Dash 功能 | 用在哪裡 |
|---|---|
| 多頁面 `use_pages` | 每頁用 `register_page` 登記網址，例如 `/dish/<dish_id>` 一個檔案就能顯示所有餐點 |
| 版面 `html`、`dcc` | 用 Python 寫畫面，外觀由 `assets/style.css` 控制 |
| 互動 `@callback` | 約 80 個，處理篩選、下單、接單、審核等操作 |
| 瀏覽器儲存 `dcc.Store` | 過敏原、預算、目標存在瀏覽器，重新整理後還在 |
| 定時更新 `dcc.Interval` | 訂單追蹤頁每 4 秒、店家訂單頁每 5 秒更新 |
| 動態按鈕 pattern-matching | 地圖大頭針、訂單按鈕數量不固定，用同一個 callback 處理 |
| 地圖 `dash-leaflet` | 大頭針顯示星等，底圖是 OpenStreetMap |
| 登入 Flask Session | Dash 底層是 Flask，直接用它記住三種角色的登入狀態 |

### 例子：使用者改了過敏原，首頁怎麼更新？

1. 按「套用」，callback 把新設定寫進 `prefs`（`dcc.Store`）。
2. 首頁的 callback 監聽 `prefs`，自動觸發。
3. 它呼叫服務層的 `list_dishes()`，取得過濾並排序後的餐點。
4. 回傳新的餐點卡片，Dash 只更新那一塊，不用重新載入整頁。

```python
@callback(Output("h-list", "children"), Input("prefs", "data"))   # 簡化版
def render(prefs):
    result = list_dishes(to_prefs(prefs), location_of(prefs))
    return [ui.dish_card(d) for d in result.items]
```

## 四、補充說明

- **圖表**：沒有使用 Plotly 圖表（`dcc.Graph`），後台長條圖是用 HTML 和 CSS 畫的。
- **訂單更新**：店家端靠定時查詢取得新訂單，不是即時推播，最多約慢 5 秒。
