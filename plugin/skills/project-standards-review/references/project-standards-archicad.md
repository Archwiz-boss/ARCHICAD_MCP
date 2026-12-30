---
type: Knowledge Entry
title: "專案標準檢視：輪廓、屬性資料夾、分類樹（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:00:00Z" }
sources:
  - id: official-json
    resource: https://archicadapi.graphisoft.com/archicadPythonPackage/archicad.releases.html
    title: "Graphisoft archicad 套件說明（各版官方指令）"
  - id: multiconn
    resource: https://pypi.org/project/multiconn-archicad/0.11.2/
    title: "multiconn_archicad 0.11.2 的官方指令說明"
name: project-standards-archicad
description: "讀取 Archicad 專案標準的三種資料：複雜輪廓的斷面圖、屬性管理員的資料夾樹、分類系統的完整項目。使用者要檢查樣板是否整齊、看輪廓長相或查分類項目時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-22"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [library-part-inventory-archicad.md, building-material-review-archicad.md]
  tags: [輪廓, 屬性資料夾, 分類系統, 專案標準, 樣板]
---

# 專案標準檢視：輪廓、屬性資料夾、分類樹（Archicad）

## 何時用

檢查公司樣板或外來檔案的屬性是否整齊、確認輪廓長相、查某個分類項目是否存在時使用。這三種資料只有官方 JSON API 提供，Tapir 沒有對應的指令。

## 方法

1. **輪廓**：先以名稱找到唯一的輪廓，再取斷面圖。名稱有多個相符時列出候選，請使用者選。
2. **屬性資料夾**：一次看一種屬性。整理三件事：留在根目錄沒有歸類的數量、空資料夾、每個資料夾的數量。
3. **分類樹**：先列出專案有哪些分類系統，再讀指定的系統。用關鍵字或層數縮小範圍，並檢查項目 ID 有沒有重複。
4. 對照使用者提供的公司標準，列出差異。沒有標準時只陳述現況，不評斷好壞。

## 規則

- 斷面圖沒有比例，不能從圖上讀尺寸。需要尺寸時請使用者在 Archicad 的輪廓管理員查看。
- 資料夾是空的，不代表可以刪除，可能是樣板預留的位置。
- 分類項目 ID 重複時，以完整路徑說明是哪兩個。

## 限制

- 全部唯讀。移動屬性、刪除資料夾、修改分類都在 Archicad 進行，或另走[批次寫入閘門](guarded-batch-write-archicad.md)。
- 屬性資料夾需要 Archicad 27 以上，另外兩種 25 以上可用。
- 官方文件沒有寫明斷面圖的圖檔格式。工具只接受 PNG、JPEG、GIF，其他格式會回報錯誤。

## 上游方法對照

上游沒有對應的方法。這份是本專案自己寫的，來源是檔頭列的 Graphisoft 與 `multiconn_archicad` 指令說明，不是 BIM_MCP_study 的轉譯，所以沒有步驟對照表。

2026-12-31 在上游提交 `031580c` 的 `domain/` 與 `.claude/skills/` 以輪廓、屬性資料夾、分類系統等關鍵字搜尋，沒有找到同主題的方法。上游的 `view-template-comparison.md` 比對的是 Revit 視圖樣板，和這裡的三種資料不同。
