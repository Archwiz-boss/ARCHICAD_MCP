---
okf_version: "0.3"
title: Archwiz Bridge 建築作業方法
description: Archicad 25–29 的建築作業 SOP、檢核步驟與 Revit→Archicad 轉譯邊界；AI 執行 Archwiz Bridge 工作流前先讀對應條目。
license: MIT
---

# 轉譯基礎

* [Revit → Archicad 名詞與資料對照](archicad-terminology-map.md) - 名詞、資料歸屬、單位基準、Zone 面積適用範圍

# 查詢與樓層

* [元素查詢（Element Query）](element-query.md) - Archicad 元素查詢三階段協議（探索 → 對齊 → 擷取）
* [樓層排序通則（Archicad Story）](floor-level-ordering.md) - Story 名稱的棟別判別、樓層記號解析與排序

# 寫入

* [寫入預覽與單次憑證（Archicad）](write-preview-archicad.md) - 專用寫入工具共用的單次預覽憑證、只收連接埠與 token、中斷回報與重複限制
* [回覆與提問的共通寫法（Archicad）](reply-style-archicad.md) - 先給建議、預設簡短、兩份預覽一次同意
* [Zone 重新編號](zone-numbering.md) - 依位置排序、dry-run 預覽、IsEditable 過濾與 read-back 兩道關卡
* [Zone 高度批次調整（Archicad）](zone-height-batch-archicad.md) - 關鍵字規則分組、頂部連結警告、預覽與讀回
* [文字批次修改與平移（Archicad）](text-batch-edit-archicad.md) - 依內容搜尋、取代或平移、自動文字不改；圖冊與工作圖逐頁指定
* [專案標準檢視（Archicad）](project-standards-archicad.md) - 輪廓斷面圖、屬性資料夾、分類系統項目
* [區域內容清單（Archicad）](zone-contents-archicad.md) - 每個 Zone 的相關元件依類型計數
* [批次寫入閘門（Archicad）](guarded-batch-write-archicad.md) - 沒有專用工具時，先試跑還原、確認後單一復原步驟寫入

# 檢核與視覺化

* [牆的內外候選判定](wall-interior-exterior-candidates.md) - 以 Zone 邊界關係判定內牆／外牆候選
* [依屬性值高亮](element-highlight-by-value.md) - 以 SI 單位分組的暫時高亮與圖例
* [模型一致性檢查（第一批）](model-consistency-archicad.md) - 門窗編號重複、Zone 面積定義不一致
* [碰撞檢查（Archicad）](clash-detection-archicad.md) - 兩組元件的碰撞配對、熱連結排除、嚴重度排序

# 法規檢討資料

* [建築法規查證入口（台灣）](building-code-lookup-tw.md) - 主題對條號、查詢來源與記錄格式
* [樓梯檢討資料（Archicad）](stair-review-archicad.md) - 先問用途、分類、量測與人工確認項目
* [走廊淨寬檢討資料（Archicad）](corridor-width-review-archicad.md) - 平行邊配對量寬度，取最窄處
* [防火時效檢討資料（Archicad）](fire-rating-review-archicad.md) - 時效屬性盤點與對照表比對
* [外牆開口距離檢討資料（Archicad）](exterior-wall-opening-distance-archicad.md) - 開口到境界線與鄰棟的距離
* [外部開口檢討資料：採光與排煙（Archicad）](exterior-openings-review-archicad.md) - 外部開口判斷、比率、高度帶，一律待核驗
* [停車位數量與尺寸檢討（Archicad）](parking-space-check-archicad.md) - 車位分類計數與最小尺寸檢查

# 面積與計算式

* [容積與樓地板面積檢討資料（Archicad）](floor-area-review-archicad.md) - 面積來源、分類彙總與對帳
* [建照求積：外框分割與編號（Archicad）](permit-area-decomposition-archicad.md) - 外框整理、切塊、編號與對帳
* [送照面積計算式（Archicad）](permit-area-formula-archicad.md) - 算式寫法、捨入與過期檢查

# 檢討與品質

* [偵煙探測器設置檢討資料（Archicad）](smoke-detector-check-archicad.md) - 逐區數量、探測面積、距邊界與出風口，一律待核驗
* [高牆索引（Archicad）](tall-partition-index-archicad.md) - 高度門檻、關鍵字篩選、排除管道與樓梯
* [粉刷材料代碼治理（Archicad）](finish-code-governance-archicad.md) - 代碼跳號、格式、批次改代碼
* [模型品質總檢（Archicad）](model-qa-archicad.md) - 出圖前快速檢查與三種詳細程度的 QA 流程

