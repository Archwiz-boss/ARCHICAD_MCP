---
type: Knowledge Entry
title: "區域內容清單（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:40:10+08:00" }
sources:
  - id: official-json
    resource: https://archicadapi.graphisoft.com/archicadPythonPackage/archicad.releases.html
    title: "Graphisoft archicad 套件說明（各版官方指令）"
  - id: multiconn
    resource: https://pypi.org/project/multiconn-archicad/0.11.2/
    title: "multiconn_archicad 0.11.2 的官方指令說明"
name: zone-contents-archicad
description: "依 Archicad 官方的區域關聯，列出一個樓層每個 Zone 相關的元件並依類型計數。使用者要知道每個房間有哪些家具、燈具、門窗或牆時讀這份；Archicad 25 也能用。"
metadata:
  version: "1.2"
  created: "2026-12-22"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [opening-count-by-zone.md, zone-takeoff-archicad.md]
  tags: [區域, 房間內容, 家具數量, 燈具數量, Zone]
---

# 區域內容清單（Archicad）

## 何時用

要逐房間列出家具、燈具、設備或周圍構件的數量時使用。需要門窗兩側的房間，用[門窗依區域統計](opening-count-by-zone.md)；需要粉刷或踢腳的數量，用[以 Zone 為基礎的數量計算](zone-takeoff-archicad.md)。

## 方法

1. 指定樓層，只取原始樓層在該層的 Zone。
2. 請使用者確認要看的元件類型。沒有指定就全部列出。
3. 以官方指令取得每個 Zone 的相關元件，再查每個元件的類型並計數。
4. 分別回報每個 Zone 的數量與不重複的總數。

## 規則

- 每區的內容數量只供清點，不當計價依據（本專案主人的決定，可推翻）。
- 圍住房間的牆會同時算在兩側的 Zone，所以各 Zone 的數量不能相加。總數一律用不重複的數字。
- 查詢失敗或讀不到的 Zone 要列出來，不能當成沒有元件。

## 限制

- 「相關」由 Archicad 判定，包含房間內的元件和邊界構件。各類型的判定細節還沒有在實機核對。
- Zone 需要先更新，移動過的牆或家具才會反映。
- 只有數量，沒有面積或長度。

## 上游方法對照

上游沒有對應的方法。2026-12-31 在上游 BIM_MCP_study 提交 `031580c` 的 `domain/` 與 `.claude/skills/` 搜尋，沒有找到「逐房間列出相關元件並依類型計數」的條目。本條目依 Graphisoft 官方指令撰寫（見頁首 `sources`），所以沒有 Revit 與 Archicad 的步驟差異表。
