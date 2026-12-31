---
type: Knowledge Entry
title: "回覆與提問的共通寫法（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:00:00Z" }
sources:
  - id: owner-decision
    resource: https://github.com/Archwiz-boss/ARCHICAD_MCP/pull/64
    title: "本專案主人 2026-12-31 的決定（上游沒有這份）"
name: reply-style-archicad
description: "Archicad 工作流共通的回覆與提問寫法：先給建議、缺的一次問完、預設簡短、寫入預覽的簡短版、兩份預覽一次同意。使用任一 Archicad 工作流回覆或提問前讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-31"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [write-preview-archicad.md]
  tags: [回覆, 提問, 預覽, 同意]
---

# 回覆與提問的共通寫法（Archicad）

本專案主人 2026-12-31 的決定，上游沒有這份。AI 是輔助繪圖，提問和回覆只留決定需要的量。寫入安全、各 Domain 的方法與工具規定優先於本檔。

## 先給判斷與建議

先講判斷和建議，使用者可以回「照建議做」。本案已定的（專案、樓層、判定方式、係數）直接沿用，範圍改變、資料衝突或依據不足才再問。缺的項目一次問完。範圍已知的唯讀工作直接做，講明採用的讀法。

## 預設簡短

明細在使用者說「看明細」時才全列。簡短版仍要說明略過、讀不到、沒檢查、只算到部分和待核驗的項目。

## 寫入預覽

列出位置、數量、會蓋掉的舊資料（舊 → 新，相同的可合併，不可漏）、例外，再請使用者同意。「照建議做」只能確認使用者已經看到的預覽。刪除一律列完整清單並明確核准；過期標章另外核准。

有 `teamwork_warning` 時，用一句話轉告使用者。

## 兩份預覽一次同意

要寫兩種東西時（例如建柱和建梁），兩份預覽都給使用者看過後，可以一次同意。每份各有自己的預覽和憑證，逐份套用；任一份憑證被拒絕、內容改變或前一份套用沒成功，就停下，重新預覽並重新取得同意。
