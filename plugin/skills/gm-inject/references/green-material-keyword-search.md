---
type: Knowledge Entry
title: "綠建材關鍵字檢索"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:37:17+08:00" }
sources:
  - id: bim-gm-keyword-search
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/GM_keyword-search.md
    title: "BIM_MCP_study 綠建材關鍵字擴充檢索規範"
name: green-material-keyword-search
description: "把使用者口語的材料名稱擴充成同義詞，再到綠建材標章資料查詢，並核對證號與效期。使用者要找某種綠建材時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-22"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [green-material-properties-archicad.md, building-material-review-archicad.md]
  tags: [綠建材, 關鍵字, TABC, GBM, 同義詞]
---

# 綠建材關鍵字檢索

## 步驟

1. 問清楚用在哪裡（牆、地、天花、外牆、結構）與需要的類別：健康、高性能、再生、生態。
2. 用下表擴充關鍵字，每一個都查。
3. 到綠建材標章的官方資料查詢。使用離線快照時，先說明快照的日期，超過 30 天建議更新。
4. 列出候選：證號、產品名稱、廠商、類別、效期。
5. 過期或讀不出效期的分開列，不可混在有效清單裡。
6. 使用者選定後，再依[綠建材資料寫入與查詢](green-material-properties-archicad.md)寫到元件上。

## 關鍵字擴充

| 使用者說 | 一起查 |
|---|---|
| 牆、隔間、壁面 | 石膏磚、吸音牆板、塗材、水泥漆、矽酸鈣板、纖維水泥板 |
| 地板、地坪、鋪面 | 複合木地板、透水磚、塑木、橡膠地磚、磨石子地磚 |
| 塗料、油漆 | 水性水泥漆、乳膠漆、隔熱塗料、珪藻土塗料、木器漆 |
| 天花、吸音、隔音 | 岩棉吸音板、吸音天花板、樓板緩衝墊 |
| 混凝土、結構 | 綠混凝土、再生粒料 |
| 板材、木材 | 矽酸鈣板、石膏板、重組竹材 |
| 填縫、補修 | 環氧樹脂、填縫材 |

## 規則

- 證號、廠商、效期只能來自查詢結果，不可憑記憶填。
- 沒有查到就說沒有查到，並列出查過的關鍵字。不要拿相近產品代替。
- 本 repo 不收錄標章資料快照。
- 開啟外部網頁前先問使用者。

## 其他工具

HJPLUS 台灣建築師知識庫有[綠建材檢索與選用工具](https://github.com/h30190/HJPLUS_Taiwan_Architect_KB/tree/main/raw/建築施工與材料/綠建材)，可以在本機檢索並產生選用說明。

## 來源

改寫自 BIM_MCP_study 的同主題文件，只保留方法，Revit API 與 Revit 工具的部分已改成 Archicad 做法。原文連結在頁首的 `sources`。

## 上游方法對照

下表照上游 BIM_MCP_study `GM_keyword-search.md` 與 `GM_catalog.md` §5、§6 的原文（2026-12-31 讀取，上游提交 `031580c`）列出規則，以及本專案目前做到哪裡。本專案沒有關鍵字檢索的 MCP 工具，檢索由 AI 依本條目手動進行。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。「差異的原因」只用：軟體不同（註明是哪個概念）、刻意改（註明紀錄出處）、還沒做、原因不明；沒有差異寫「無」。這一份的差異和 Revit、Archicad 的軟體行為無關。

| 上游的規則 | 本專案現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 提到「綠建材」等詞時**不得自動開啟**展示網頁，先問使用者；使用者已明確要求開啟才直接開 | `direct`：開啟外部網頁前先問 | 無 | |
| 回覆提供展示網頁連結，說明可搜尋、過濾、高亮、匯出參數 | `unsupported`：本 repo 沒有展示網頁 | 刻意改（上方「規則」：本 repo 不收錄標章資料快照） | |
| 關鍵字對照表「牆」列：含薄塗飾材、外牆水泥漆、牆體綠混凝土、重組竹壁板 | `approximate`：寫成塗材、水泥漆，沒有牆體綠混凝土、重組竹壁板 | 原因不明 | 查牆時要自行加上這幾個詞。 |
| 「地板」列：另含「步道」觸發詞與綠混凝土地坪 | `approximate`：兩者都沒有 | 原因不明 | |
| 「塗料」列：含薄塗裝飾材、珪藻**頁岩**塗料 | `approximate`：沒有薄塗裝飾材；寫成珪藻**土**塗料 | 原因不明 | 頁岩與土是不同的詞，兩個都查。 |
| 「混凝土」列：結構、地坪、G 類綠混凝土 | `approximate`：寫成綠混凝土、再生粒料，沒有 G 類 | 原因不明 | |
| 「板材」列：矽酸鈣板、纖維水泥板、石膏磚、重組竹材 | `approximate`：矽酸鈣板、石膏板、重組竹材；沒有纖維水泥板與石膏磚 | 原因不明 | 查板材時要自行加上。 |
| 「樹脂、補修、填縫」列：環氧樹脂、建築灌注補修材 | `approximate`：沒有「樹脂」觸發詞與建築灌注補修材，另加填縫材 | 原因不明 | |
| 「天花、吸音、隔音」列 | `direct` | 無 | |
| 每一列附 TABC 真實合格案件的證號 | `unsupported`：不列任何證號 | 刻意改（上方「規則」：本 repo 不收錄標章資料快照） | 證號只能來自查詢結果。 |
| 名稱或細項包含查詢字的合格案件**全數列出**（substring match），並做同義擴充 | `approximate`：AI 依表擴充後到官方資料逐詞查詢，不保證全部列出 | 還沒做 | 回報時列出查過的詞。 |
| 網頁頂部顯示檢索筆數 | `unsupported` | 還沒做 | |
| 目錄 §2：需求對照到標章類別與 `GBMITEM` 代碼 | `approximate`：先問部位與四大類，不用代碼 | 還沒做 | |
| 目錄 §5.1：取得同意後從原網頁擷取真實資料；資料庫只透過 `GM_update` 更新，不手動零星寫入展示網頁 | `discover`：到官方資料查詢，更新沿用上游工具 | 刻意改（[green-material-properties-archicad.md](green-material-properties-archicad.md) 的「資料來源」） | |
| 本檔沒有效期分列的步驟（效期規則在上游 schema §6） | `direct`：過期或讀不出效期的分開列 | 刻意改（上方「步驟」第 5 步） | 本專案多做的部分。 |