# 屬性與圖庫

* [圖庫元件與屬性盤點（Archicad）](library-part-inventory-archicad.md) - 已放置、未使用的元件與屬性，只列不刪
* [建築材料檢視（Archicad）](building-material-review-archicad.md) - 材料清單與白模的 Archicad 做法
* [MEP 尺寸偏好表盤點（Archicad）](mep-preference-tables-archicad.md) - 管線、風管、線架尺寸表

# 機電與開孔

* [機電空間需求矩陣（Archicad）](mep-space-demand-matrix-archicad.md) - 前期需求、容量、機房空間與狀態記錄
* [套管分類：穿梁、穿牆、穿板（Archicad）](sleeve-classification-archicad.md) - 判斷套管穿過梁、牆或樓板
* [穿梁套管檢討（Archicad）](beam-penetration-review-archicad.md) - RC 梁開孔檢查值，鋼梁與 SRC 交結構確認

# 結構與對位

* [結構圖與模型逐層比對（Archicad）](structural-dxf-compare-archicad.md) - 新版結構圖與模型的差異報表
* [梁頂對齊結構樓板（Archicad）](beam-slab-alignment-archicad.md) - 樓板貼著梁邊或蓋過梁、認結構樓板、校準後批次
* [IFC 結構元件檢查（Archicad）](ifc-structural-review-archicad.md) - 工具與 IFC 類型對應、非原生候選
* [軸線讀取與建立（Archicad）](grid-setout-archicad.md) - 依跨距建立正交軸網

# 綠建材

* [綠建材關鍵字檢索](green-material-keyword-search.md) - 同義詞擴充、證號與效期核對
* [綠建材資料寫入與查詢（Archicad）](green-material-properties-archicad.md) - 64 欄屬性、效期判定、過期需核准

# 幾何與路徑

* [帷幕牆面板排列（Archicad）](curtain-wall-pattern-archicad.md) - 面板網格、重複樣式、讀回
* [立面板件陣列（Archicad）](facade-panels-archicad.md) - 造型方塊陣列與深度節奏
* [避難步行距離檢討資料（Archicad）](walking-distance-archicad.md) - 網格最短路徑、最不利點、到兩座樓梯的重複步行距離，一律待核驗
* [高度比與面前道路檢討資料（Archicad）](height-ratio-archicad.md) - 面前道路分區、3.6 斜線、道路陰影面積、1.5 規定與檢討圖，只供建築師判斷

# 顯示、表格與翻模

* [圖層顯示控制（Archicad）](layer-visibility-archicad.md) - 以關鍵字隱藏或顯示圖層
* [表格匯入為工作圖（Archicad）](table-worksheet-archicad.md) - 表格畫進新工作圖
* [DXF 柱梁翻模（Archicad）](dxf-column-beam-import-archicad.md) - 本機讀 DXF、對位、分批建柱梁
* [以 Archicad 數量回寫既有 Excel（方法）](excel-workbook-update-archicad.md) - 活頁簿端方法沿用上游

# 圖紙與出圖

* [圖說 PDF 新舊版比對（Archicad）](pdf-drawing-diff-archicad.md) - 配對圖紙、排除假差異、列出改變
* [圖冊盤點與圖號檢查（Archicad）](layout-book-archicad.md) - 子集、圖紙、母圖，重複與缺漏圖號，視圖清單
* [視圖放上圖紙與排列（Archicad）](drawing-placement-archicad.md) - 格狀排列、預覽、讀回與重疊檢查
* [牆面開口剖面批次建立（Archicad）](wall-section-batch-archicad.md) - 平行或垂直剖面、命名衝突、專案對應表核對
* [牆厚尺寸批次標註（Archicad）](wall-thickness-dimension-archicad.md) - 關聯式牆厚尺寸、先單牆試做
* [房間淨寬、淨深標註（Archicad）](room-clear-dimension-archicad.md) - 完成面或結構面每次先問，標到最先碰到的牆面或柱面

# 算量

* [以 Zone 為基礎的數量計算](zone-takeoff-archicad.md) - 踢腳、內牆粉刷、室內施工架，逐區來源與算式
* [輕隔間牆數量計算（Archicad）](partition-takeoff-archicad.md) - 依屬性挑牆、宿主開口扣除、分組合計
* [門窗依區域統計（門檻開口）](opening-count-by-zone.md) - 依兩側 Zone 統計門窗，排除規則與分組

# 文件方法

* [方法流程圖與健檢](workflow-diagram.md) - Mermaid 流程圖與六項流程檢查
