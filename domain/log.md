# Directory Update Log

## 2026-12-23
* **Update**: 數量計算與樓地板面積補上 Zone 重疊的處理。

## 2026-12-22
* **Update**: 步行距離補上重疊 Zone 與一扇門通往兩個 Zone 的處理。
* **Update**: 步行距離的門與通道只連接兩側的 Zone，不再沿外牆繞到隔壁的門。
* **Update**: 步行距離加入落地窗提示，並寫明通道是使用者的假設。
* **Update**: 依第二輪實測修正：只有區域圖層會影響關係、步行距離的通道、放圖後的視窗、表格文字圖層、前景視窗的圖層狀態。
* **Update**: 依 Archicad 28 實測修正 11 份條目：柱梁斷面、前景視窗、隱藏圖層、步行距離、圖面重疊、帷幕牆寫入路線、綠建材寫入值、牆側判斷、剖面高度、立面離牆距離。
* **Creation**: 上游 23 份可沿用的方法改寫成 15 份 Archicad 條目，並更新既有的 Excel 回寫方法。法規內容一律待核驗。
* **Update**: 目錄與查證入口加入 HJPLUS 台灣建築師知識庫的連結。
* **Creation**: 專案標準檢視（輪廓、屬性資料夾、分類樹）與區域內容清單，使用官方 JSON API。
* **Creation**: 批次寫入閘門：以 ExecuteCommands 試跑、確認、寫入與讀回。

## 2026-12-21
* **Creation**: 第三批 3f：圖層顯示控制、表格匯入為工作圖、DXF 柱梁翻模、以 Archicad 數量回寫既有 Excel。
* **Creation**: 第三批 3e：帷幕牆面板排列、立面板件陣列、避難步行距離檢討資料。
* **Creation**: 第三批 3d：綠建材資料寫入與查詢。
* **Creation**: 第三批 3c：梁頂貼齊樓板底、IFC 結構元件檢查、軸線讀取與建立。
* **Creation**: 第三批 3b：圖庫元件與屬性盤點、建築材料檢視、MEP 尺寸偏好表盤點。
* **Creation**: 第三批 3a：偵煙探測器、高牆索引、粉刷代碼治理、模型品質總檢。
* **Creation**: 第二批 2e：圖冊盤點、視圖放上圖紙、牆面開口剖面、牆厚尺寸。
* **Creation**: 第二批 2d：Zone 高度批次調整、文字批次修改與平移。
* **Creation**: 第二批 2c：外部開口檢討資料（採光與排煙）、停車位數量與尺寸檢討。
* **Creation**: 第二批 2b：以 Zone 為基礎的數量計算、輕隔間牆數量計算。
* **Creation**: 第二批 2a：碰撞檢查（Archicad）、門窗依區域統計（門檻開口）。
* **Creation**: Revit → Archicad 名詞與資料對照（改寫自 BIM_MCP_study 同名檔案）：名詞、資料歸屬、單位基準、Zone 面積適用範圍與捨入規則。
* **Update**: 全部條目改為 OKF v0.3 格式（`type`、`title`、`status: draft`、`generated`、`sources`），保留 BIM_MCP_study 的 `name`／`description`／`metadata` 欄位。
* **Creation**: 第一批六個條目：元素查詢、樓層排序、Zone 重新編號、牆內外候選、依屬性值高亮、模型一致性檢查。
