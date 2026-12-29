---
type: Knowledge Entry
title: "停車位數量與尺寸檢討（Archicad）"
status: draft
generated: { by: claude-code/claude-opus-5-5, at: "2026-12-21T00:00:00Z" }
sources:
  - id: bim-parking-review
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/parking-space-review.md
    title: "BIM_MCP_study 停車位數量檢討"
  - id: bim-parking-clearance
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/parking-clearance-check.md
    title: "BIM_MCP_study 停車位淨高檢討"
name: parking-space-check-archicad
description: "Archicad 停車位的數量分類與尺寸檢討：用圖庫元件名稱找出車位物件，依類別或屬性計數，檢查寬度與長度是否低於指定值，無障礙車位另用自己的寬度。使用者要檢討停車位數量或尺寸時讀這份。"
metadata:
  version: "1.0"
  created: "2026-12-21"
  updated: "2026-12-28"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [element-query.md, clash-detection-archicad.md]
  tags: [parking, 停車位, 無障礙車位, regulation, pending]
---

# 停車位數量與尺寸檢討（Archicad）

## 怎麼找到車位

Archicad 的車位通常是物件。本方法以圖庫元件名稱的關鍵字找出車位（預設：停車、車位、parking），名稱含「無障礙」等關鍵字的視為無障礙車位。專案用不同命名時，先和使用者確認關鍵字。

## 分類

預設分成一般與無障礙兩類。專案若有車位類別屬性（例如法定、增設、獎勵、機車），用該屬性分組。未填歸「(empty)」，讀不到或不適用歸「(unreadable)」並附警告，兩者不可合計。警告分別寫出不適用與沒讀到的數量。使用者真的輸入的文字若和這些標籤相同，會加上引號，例如 `"(empty)"`，不會併進標籤那一組。

## 尺寸

- 車位尺寸取物件的外框尺寸：短邊當寬度，長邊當長度。
- 一般車位與無障礙車位各自比對最小寬度；長度共用一個最小值。
- 上游 BIM_MCP_study 使用的檢討值是：一般 2.5 m × 5.5 m、無障礙寬 3.5 m。這些是設計檢討的輸入，須依現行法規與專案條件核驗。
- 讀不到尺寸的車位另列，不當作合格。

## 不在範圍內

- **淨高**（例如 2.1 m）：需要讀車位上方的梁、樓板與管線，本方法不檢查。可先用碰撞檢查找出車位上方的構件，再人工判讀。
- 車道寬度、迴轉半徑。

## 輸出

- 總數、各類別數量
- 低於最小尺寸的車位（含應有尺寸）、尺寸不明的車位
- 來自熱連結的車位數
- 狀態：待核驗
