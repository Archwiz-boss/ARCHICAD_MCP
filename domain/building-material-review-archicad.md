---
type: Knowledge Entry
title: "建築材料檢視（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:00:00Z" }
sources:
  - id: bim-material
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/.claude/skills/batch-material/SKILL.md
    title: "BIM_MCP_study batch-material skill（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: building-material-review-archicad
description: "列出 Archicad 建築材料的編號、製造商、剖切材質、剖切填充、交接優先序與物理性質，並說明渲染白模在 Archicad 應改用圖形取代或 3D 樣式，而不是複製改色材料。使用者要檢視材料、做白模時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [library-part-inventory-archicad.md]
  tags: [材料, building material, surface, 白模, render]
---

# 建築材料檢視（Archicad）

## 對照

| Revit | Archicad |
|---|---|
| Material（含外觀與圖形） | 建築材料（Building Material）＋ 材質（Surface） |
| 複製材料改外觀色做白模 | 圖形取代規則或 3D 樣式，不改材料本身 |

## 為什麼不複製材料

Revit 版為了白模，會為每個類型複製一份材料再改外觀色。Archicad 的建築材料由所有使用它的元件共用，而且平面與剖面的填充也由它決定；複製後還要逐一換回元件，容易漏。Archicad 原生的圖形取代（Graphic Override）或 3D 樣式可以讓整個模型暫時顯示成白色，關掉就恢復，不動材料。

## 檢視內容

每個建築材料列出：編號、名稱、ID、製造商、剖切材質名稱、剖切填充、交接優先序、熱傳導係數、密度。可用名稱關鍵字篩選。

## 不做

- 不建立、不修改材料或材質。
- 不判斷材料是否符合綠建材；綠建材見 GM 系列條目。

## 上游方法對照

下表照上游 BIM_MCP_study `batch-material` Skill 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。名詞對照與不複製材料的理由見上方，不重複。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

「差異的原因」只用四種：軟體不同（括號內寫是哪個概念）、刻意改（寫出處）、還沒做、原因不明（查不到紀錄）。沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 目的：只讓 Enscape／V-Ray 等外部渲染看到白色；平面切割圖案、Shaded／Realistic 視圖維持原材質 | `approximate` | 刻意改（上方「為什麼不複製材料」） | **效果不相同**：本專案建議的圖形取代或 3D 樣式改的是 Archicad 畫面顯示。外部渲染器會不會跟著變白未查證。 |
| 核心設計：每個原材質各複製一份，只改複本的 Appearance，不建共用白色材質 | `unsupported` | 刻意改（上方「為什麼不複製材料」、Skill 對照盤點 3b） | 本專案不建立、不修改材料。 |
| 複合構造只改 Layer 0，內層保留 | `unsupported` | 刻意改（同上） |  |
| 前提：專案已開、Server 已連線 | `direct` | 無 |  |
| 步驟 1：查牆（排除帷幕牆）、梁、柱、樓板的類型，列類型名稱、族群、數量、目前材質 | `unsupported` | 類型清單是軟體不同（Revit 的 Type）；材料使用情形是還沒做 | `list_building_materials` 只列建築材料本身，不列哪些元件在用。 |
| 步驟 2：使用者確認類別、類型（全部或智慧模式排除未使用／玻璃／室外）、顏色（預設白 255,255,255）、複本後綴（預設 `White_MCP`） | `unsupported` | 刻意改（上方「不做」） | 上游記錄的檢討值（須核驗）。必須等使用者明確回覆才執行，是上游的寫入前提。 |
| 步驟 3：`batch_set_material`（範例色 245,245,240、後綴「護眼白_MCP」） | `unsupported` | 刻意改（上方「不做」） | 上游記錄的檢討值（須核驗）。 |
| 步驟 4：提示到 Enscape／V-Ray 檢查，平面與 3D 維持原樣，可 Ctrl+Z | `approximate` | 刻意改（上方「為什麼不複製材料」：改由使用者設定圖形取代或 3D 樣式，關掉即恢復） | 外部渲染結果要由使用者自己確認。 |
| 復原：`assign_existing_material` 把材質設回（複合構造全層都設成同一材質，不只 Layer 0） | `unsupported` | 刻意改（上方「不做」：沒有改材料，不需復原） | 上游這個復原行為會蓋掉內層材質，是上游的注意事項。 |
| 注意：已套後綴的類型跳過；原材質不受影響；帷幕牆排除另走流程 | `unsupported` | 刻意改（上方「不做」） |  |

本條目的檢視清單（編號、製造商、剖切材質、剖切填充、交接優先序、熱傳導係數、密度）是本專案加的，上游沒有這個盤點步驟。

### 本檔和程式不一致的地方

- 「檢視內容」寫剖切填充；`list_building_materials` 回的是填充的**索引值** `cut_fill_index`，不是名稱。
- 清單最多 300 筆，超過時直接截掉，回傳沒有截斷標記。材料很多的專案要用名稱關鍵字分批查。
