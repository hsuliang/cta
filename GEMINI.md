# ALTA Notebooks 專案開發與維護規範

1. **Skill 與工具鏈同步上雲**：
   只要修改或更新 `.agent/skills/` 或 `alta_agent/` 內的任何檔案（包含規範、Prompt、腳本或設定檔），完成後**必須一併執行 `git add`、`git commit` 與 `git push` 推送到 GitHub**（若在敏感或未預期變更情況下可先簡要說明變更內容再推送）。
2. **影音轉錄與戰情室結案鐵律**：
   執行 `alta-transcribe` 任務時，預設不加 Logo、必須確認並回報 Blogger 草稿推送狀態，且完成後預設要歸檔至 `achieve/`（過程中已給檔名如 `EPXXXX` 就直接複製並推送 GitHub；未給檔名則全部做完後再詢問，等使用者回覆 OK 後再推送）。
