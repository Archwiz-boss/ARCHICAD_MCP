---
type: Knowledge Entry
title: "綠建材關鍵字檢索"
status: draft
generated: { by: claude-code/claude-opus-5-6, at: "2026-12-22T00:00:00Z" }
sources:
  - id: bim-gm-keyword-search
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/GM_keyword-search.md
    title: "BIM_MCP_study 綠建材關鍵字擴充檢索規範"
name: green-material-keyword-search
description: "把使用者口語的材料名稱擴充成同義詞，再到綠建材標章資料查詢，並核對證號與效期。使用者要找某種綠建材時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-22"
  updated: "2026-12-22"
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
