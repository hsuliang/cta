---
name: alta-transcribe
description: ㄚ亮笑長個人影音轉錄與全媒體創作 Agent。當使用者丟入本機影音檔（mp4/mov/mp3/m4a/wav）、YouTube 網址，或現成 SRT/TXT 字幕文稿，並要求轉錄、產出字幕或全媒體創作戰情室時觸發。
---

# ALTA 個人轉錄與全媒體創作 Agent

## 功能概述
在 Apple Silicon (M4 Pro) 本機透過 `mlx-whisper`（預設 `large-v3`）進行高精度語音辨識與字幕清洗，再透過雙引擎 Gemini API（預設校對 `gemini-3.5-flash-lite`、創作 `gemini-4-hydrogen`）執行兩段式全媒體創作，最終輸出黃金三檔至：
`/Users/aliang/Documents/阿亮的文件/B個人/ALTA轉錄成果/{作品名稱}/`

1. `{作品名稱}.srt`（鎖定時間碼的 AI 校對字幕）
2. `{作品名稱}.txt`（保留原敘述脈絡、自然分段附小標的全本順稿）
3. `{作品名稱}_全媒體創作戰情室.html`（含 9 組爆款標題、YT 簡介與時間軸、Blog 專欄、FB/IG/LINE 貼文、4 大視覺生圖提示詞，附一鍵複製按鈕）

## 執行流程（預設兩段式定調）

1. **檢查執行環境與 API Key**：
   - 確認 `/Users/aliang/Github/ALTA notebooks/alta_agent/.venv/bin/python` 存在。
   - 確認 `GEMINI_API_KEY` 已設定於環境變數或 `/Users/aliang/Github/ALTA notebooks/alta_agent/.env`。若未設定，提醒使用者填入 `alta_agent/.env`。

2. **解析使用者輸入與參數**：
   - **輸入來源（`source`）**：本機音訊/影片路徑、YouTube 網址，或 `.srt`/`.vtt`/`.txt`/`.md` 路徑。
   - **待處理收件匣**：若使用者說「處理待處理資料夾／收件匣的檔案」或只提檔名，自動檢查 `/Users/aliang/Github/ALTA notebooks/00_待處理素材`（以及 `/Users/aliang/Documents/阿亮的文件/B個人/ALTA轉錄成果/00_待處理素材`）內的檔案。
   - **對照使用者的特別交代**（若沒提則用 `config.json` 預設值）：
     - 模型與頻率：`--proofread-model`、`--creative-model`、`--api-interval`、`--model`（Whisper 模型）
     - 模組開關：`--only-srt`、`--no-proofread`、`--no-smart-punct`、`--keep-fillers`、`--no-titles`、`--no-blog`、`--no-social`、`--no-visual`
     - Blog 與 CTA：`--series`（預設依逐字稿內容智慧判斷噗噗聊聊/T++/居久屋/自訂）、`--cta`、`--yt-url`、`--pov`（第一人稱/第三人稱）、`--length`（約 1500/1200/800 字）、`--h2-style`（雙段式/疑問句/Emoji）、`--no-summary-table`
     - 社群與視覺：`--hook-style`、`--speaker-ref`（主角 ChatGPT 參考圖 `@代號`，如 `@A-liang`；無照片填 `無`）、`--mascot-ref`（配角吉祥物，預設 `@BO`）、`--logo-ref`（預設噗噗聊聊 `@logo-1`、居久屋 `@logo-2`）、`--character`、`--no-logo`、`--visual-style`
     - 專有名詞：`--terms "詞1,詞2"`

3. **執行第一階段（`--stage 1`）**：
   - 若使用者未要求「全自動一次跑完」且未提前指定 `--title` 或 `--only-srt`，**預設執行 `--stage 1`**：
   ```bash
   "/Users/aliang/Github/ALTA notebooks/alta_agent/.venv/bin/python" -u \
     "/Users/aliang/Github/ALTA notebooks/alta_agent/run.py" "<source>" --stage 1 [參數]
   ```
   - 完成後，將 `STAGE1_TITLES_JSON` 中的 **9 組爆款標題** 清楚列出給使用者挑選（同時附上已產出的 `.srt` 與 `.txt` 連結），請使用者回覆編號（1~9）或微調後的標題文字。
   - **參考相片防呆詢問**：若使用者在送出時**沒有提供 `--speaker-ref`**（本集主角在 ChatGPT 的 `@代號`），請在列出 9 組標題時**一併詢問**：
     > 「另外請問這集的主角（講師／來賓）在 ChatGPT 的參考相片 `@代號` 是什麼？（例如 `@A-liang` 或來賓代號；若無照片請回『無照片』，配角將固定搭配 `@BO` 啵亮！）」

4. **執行第二階段（`--stage 2`）**：
   - 使用者選好標題（並回覆主角參考相片代號）後，執行 `--stage 2` 完成 YT 簡介、Blog 專欄（含智慧判斷 CTA）、社群貼文、視覺提示詞與戰情室 HTML：
   ```bash
   "/Users/aliang/Github/ALTA notebooks/alta_agent/.venv/bin/python" -u \
     "/Users/aliang/Github/ALTA notebooks/alta_agent/run.py" "<out_dir>" --stage 2 --title "<使用者定案標題>" --speaker-ref "<@代號或無>" [相同覆寫參數]
   ```
   - 讀取 `SUMMARY_JSON`，回報作品名稱、定案標題、智慧判斷系列與黃金三檔的 `file://` 連結。
   - **同步放入專案 `achieve/`**：將產出的 `_全媒體創作戰情室.html` 複製一份到 `/Users/aliang/Github/ALTA notebooks/achieve/`（例如依集數命名為 `EP189.html` 或 `{作品名稱}.html`），方便後續推上 GitHub 由 `update-achieve.yml` 更新戰情室目錄。

## 客製化與微調位置
- 流程預設參數：[config.json](file:///Users/aliang/Github/ALTA%20notebooks/alta_agent/config.json)
- 專有名詞與錯字替換字典：[dictionary.json](file:///Users/aliang/Github/ALTA%20notebooks/alta_agent/prompts/dictionary.json)
- 三大系列 CTA：[series_cta.json](file:///Users/aliang/Github/ALTA%20notebooks/alta_agent/prompts/series_cta.json)
- 各模組 AI Prompt：[prompts/](file:///Users/aliang/Github/ALTA%20notebooks/alta_agent/prompts)
