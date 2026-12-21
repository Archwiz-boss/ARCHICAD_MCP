# Domain 目錄

建築作業的方法正本：SOP、法規、算式、檢核步驟。AI 執行工作流前必須先讀對應的 domain 檔；skill 與 domain 衝突時以 domain 為準。

## Frontmatter（每個 domain 檔必填）

```yaml
---
name: <kebab-case，與檔名相同>
description: "<一句話：何時讀這份檔>"
metadata:
  version: "1.0"
  created: "YYYY-MM-DD"
  updated: "YYYY-MM-DD"
  archicad_versions: [25, 26, 27, 28, 29]   # 方法適用的版本
  verification: offline                      # offline | live-windows | live-macos | live-both
  related: []
  tags: []
---
```

與 BIM_MCP_study 的 `domain/frontmatter-standard.md` 相容，多出 `archicad_versions` 與 `verification` 兩欄，送回上游時可保留。

## 目錄

| 檔案 | 用途 | 驗證 |
|---|---|---|
| [element-query.md](element-query.md) | 元素查詢三階段 | offline |
| [floor-level-ordering.md](floor-level-ordering.md) | Story 名稱解析與排序 | offline |
| [zone-numbering.md](zone-numbering.md) | Zone 重新編號（含寫入兩道關卡） | offline |
| [wall-interior-exterior-candidates.md](wall-interior-exterior-candidates.md) | 牆內外候選 | offline |
| [element-highlight-by-value.md](element-highlight-by-value.md) | 依屬性值暫時高亮 | offline |
| [model-consistency-archicad.md](model-consistency-archicad.md) | 門窗編號重複、Zone 面積定義 | offline |
