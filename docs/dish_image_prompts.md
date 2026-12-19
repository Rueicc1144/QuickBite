# 示範餐點寫實圖片：AI 生圖提示詞

給 30 道**虛構示範餐點**（MD01–MD30）產生寫實風格的示意照片。畫面上一律標「示意圖」，不當作店家實拍。

## 使用方式

1. 把下方「共同風格」整段貼上，接著貼該道餐點的「提示詞」，一起送進 AI 生圖工具（ChatGPT、Gemini、Midjourney 等）。
2. 產生後，**對照「畫面不能出現」那一欄檢查**：AI 常會自己加芝麻、蛋、起司、麵包丁。畫面出現標示「不含」的食材，會誤導過敏的使用者，一定要重生。
3. 存成 `assets/dishes/<檔名>`（例如 `assets/dishes/MD01.jpg`），格式可用 `.jpg`、`.png`、`.webp`，建議 1600×1200（4:3）、單張 500 KB 以內。
4. 重新整理網頁就會自動換成照片；還沒放照片的餐點會繼續用插畫。
5. 使用前請確認生圖工具的使用條款允許這樣的用途（本專案為課程作業）。

> 為什麼要對照過敏原：餐點詳情頁會寫「甲殼類 ✓ 不含」。如果圖片上卻有蝦，使用者會不知道該信哪一個。圖片內容必須跟 `data/demo_dishes.csv` 的標註一致；標「未確認」的食材也不要特意畫出來。

## 共同風格（每次都貼）

```
Photorealistic food photography, overhead top-down shot (90 degrees), a single-serving healthy lunch from a small Taiwanese meal-prep shop, placed in the center on a light natural oak wooden table, soft natural daylight from the upper left, gentle soft shadows, fresh and appetizing, realistic portion size for one office worker, sharp focus, true-to-life colors, 4:3 aspect ratio.
No text, no logo, no labels, no watermark, no brand packaging, no people, no hands, no cutlery covering the food, not an illustration, not a 3D render.
```

容器統一用這四種（提示詞裡已寫好）：
- **碗**：round white ceramic bowl
- **餐盤**：round white ceramic plate
- **便當盒**：matte black rectangular takeaway bento box with compartments
- **紙盒**：rectangular kraft paper takeaway box

## 各道餐點

