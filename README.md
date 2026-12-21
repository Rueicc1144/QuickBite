# 快行食客 QuickBite Go

外勤上班族的午餐「**提前下單，到店出示取餐碼領取**」App。學校課程期末專案，以 Python + Plotly Dash 製作的響應式網頁（手機寬度優先，桌機也能看）。

- 顧客端：依過敏原、預算、飲食目標篩選附近健康餐，下單取得取餐碼與 QR。
- 店家後台：接單、核銷、管理餐點與過敏原標註、統計。
- 平台管理後台：平台總覽、入駐審核、合作店家管理、過敏原標註回報、操作紀錄。

> 系統分析與設計見 [docs/system-design.md](docs/system-design.md)，UI 設計說明見 [docs/ui-design-notes.md](docs/ui-design-notes.md)，畫面 wireframe 見 [docs/screens/INDEX.md](docs/screens/INDEX.md)。

## 快速開始（Windows）

需要 Python 3.11 以上。在專案根目錄執行：

```powershell
python -m venv venv
venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

打開 `.env`，在 `QB_SECRET_KEY=` 後面填一串任意的長字串（例如用 `python -c "import secrets; print(secrets.token_hex(32))"` 產生）。沒填也能跑，但每次重啟伺服器後，店家與管理員需要重新登入，舊的取餐 QR 也會失效。

啟動：

```powershell
venv\Scripts\python app.py
```

打開瀏覽器：

| 介面 | 網址 |
|---|---|
| 顧客端 | http://127.0.0.1:8050 |
| 店家後台 | http://127.0.0.1:8050/merchant/login |
| 平台管理後台 | http://127.0.0.1:8050/admin/login |

預設是 debug 模式（右下角有 Dash 的除錯工具列，修改程式會自動重新載入）。要關閉：

```powershell
$env:QB_DEBUG = "0"; venv\Scripts\python app.py
```

macOS / Linux 把 `venv\Scripts\` 換成 `venv/bin/`、`copy` 換成 `cp` 即可。

## 示範帳號

帳號與密碼都在 `data/` 的 CSV 裡（虛構帳號，僅供本機試用）：

| 角色 | 檔案 | 說明 |
|---|---|---|
| 顧客「小葉」 | `data/demo_customers.csv` | 人物誌：對蝦過敏、預算 200、減脂中 |
| 店家 | `data/demo_accounts.csv` | 6 家示範合作店家（M01、M02、M04–M07）各一個帳號 |
| 平台管理員 | `data/demo_admins.csv` | 一個審核員帳號 |

顧客也可以在 `/login` 自己註冊；店家可在 `/merchant/apply` 申請入駐，由管理員審核通過後，在申請進度頁取得開通連結設定密碼。

## 功能導覽

- **個人化篩選**：首次使用設定要排除的過敏原、預算與飲食目標（減脂／增肌／不限），首頁依標註結果過濾並排序餐點。過敏原有「不含／含有／未確認」三種狀態，可開啟嚴格模式隱藏「未確認」的餐點。
- **地圖找店**：餐點卡片上的店名可跳到地圖，查看店家星等與步行時間。
- **提前下單**：合作店家的餐點可直接下單，付款後取得取餐碼與 QR；店家後台會看到訂單與顧客的過敏提醒，接單、製作、核銷後，顧客可以評價並回報標註有誤。
- **例外狀況**：付款失敗、店家拒單（附替代推薦）、無網路、無法取得定位、店家暫停接單等都有對應畫面。

## 重置資料

訂單、店家修改、帳號、申請等都存在 `instance/quickbite.db`（SQLite，不會推上 GitHub）。要回到初始狀態：先停掉伺服器，再刪掉資料庫：

```powershell
Remove-Item -Recurse -Force instance
```

下次啟動會自動重建。店家與餐點的原始資料在 `data/*.csv`，不會被程式修改。

### 模擬歷史資料

資料庫是空的時候，啟動會自動產生過去 30 天的模擬營運資料（`services/seed.py`，固定亂數種子，每次結果相同），包含約 600 筆訂單與評價、入駐申請、標註回報與操作紀錄，讓店家與管理後台有資料可看。模擬資料不會改動任何餐點的過敏原標註。

不需要模擬資料時，刪掉資料庫後用 `$env:QB_SEED="0"` 再啟動。

## 測試

```powershell
venv\Scripts\python -m pytest -q
```

測試涵蓋服務層：過敏原三態與嚴格模式、預算、飲食目標與排序、步行時間、訂單狀態機、逾時規則、取餐碼與 QR、店家與管理端流程，以及「畫面不得出現備餐時間、免排隊、保證安全」等文案規則。

資料檔檢查（欄位數、ID 不重複、店家代號對得上、價格為數字）：

```powershell
venv\Scripts\python check_dishes.py data/dishes.csv data/stores.csv
venv\Scripts\python check_dishes.py data/demo_dishes.csv data/demo_stores.csv
```

## 專案結構

```
app.py                  # 啟動、全站版面、偏好同步
pages/
  customer/             # 顧客端頁面（首頁、地圖、店家、餐點、下單、付款、訂單、搜尋、收藏、登入…）
  merchant/             # 店家後台（登入、總覽、訂單、餐點、編輯、統計、設定、申請入駐、開通）
  admin/                # 平台管理後台（總覽、入駐審核、合作店家、標註回報、操作紀錄）
  not_found_404.py      # 找不到頁面
components/             # 共用 UI 元件、登入狀態、店家聯絡資訊
services/               # 純 Python 服務層（不依賴 Dash，可直接測試）
  catalog.py            # 載入 CSV、合併示範資料、套用店家修改
  filtering.py          # 過敏原、預算、目標、收藏篩選
  ranking.py            # 排序
  walking.py            # 步行時間
  orders.py             # 訂單、狀態機、逾時、評價
  pickup.py             # 取餐 QR（簽章 token）
  merchant.py / admin.py / auth.py / customers.py / locations.py
assets/                 # CSS、前端小腳本（離線提示、地圖面板拖拉、展示模式）、dishes/ 示範餐點圖片
tools/                  # 產生示範餐點插畫的腳本
data/                   # 店家與餐點 CSV、示範帳號、CHECK_REPORT.md（資料來源與疑點）
tests/                  # pytest
docs/                   # 設計文件、wireframe 截圖與原始檔
```

## 資料說明（重要）

- **以示範資料為主，真實資料為對照。** 示範店家 `M01`–`M08`、餐點 `MD01`–`MD30` 是虛構的（資料檔以 `is_demo` 欄位與來源註記區分）。真實店家 `S01`–`S11`、餐點 `D01`–`D33` 是從店家公開資訊抄錄，多半缺營養與過敏原標示，也都不是合作店家（不能下單）；首頁預設不列，要在篩選面板開啟「顯示真實店家」。
- 過敏原只有三種狀態：**不含／含有／未確認**。沒有依據就是「未確認」，不替店家猜測；營養沒標示就是「營養未標示」，不估算。
- 真實店家的座標是用 OpenStreetMap 依地址查的**概略位置（只到路名層級）**，S06、S07、S10 等需要人工核對，詳見 `data/CHECK_REPORT.md`。
- 地圖圖磚來自 OpenStreetMap，不需要 API 金鑰。
- 示範餐點的圖片是 AI 生成的照片（`assets/dishes/`，提示詞見 [docs/dish_image_prompts.md](docs/dish_image_prompts.md)），圖上的食材與過敏原標註一致；沒有照片時改用程式繪製的插畫（`tools/make_dish_images.py`）。真實店家的餐點沒有授權照片，顯示灰色佔位框。

## 展示模式

網址加上 `?demo=1`（例如 http://127.0.0.1:8050/?demo=1）會顯示平常隱藏的測試用操作：確認訂單頁的「模擬付款結果」（可模擬付款失敗）、訂單頁的「QR 內容」（可貼到店家核銷欄）、登入頁的測試帳號提示。設定記在瀏覽器裡，`?demo=0` 關閉。

## 目前的限制

- 付款與退款都是模擬的，沒有串接金流。
- 不寄 Email、簡訊或推播；開通連結顯示在申請進度頁。
- 營業時間與每時段接單上限只記錄，還不會限制下單。
- 上傳的圖片與文件只記錄檔名。
- 手機驗證碼、社群登入、忘記密碼、刪除帳號、再來一單、外送軌跡等列為擴充，尚未實作。
