# ALTA Notebooks 專案開發與維護規範

1. **Skill 與工具鏈同步上雲**：
   只要修改或更新 `.agent/skills/` 或 `alta_agent/` 內的任何檔案（包含規範、Prompt、腳本或設定檔），完成後**必須一併執行 `git add`、`git commit` 與 `git push` 推送到 GitHub**（若在敏感或未預期變更情況下可先簡要說明變更內容再推送）。
2. **影音轉錄與戰情室結案鐵律**：
   執行 `alta-transcribe` 任務時，預設不加 Logo、必須確認並回報 Blogger 草稿推送狀態，且完成後預設要歸檔至 `achieve/`（過程中已給檔名如 `EPXXXX` 就直接複製並推送 GitHub；未給檔名則全部做完後再詢問，等使用者回覆 OK 後再推送）。
3. **每次更新必須同步文件與 Changelog**：
   每次修改或新增任何 Skill／工具鏈功能（不論個人版 `ALTA notebooks` 或公開版 `creator-transcribe-skill`），在 `git push` 之前**必須一併檢查並更新該 Repo 的 `README.md`（功能列表、設定範例與版本紀錄 Changelog）及 `用法備忘.md`**，不可只推程式碼卻漏掉說明文件。
