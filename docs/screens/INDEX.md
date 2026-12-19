# 畫面索引

畫面來源：Claude Design 畫布（共 37 個），最後更新 2026-12-19（過敏原統一為 8 項、營養欄位改為脂肪）。圖片為 wireframe 的靜態截圖（顧客端 390 px 寬、2 倍解析度；店家與管理員端 1280 px 寬）。

## 顧客端（24）

| 檔案 | 畫面 | 尺寸 |
| :-- | :-- | :-- |
| `customer/01_Login.png` | ① 登入／註冊（A01、A02、A05） | 390×844 |
| `customer/02_Settings.png` | ② 首次設定（B01–B05） | 390×900 |
| `customer/03_Main.png` | ③ 首頁：餐點列表（C01–C04） | 390×844 |
| `customer/04_Map.png` | ④ 地圖：店家位置（C10） | 390×844 |
| `customer/05_Detail.png` | ⑤ 店家菜單頁（D01–D03） | 390×844 |
| `customer/06_Checkout.png` | ⑥ 確認訂單（E01–E06） | 390×1030 |
| `customer/07_Tracking.png` | ⑦ 訂單追蹤（F01–F04） | 390×844 |
| `customer/08_Empty.png` | ③b 首頁空狀態（C04） | 390×844 |
| `customer/09_Dish.png` | ⑧ 餐點詳情（D04） | 390×1180 |
| `customer/10_LocSheet.png` | ⑨ 切換地點面板（C05） | 390×844 |
| `customer/11_FilterSheet.png` | ⑩ 調整篩選面板（C02） | 390×844 |
| `customer/12_Me.png` | ⑪ 我的設定（B06） | 390×1060 |
| `customer/13_Orders.png` | ⑫ 訂單列表（F05） | 390×844 |
| `customer/14_Cancel.png` | ⑬ 取消訂單確認（F04） | 390×844 |
| `customer/15_Done.png` | ⑭ 取餐完成與回饋（F06） | 390×844 |
| `customer/16_Search.png` | ⑮ 搜尋（C06） | 390×844 |
| `customer/17_Sort.png` | ⑯ 排序面板（C07） | 390×844 |
| `customer/18_Favorites.png` | ⑰ 我的收藏（B07） | 390×844 |
| `customer/19_Reject.png` | ⑱ 例外：店家拒單／售完（F07） | 390×844 |
| `customer/20_PayFail.png` | ⑲ 例外：付款失敗（E07） | 390×844 |
| `customer/21_NoLocation.png` | ⑳ 例外：定位未開啟（C08） | 390×844 |
| `customer/22_Offline.png` | ㉑ 例外：無網路（C09） | 390×844 |
| `customer/23_Closed.png` | ㉒ 例外：暫停接單／已打烊（D05） | 390×844 |
| `customer/24_DishInfo.png` | ㉓ 非合作店家餐點（D06） | 390×960 |

## 店家端（9）

| 檔案 | 畫面 | 尺寸 |
| :-- | :-- | :-- |
| `merchant/01_MLogin.png` | M1 店家登入／申請入駐 | 1280×800 |
| `merchant/02_MDash.png` | M2 總覽 | 1280×800 |
| `merchant/03_MOrders.png` | M3 訂單管理 | 1280×800 |
| `merchant/04_MMenu.png` | M4 餐點管理 | 1280×800 |
| `merchant/05_MEdit.png` | M5 編輯餐點與過敏原標註 | 1280×1060 |
| `merchant/06_MStats.png` | M6 統計分析 | 1280×900 |
| `merchant/07_MSettings.png` | M7 店家設定 | 1280×900 |
| `merchant/08_MApply.png` | M8 店家申請入駐表單 | 1280×1240 |
| `merchant/09_MApplied.png` | M9 申請狀態查詢 | 1280×840 |

## 管理員端（4）

| 檔案 | 畫面 | 尺寸 |
| :-- | :-- | :-- |
| `admin/01_AReview.png` | A1 入駐審核列表 | 1280×800 |
| `admin/02_ADetail.png` | A2 審核申請詳情 | 1280×960 |
| `admin/03_APartners.png` | A3 合作店家管理 | 1280×800 |
| `admin/04_AReports.png` | A4 過敏原標註回報 | 1280×900 |

> 括號內的 A01、B01、C01… 是功能編號，對照 `../system-design.md` 第 3 章。
> wireframe 中 `[N]`、`[餐點名稱]` 等方括號為待代入的資料欄位。
