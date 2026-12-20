# 快行食客 QuickBite Go

外勤上班族的午餐「**提前下單，到店出示取餐碼領取**」App。學校課程期末專案，以 Python + Plotly Dash 製作的響應式網頁（手機寬度優先，桌機也能看）。

- 顧客端：依過敏原、預算、飲食目標篩選附近健康餐，下單取得取餐碼與 QR。
- 店家後台：接單、核銷、管理餐點與過敏原標註、統計。
- 平台管理後台：平台總覽、入駐審核、合作店家管理、過敏原標註回報、操作紀錄。

> 開發規則與已定案的產品決策都寫在 [CLAUDE.md](CLAUDE.md)；系統分析與設計見 [docs/system-design.md](docs/system-design.md)，畫面 wireframe 見 [docs/screens/INDEX.md](docs/screens/INDEX.md)。

## 快速開始（Windows）

需要 Python 3.11 以上（開發時使用 3.14）。在專案根目錄執行：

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

帳號與密碼都在 `data/` 的 CSV 裡（虛構帳號，**僅供本機 demo**，不要換成任何真實密碼）：

| 角色 | 檔案 | 說明 |
|---|---|---|
| 顧客「小葉」 | `data/demo_customers.csv` | 人物誌：對蝦過敏、預算 200、減脂中 |
| 店家 | `data/demo_accounts.csv` | 6 家示範合作店家（M01、M02、M04–M07）各一個帳號 |
| 平台管理員 | `data/demo_admins.csv` | 一個審核員帳號 |

顧客也可以在 `/login` 自己註冊；店家可在 `/merchant/apply` 申請入駐，由管理員審核通過後，在申請進度頁取得開通連結設定密碼。

## Demo 主線（建議走法）

1. 開顧客端 → 「先完成設定」：勾選**甲殼類**、預算 **200**，儲存。
2. 首頁點「目標」標籤 → 選**減脂** → 套用。看到依標註結果過濾後的餐點（MD03、MD01、MD02 排前面）。
3. 篩選面板打開**過敏原嚴格模式** → 「未確認」的餐點被隱藏，首頁會寫出隱藏了幾份。
4. 點餐點卡片上的**店名標籤** → 地圖頁看店家星等（大頭針大小一致；店家資訊面板可往下拉收起）。
5. 點合作店家的餐點 → 「訂這份」→ 確認訂單 → 送出（會先請你登入「小葉」，偏好會保留）→ 取得**取餐碼與 QR**。
6. 另開一個瀏覽器（或無痕視窗）登入店家後台（例如 M01）→ 訂單管理看到這筆訂單與**過敏提醒** → 接單 → 開始製作 → 製作完成 → 輸入取餐碼核銷（demo 模式下也可以貼上 QR 內容）。
7. 回顧客端，訂單變成「取餐完成」，可以給評價、回報過敏原標註有誤。

其他可以展示的情境（例外畫面、管理後台、示範資料對應的餐點）見 [CLAUDE.md](CLAUDE.md) 第 4、9 節。

## 重置資料

訂單、店家修改、帳號、申請等都存在 `instance/quickbite.db`（SQLite，不會推上 GitHub）。要回到初始狀態：先停掉伺服器，再刪掉資料庫：

```powershell
Remove-Item -Recurse -Force instance
```

下次啟動會自動重建。店家與餐點的原始資料在 `data/*.csv`，不會被程式修改。

### 模擬歷史資料

資料庫是空的時候，啟動會自動產生過去 30 天（含今天稍早）的模擬資料（`services/seed.py`），讓後台看起來已經運作一段時間：

- 6 家合作店家約 600 筆訂單（大多完成並有評價，少數拒單、逾時未接單、未取餐），下單的是虛構顧客，不能登入。
- 小葉有 4 筆已完成的歷史訂單。
- 平台總覽的「需要處理的店家」會出現：便當 F 店拒單率偏高、沙拉 G 店近 7 日逾時未接單、2 則待處理的標註回報。
- 入駐審核有待審核（其中一筆超過 3 個工作天）、待補件、已退回的申請，以及對應的操作紀錄。

今天的取餐碼會接在模擬訂單後面，所以 demo 下單拿到的可能是 A03 而不是 A01。模擬資料不會改動任何餐點的過敏原標註。

想展示完全空白的狀態：刪掉資料庫後，用 `$env:QB_SEED="0"` 再啟動。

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
assets/                 # CSS、前端小腳本（離線提示、地圖面板拖拉）、dishes/ 示範餐點圖片
tools/                  # 產生示範餐點插畫的腳本
data/                   # 店家與餐點 CSV、示範帳號、CHECK_REPORT.md（資料來源與疑點）
tests/                  # pytest
docs/                   # 設計文件、wireframe 截圖與原始檔
```

## 資料說明（重要）

- **以示範資料為主，真實資料為對照。** 示範店家 `M01`–`M08`、餐點 `MD01`–`MD30` 是虛構的；畫面上不另外標示，報告時請口頭說明（資料檔仍保留示範資料的註記）。真實店家 `S01`–`S11`、餐點 `D01`–`D33` 是從店家公開資訊抄錄，多半缺營養與過敏原標示，也都不是合作店家（不能下單）；首頁預設不列，要在篩選面板開啟「顯示真實店家」。
- 過敏原只有三種狀態：**不含／含有／未確認**。沒有依據就是「未確認」，不替店家猜測；營養沒標示就是「營養未標示」，不估算。
- 真實店家的座標是用 OpenStreetMap 依地址查的**概略位置（只到路名層級）**，S06、S07、S10 等需要人工核對，詳見 `data/CHECK_REPORT.md`。
- 地圖圖磚來自 OpenStreetMap，不需要 API 金鑰。
- 示範餐點的圖片：把 AI 生圖產生的寫實照片存成 `assets/dishes/MDxx.jpg`（提示詞與檢查清單見 [docs/dish_image_prompts.md](docs/dish_image_prompts.md)），畫面會優先使用；還沒有照片的餐點顯示程式繪製的插畫（`venv\Scripts\python tools\make_dish_images.py` 重新產生）。**圖上的食材必須跟過敏原標註一致**。真實店家的餐點沒有店家授權的照片，維持灰色佔位框。

## Demo 模式

確認訂單頁的「模擬付款結果」（用來展示付款失敗）、訂單頁的「QR 內容」（可貼到店家核銷欄）、登入頁的測試帳號提示，平常都隱藏。網址加上 `?demo=1` 開啟（例如 http://127.0.0.1:8050/?demo=1），會記在這台瀏覽器；`?demo=0` 關閉。

## 示範版的限制

- 付款是模擬的（demo 模式下可在確認訂單頁選擇付款結果來展示付款失敗）；退款為模擬退款。
- 不寄 Email、簡訊或推播；開通連結顯示在申請進度頁。
- 營業時間與每時段接單上限只記錄，還不會限制下單。
- 上傳的圖片與文件只記錄檔名。
- 手機驗證碼、社群登入、忘記密碼、刪除帳號、再來一單、外送軌跡等列為擴充，尚未實作。

完整清單見 [CLAUDE.md](CLAUDE.md)。
