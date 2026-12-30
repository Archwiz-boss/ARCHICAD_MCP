---
type: Knowledge Entry
title: "IFC 結構元件檢查（Archicad）"
status: draft
generated: { by: claude-code/claude-sonnet-5-6, at: "2026-12-31T00:00:00Z" }
sources:
  - id: bim-ifc
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/ifc-structural-sync.md
    title: "BIM_MCP_study IFC 結構同步（Revit 版）"
  - id: bim-ifc-native
    resource: https://github.com/shuotao/REVIT_MCP_study/blob/main/domain/ifc-structural-native-sync.md
    title: "BIM_MCP_study IFC 原生結構梁柱同步（Revit 版）"
  - id: tapir
    resource: https://github.com/ENZYME-APD/tapir-archicad-automation
    title: "Tapir Add-On for Archicad"
name: ifc-structural-review-archicad
description: "統計 Archicad 模型中各工具與 IFC 結構類型的對應，找出以結構 IFC 類型輸出、卻不是對應原生工具的元件（例如以物件匯入的梁），作為改建原生梁柱前的清單。使用者要檢查 IFC 匯入的結構、梁柱同步時讀這份。"
metadata:
  version: "1.1"
  created: "2026-12-21"
  updated: "2026-12-31"
  archicad_versions: [25, 26, 27, 28, 29]
  verification: offline
  related: [beam-slab-alignment-archicad.md]
  tags: [IFC, 結構, 梁, 柱, 匯入]
---

# IFC 結構元件檢查（Archicad）

## 對照

Revit 版把 IFC 匯入的結構構件重建成原生結構構架與結構柱。Archicad 匯入 IFC 時多半已轉成原生梁、柱、樓板，但對應不到的會變成物件（Object）或造型（Morph）。所以 Archicad 版先做檢查：哪些元件以結構 IFC 類型輸出，卻不是對應的原生工具。

## 方法

1. 讀取物件、造型、梁、柱、樓板、牆的 IFC 類型（`GetIFCTypeOfElements`）。
2. 依「Archicad 工具 × IFC 類型」計數，例如梁 × IfcBeam、物件 × IfcBeam。
3. 原生工具與 IFC 類型不對應的列為候選，例如物件 × IfcBeam、造型 × IfcColumn。

## 後續

重建候選元件為原生梁柱需要讀取幾何並建立新元件，屬於寫入，要另外設計預覽與確認，這一版不做。候選清單可用 `highlight_elements_by_value` 標示給使用者看。

## 上游方法對照

下表照上游 BIM_MCP_study `ifc-structural-sync.md` 的原文（2026-12-31 讀取，上游提交 `031580c`）列出每個步驟，以及本專案目前做到哪裡。同一個上游 Skill 另有 `ifc-structural-native-sync.md`，列在第二張表。做法上的差別見上方「對照」，不重複。

「本專案現況」的用語：`direct` 可直接做到；`approximate` 用近似的方式做，差異寫在說明；`discover` 要先探索模型或由使用者提供資料；`unsupported` 目前做不到。

「差異的原因」只用四種：軟體不同（括號內寫是哪個概念）、刻意改（寫出處）、還沒做、原因不明（查不到紀錄）。沒有差異寫「無」。

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| （上游沒有）先盤點哪些元件以結構 IFC 類型輸出、卻不是原生工具 | `direct` | 刻意改（上方「對照」與「後續」） | 這一步是本專案加的。 |
| §1–2 把連結或 IFC 的鋼梁轉成可編輯的原生結構構件 | `unsupported` | 還沒做 | 只列候選清單。 |
| §3.1 不信任單一 Location 屬性；不可直接取最長邊當中心線 | `unsupported` | 還沒做 | 不讀幾何。 |
| §3.2 以截面重心修正 H 型鋼的 XY 偏移 | `unsupported` | 還沒做 |  |
| §3.3 梁頂貼樓板底：射線起點放梁重心下方約 3 m，取第一個命中的樓板下表面 | `unsupported` | 還沒做 | 原生梁另有 `beam-slab-alignment-archicad.md`，做法不同。上游記錄的檢討值（須核驗）。 |
| §3.4 先算好座標再建立，不要建立後再搬 | `unsupported` | 還沒做 |  |
| §4.1 尺寸來源：IFC 參數、族群名稱、DXF 鋼構表或對照表；不可假設表格圖層名稱 | `unsupported` | 還沒做 |  |
| §4.2–4.3 類型命名 `[ALL/Floor]-編號-尺寸 cm`；同尺寸共用類型，不同尺寸加樓層標記避免覆蓋 | `unsupported` | 軟體不同（Revit 的類型 Type）；改建本身還沒做 |  |
| §5.1 寫入來源標記，重跑前掃舊構件（冪等） | `unsupported` | 還沒做 |  |
| §5.2–5.3 每 50–100 根一批；記錄錯誤 ID，單一失敗不中止整批 | `unsupported` | 還沒做 | 上游記錄的檢討值（須核驗）。 |
| §6 驗證清單（中心線、梁頂高度、不重複、尺寸一致、可追溯來源、失敗有記錄） | `unsupported` | 還沒做 | 沒有建立構件，沒有可驗證的對象。 |
| §7 常見問題：整排偏移、貼到樓板頂面、重跑產生重複梁 | `unsupported` | 還沒做 |  |

`ifc-structural-native-sync.md`（梁柱同步 SOP）的重點，本專案都還沒做，改建時不可漏：

| 上游（Revit）的步驟 | 本專案（Archicad）現況 | 差異的原因 | 說明 |
|---|---|---|---|
| 先 dry-run，再 apply，apply 後回讀；逾時先回讀、不可直接重跑 | `unsupported` | 還沒做 |  |
| 必須用原生結構梁柱，不可用 DirectShape 取代；寫入含 IfcGUID 的來源標記 | `unsupported` | 還沒做 |  |
| 梁：沿梁多點取樣（9 點）選主要覆蓋樓板，不可只取最近樓板；斜板起終點跟著斜；堆疊梁只用最上方梁貼板 | `unsupported` | 還沒做 | 上游記錄的檢討值（須核驗）。 |
| 柱：`b` 取截面短邊、`h` 取長邊，不可把全域 X/Y 當 b/h | `unsupported` | 還沒做 |  |
| 柱：RC 實心方柱不可歸為 SHS，要看實體體積比 | `unsupported` | 還沒做 |  |
| 柱頂貼樓板底：在柱平面範圍多點取樣（中心、四邊、四角），優先用樓板底面幾何；容許 5 mm、搜尋與位移上限 6000 mm | `unsupported` | 還沒做 | 上游記錄的檢討值（須核驗）。 |

### 使用候選清單前要知道

- 預設只掃物件、造型、梁、柱、樓板、牆，找 `IfcBeam`、`IfcColumn`、`IfcMember`、`IfcSlab`、`IfcFooting`、`IfcPile`、`IfcWall`。
- 「原生相符」只有梁—`IfcBeam`、柱—`IfcColumn`、樓板—`IfcSlab`、牆—`IfcWall`。所以用梁工具畫、以 `IfcMember` 輸出的斜撐也會列為候選。
- IFC 類型用完整字串比對。`IfcWallStandardCase` 這類子類型不在預設清單；`GetIFCTypeOfElements` 會不會回這種值未查證。
- 掃全專案（含熱連結），不能限定樓層；候選清單最多回 500 筆，總數見 `candidate_count`。
