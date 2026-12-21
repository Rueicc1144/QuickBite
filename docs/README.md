# docs/ 說明

| 檔案／資料夾 | 內容 |
| :-- | :-- |
| `system-design.md` | 系統分析與設計文件 v2.0：需求、資料表與服務層介面。附錄 A 列出與期中版的差異 |
| `ui-design-notes.md` | UI 設計說明：設計原則對照、與最初原型的差異、迭代紀錄與已知風險 |
| `快行食客 UI 設計說明：設計原則對照與迭代紀錄.pdf` | UI 設計說明的 PDF 版 |
| `dish_image_prompts.md` | 示範餐點照片的生成提示詞，以及每道餐點「畫面不能出現」的食材（對應過敏原標註） |
| `25245.jpg` | 最初的手繪草圖 |
| `screens/` | 37 張 wireframe 截圖（顧客端 24、店家端 9、管理員端 4），索引見 `screens/INDEX.md` |
| `src/` | wireframe 的原始 HTML 與 CSS（`*.dc.html`、`wf.css`、`wfw.css`、`canvas.json`） |

## 關於 wireframe

wireframe 是低擬真稿：餐點圖片為灰色佔位，店名、餐點名稱與數字也多為佔位，實際內容以 `data/` 的資料檔為準。

wireframe 完成後，資料與畫面做過以下統一，實作版本以此為準：

- 過敏原統一為 8 項：甲殼類、魚、蛋、堅果、麩質、乳製品、大豆、芝麻。
- 營養欄位統一為熱量、蛋白質、脂肪、碳水（原本畫面上的「鹽」改為「脂肪」）。
- 自訂過敏原列為擴充，畫面上的「＋ 自訂」已移除。

## 重新產生截圖

需要 Playwright。把 `src/*.dc.html` 的 `<script src="./support.js"></script>` 移除，加上 `x-dc{display:block}`，以各畫面在 `canvas.json` 的寬高開啟並截圖即可。
