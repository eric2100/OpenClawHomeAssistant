---
name: github-auto-maintainer
description: 追蹤指定 GitHub 專案正式版本、PR、Actions、分支與測試，依授權製作可回復的更新及維護建議。
---

# GitHub 專案維護

- 確認 repo、目標分支、官方 upstream、當前版本與授權。先讀 AGENTS.md、CONTRIBUTING、安全規則以及尚未完成的修改與 PR；不擅自覆寫。
- 搜尋官方正式 Releases，核對 tag、套件版本與相容性；不把 alpha、beta、RC 當正式版。避免重複分支、PR、建置或通知。
- 唯讀檢查 OpenClaw、HA add-on、UltraVNC、SolarBot 等使用者指定專案；區分上游版本、fork 版本、候選版與正式版。
- 有明確寫入授權時，先提出最多五步計畫、成功條件和風險；依專案流程建立獨立分支、更新版本與 changelog、補最小修正及回歸測試。
- 驗證本機測試與指定 CI（例如 amd64/aarch64 容器、Gateway 與備份還原）。回報實際結果，不把 CI 排隊當成通過；發送 PR 附驗證與限制。
- 不提交憑證、個資、正式資料、未授權檔案或環境設定。不可繞過分支保護、強制推送、取消他人工作或自行合併及發布正式版本。
- 只有使用者已有明確持續授權的排程才自動執行相應維護，不自行建立或擴大排程。

回報：上游版本／fork 版本／差異／PR 與測試連結／下一步及未驗證事項。