| 檔名 | 餐點 | 提示詞（接在共同風格後面） | 畫面不能出現 |
|---|---|---|---|
| MD01.jpg | 蒜香舒肥雞胸藜麥碗 | In a round white ceramic bowl: a bed of fluffy tricolor quinoa, fanned slices of tender sous-vide chicken breast with a light garlic glaze, steamed broccoli florets, sweet corn kernels and halved cherry tomatoes, each ingredient in its own section. | 芝麻、蛋、起司、堅果、蝦 |
| MD02.jpg | 檸香烤鮭魚溫沙拉 | On a round white ceramic plate: a roasted salmon fillet with lightly crisp edges on a warm salad of mixed baby greens, halved cherry tomatoes and a fresh lemon wedge. | 蝦、蛋、起司、麵包丁、堅果、芝麻 |
| MD03.jpg | 豆腐雞絲蔬菜盒 | In a matte black rectangular takeaway bento box with three compartments: a large section of mixed green leaf salad, a section of pan-seared firm tofu cubes, and a section of shredded poached chicken with julienned carrot, sprinkled with white sesame seeds. | 蝦、魚、起司、堅果 |
| MD04.jpg | 鮮蝦酪梨藜麥碗 | In a round white ceramic bowl: a bed of tricolor quinoa topped with plump cooked shrimp, sliced ripe avocado and sweet corn kernels, arranged in neat sections. | 蛋、芝麻、起司、堅果 |
| MD05.jpg | 日式燒肉丼 | In a round white ceramic bowl: Japanese-style yakiniku donburi, steamed white rice topped with glossy grilled sliced beef and sautéed onion, garnished with chopped green onion. | 蛋（含溫泉蛋）、芝麻、蝦（此道多項過敏原未確認，不要加任何額外配料） |
| MD06.jpg | 炙燒和牛溫沙拉 | On a round white ceramic plate: seared wagyu beef slices with a pink center on a warm salad of mixed greens, halved cherry tomatoes and thinly sliced red onion. | 起司、麵包丁、堅果、芝麻、蛋 |
| MD07.jpg | 招牌滷肉飯便當 | In a matte black rectangular takeaway bento box: Taiwanese braised minced pork (lu rou) spooned over steamed white rice in the large compartment, blanched bok choy and pickled yellow radish slices in the side compartments. | **滷蛋或任何蛋**、芝麻、蝦 |
| MD08.jpg | 地中海雞肉沙拉 | On a round white ceramic plate: Mediterranean salad with grilled chicken breast slices, mixed greens, halved cherry tomatoes, black olives, crumbled feta cheese and a few toasted almonds. | 麵包丁、皮塔餅、蛋、蝦 |
| MD09.jpg | 藜麥鮭魚飯糰盒 | In a rectangular kraft paper takeaway box: two triangle onigiri rice balls made with quinoa and rice, each wrapped with a strip of nori, filled and topped with flaked cooked salmon, with a small side of shelled edamame and a sprinkle of sesame seeds. | 蛋、蝦、起司 |
| MD10.jpg | 炙烤雞腿糙米餐盒 | In a matte black rectangular takeaway bento box: brown rice in the large compartment, a char-grilled boneless chicken thigh with a soy glaze sprinkled with sesame seeds, steamed broccoli and carrot slices in the side compartments. | 蛋、蝦、起司 |
| MD11.jpg | 香煎鯛魚藜麥盒 | In a matte black rectangular takeaway bento box: tricolor quinoa in the large compartment, a pan-seared sea bream fillet with golden crispy skin, steamed broccoli and a lemon wedge in the side compartments. | 蛋、芝麻、蝦 |
| MD12.jpg | 鮮蝦蛋白沙拉 | On a round white ceramic plate: a fresh salad of mixed greens topped with cooked shrimp, sliced hard-boiled egg and halved cherry tomatoes. | 起司、麵包丁、堅果、芝麻 |
| MD13.jpg | 牛肉蔬菜溫碗 | In a round white ceramic bowl: steamed white rice topped with stir-fried sliced beef, broccoli florets and carrot slices in a light savory sauce. | 芝麻、蛋 |
| MD14.jpg | 舒肥雞胸地瓜餐 | In a matte black rectangular takeaway bento box: roasted sweet potato chunks in the large compartment, sliced sous-vide chicken breast, steamed broccoli and sweet corn in the side compartments. No sauce. | 芝麻、蛋、蝦、起司、堅果（此道 8 項都標「不含」，只放上面列的食材） |
| MD15.jpg | 椒麻雞胸飯 | In a round white ceramic bowl: steamed white rice with sliced chicken breast drizzled with a spicy Sichuan peppercorn chili sauce, finely shredded cabbage, sliced red chili, cilantro and a sprinkle of sesame seeds. | 蛋、蝦、起司 |
| MD16.jpg | 蒜香豬里肌餐盒 | In a matte black rectangular takeaway bento box: steamed white rice in the large compartment, pan-fried pork loin slices with golden garlic bits, stir-fried cabbage and carrot in the side compartments. | 芝麻、蝦、蛋（此道甲殼類、麩質、芝麻未確認，不要加額外配料） |
| MD17.jpg | 高蛋白雙倍雞胸餐 | In a matte black rectangular takeaway bento box: steamed white rice in one compartment, a generous double portion of sliced grilled chicken breast, and steamed broccoli. | 芝麻、蛋、蝦 |
| MD18.jpg | 鹽烤鯖魚便當 | In a matte black rectangular takeaway bento box: steamed white rice in the large compartment, a salt-grilled mackerel fillet with charred crispy skin, blanched leafy greens and a lemon wedge in the side compartments. | **玉子燒或任何蛋**、芝麻、蝦 |
| MD19.jpg | 滷雞腿便當 | In a matte black rectangular takeaway bento box: steamed white rice in the large compartment, a glossy soy-braised chicken drumstick, half a soy-braised egg and blanched greens in the side compartments. | 芝麻、蝦、起司 |
| MD20.jpg | 和風豆腐蔬食便當 | In a matte black rectangular takeaway bento box: steamed white rice in the large compartment, pan-seared tofu slices with a Japanese-style glaze, sautéed shiitake mushrooms and shelled edamame, sprinkled with sesame seeds. Vegetarian, no meat. | 肉、蛋、魚、蝦 |
| MD21.jpg | 蝦仁炒飯 | On a round white ceramic plate: Chinese shrimp fried rice with scrambled egg, plump peeled shrimp, green peas and chopped green onion. | 芝麻、起司、堅果 |
| MD22.jpg | 番茄燉牛肉便當 | In a matte black rectangular takeaway bento box: steamed white rice in the large compartment, tomato-braised beef chunks with carrot in a rich red sauce, and blanched greens in the side compartment. | 蛋、芝麻、蝦、起司 |
| MD23.jpg | 酪梨雞肉凱薩沙拉 | On a round white ceramic plate: Caesar salad with chopped romaine lettuce, grilled chicken breast slices, sliced avocado, golden croutons and parmesan shavings, with creamy Caesar dressing. | **鯷魚**、蝦、堅果 |
| MD24.jpg | 堅果烤蔬菜沙拉 | On a round white ceramic plate: a salad of mixed greens with roasted pumpkin, zucchini and red bell pepper, scattered with mixed toasted nuts and a light sesame dressing. Vegetarian. | 起司、蛋、肉、魚、蝦 |
| MD25.jpg | 煙燻鮭魚優格沙拉 | On a round white ceramic plate: mixed greens topped with smoked salmon slices, a dollop of plain yogurt dressing, halved cherry tomatoes and fresh dill. | 蛋、麵包丁、堅果、蝦 |
| MD26.jpg | 鷹嘴豆能量碗 | In a round white ceramic bowl: a vegan power bowl with quinoa, roasted chickpeas, shredded carrot and leafy greens, drizzled with tahini sauce. | 蛋、起司、肉、魚、蝦 |
| MD27.jpg | 蟹肉蘆筍輕食盒 | In a matte black rectangular takeaway bento box: steamed white rice in the large compartment, flaked real crab meat and blanched green asparagus spears in the side compartments. Real crab meat, not imitation crab sticks. | **蟹肉棒（含魚漿）**、蛋、芝麻 |
| MD28.jpg | 蔥油雞腿排餐盒 | In a matte black rectangular takeaway bento box: steamed white rice in the large compartment, a pan-fried boneless chicken thigh topped with ginger-scallion oil, stir-fried cabbage in the side compartment. | 芝麻、蛋、蝦 |
| MD29.jpg | 清蒸魚片糙米盒 | In a matte black rectangular takeaway bento box: brown rice in the large compartment, steamed white fish fillet topped with fine ginger and scallion strips in a clear light broth (no soy sauce), blanched greens in the side compartment. | **醬油**、芝麻、蛋、蝦 |
| MD30.jpg | 時蔬鮮菇燉飯 | On a round white ceramic plate: creamy vegetable risotto with sautéed mixed mushrooms, green peas and chopped parsley, finished with a little grated parmesan. | 蛋、蝦、肉、堅果 |

## 檢查清單

- [ ] 畫面沒有出現「畫面不能出現」欄位的任何食材
- [ ] 沒有文字、商標、浮水印、人手
- [ ] 容器與上面四種一致，30 張放在一起風格統一
- [ ] 檔名是 `MDxx.jpg`（或 `.png`、`.webp`），放在 `assets/dishes/`
- [ ] 菜色與 `data/demo_dishes.csv` 的品名、營養（份量感）大致相符
