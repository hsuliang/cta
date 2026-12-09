---
name: alta-transcribe
description: ㄚ亮笑長個人影音轉錄與全媒體創作 Agent。當使用者丟入本機影音檔（mp4/mov/mp3/m4a/wav）、YouTube 網址，或現成 SRT/TXT 字幕文稿，並要求轉錄、產出字幕或全媒體創作戰情室時觸發。
---

# ALTA 個人轉錄與全媒體創作 Agent

## 功能概述
在 Apple Silicon (M4 Pro) 本機透過 `mlx-whisper`（預設 `large-v3`）進行高精度語音辨識與字幕清洗，並支援**雙軌創作模式**與 **Google Blogger 草稿自動推送**，最終輸出黃金三檔至：
`/Users/aliang/Documents/阿亮的文件/B個人/ALTA轉錄成果/{作品名稱}/`

1. `{作品名稱}.srt`（鎖定時間碼的 AI 校對字幕）
2. `{作品名稱}.txt`（保留原敘述脈絡、自然分段附小標的全本順稿）
3. `{作品名稱}_全媒體創作戰情室.html`（含 9 組爆款標題、YT 簡介與時間軸、Blog 專欄、FB/IG/LINE 貼文、分張獨立複製的 9 張視覺生圖提示詞等）

---

## 雙軌創作模式切換

* **軌道 2（預設 — `用 AGY 創作` / 本機轉錄 ＋ AGY 全接手）**：
  預設一律走軌道 2！執行 `run.py --stage 1 --no-proofread --no-titles` 僅以本機 `mlx-whisper` ＋ 規則清洗完成語音辨識與時間碼鎖定（**完全不呼叫任何外部 Gemini API**，不消耗額度也不會因外部限流逾時卡住）。後續的**字幕錯字/專有名詞校對、自然分段順稿（含小標）、9 組標題與所有全媒體創作**，一律由 **AGY 對話中的 Agent 親自接手完成**（校對字幕時以腳本回寫 `.srt` 與 `stage1_state.json`，確保毫秒級時間碼 100% 不跑位），最後透過 `run.py --stage assemble` 自動打包戰情室並推送 Blogger 草稿。
* **軌道 1（指定時才使用 — Gemini API 兩段式）**：
  僅當使用者明確要求「用軌道 1」或「用 Gemini API 創作」時，才由 `run.py` 呼叫 `gemini-4-hydrogen` API 完成標題與創作。

---

## 執行流程

1. **檢查執行環境與金鑰**：
   - 確認 `/Users/aliang/Github/ALTA notebooks/alta_agent/.venv/bin/python` 存在。
   - 確認 `GEMINI_API_KEY` 已設定於環境變數或 `alta_agent/.env`。

2. **解析使用者輸入與參數**：
   - **輸入來源（`source`）**：本機音訊/影片路徑、YouTube 網址，或 `.srt`/`.vtt`/`.txt`/`.md` 路徑。
   - **待處理收件匣**：若使用者說「處理待處理資料夾／收件匣的檔案」或只提檔名，自動檢查 `/Users/aliang/Github/ALTA notebooks/00_待處理素材`（以及 `/Users/aliang/Documents/阿亮的文件/B個人/ALTA轉錄成果/00_待處理素材`）。
   - **參數對照**：
     - 模型與頻率：`--proofread-model`、`--creative-model`、`--api-interval`、`--model`
     - 模組開關：`--only-srt`、`--no-proofread`、`--no-smart-punct`、`--keep-fillers`、`--no-titles`、`--no-blog`、`--no-social`、`--no-visual`
     - Blog 與 Blogger：`--series`、`--cta`、`--yt-url`、`--pov`、`--length`、`--h2-style`、`--no-summary-table`、`--no-blogger`、`--blogger-publish`
     - 社群與視覺：`--hook-style`、`--speaker-ref`（主角 `@代號` 或 `無`）、`--mascot-ref`（預設 `@BO`）、`--logo-ref`（預設不加 Logo；僅使用者明確指定時才加入，如 `@logo-1`、`@logo-2`）、`--no-logo`、`--visual-style`
     - 專有名詞：`--terms "詞1,詞2"`

3. **執行第一階段**：
   - **軌道 1（預設）**：執行 `run.py "<source>" --stage 1 [參數]`，完成後列出 `STAGE1_TITLES_JSON` 的 9 組標題。
   - **軌道 2（`用 AGY 創作`）**：執行 `run.py "<source>" --stage 1 --no-proofread --no-titles [參數]` 取得純本機轉錄之 `.srt` 與 `_meta/stage1_state.json`；完成後由 **AGY Agent 親自讀取並校對字幕錯別字／專有名詞**（以腳本回寫 `.srt` 與 `stage1_state.json`，不更動時間碼）、**產出自然分段附小標的 `{作品名稱}.txt` 順稿**，並嚴格依 [titles.txt](file:///Users/aliang/Github/ALTA%20notebooks/alta_agent/prompts/titles.txt) 規範產出 9 組精簡去人名標題。
   - **參考相片與 YT 網址防呆詢問**：列出 9 組標題時，若使用者尚未提供以下兩項，請**一併詢問**：
     1. **主角參考相片 `@代號`**：「這集主角（講師／來賓）在 ChatGPT 的參考相片 `@代號` 是什麼？（例如 `@A-liang` 或來賓代號；若無照片請回『無照片』或指定 `image1`，配角固定為 `@BO` 啵亮）」
     2. **嵌入 Blog 的 YouTube 網址**：「是否有 **YouTube 影片網址** 要嵌入 Blog 文章頂部？（若沒有或尚未上傳請回『無』）」

4. **執行第二階段與交付**：
   - **軌道 1**：執行 `run.py "<out_dir>" --stage 2 --title "<定案標題>" --speaker-ref "<@代號或無>" [--yt-url "<YT網址>"] [相同覆寫參數]`。
   - **軌道 2（`用 AGY 創作`）**：
     1. Agent 親自讀取 `{作品名稱}.txt`、`_meta/stage1_state.json` 的帶時間碼字幕，以及 `alta_agent/prompts/` 下的 `yt_desc.txt`、`blog.txt`、`social.txt`、`visual.txt`、`series_cta.json`（**嚴禁憑記憶跳過規格**）。
     2. **分步品質規範（與軌道 1 同等深度，由 `run_assemble` 程式強制驗證）**：
        - **Blog（依 `blog.txt`，含 SEO + GEO 強化）**：長度須達 **2,500–3,500 字**（保留講者實戰案例、細節與步驟），含開頭「📌 本集 30 秒精華導讀」卡片（有真實時間碼時**必含 `<b>⏱️ 影片時間軸快速跳轉</b>` 章節清單**；若有提供 YT 網址，系統組裝時會自動升級為可點擊的 YouTube 時間碼超連結）、4～6 個 `<h2>` 與 `<hr>`（每個 `<h2>` 首段採 **GEO 答案前置＋明確主詞**）、短段落 `<p style="color:#263238; ...">`、**2 處**齊左不斜體 `<blockquote>`、步驟 `<ul>`、文末「重點回顧表格」`<table>`、**文末「❓ 常見問題（FAQ）」3～5 題**（`<h3>`＋`<p>`），以及完整 `seo_data`（`seo_title`、`meta_description`、`tldr_summary`、`slug`、`labels`、`core_keywords`、`long_tail_keywords`、`faq_items`；程式會自動組裝 Schema.org `Article`＋`FAQPage` JSON-LD 並內嵌至 Blog HTML 尾端）。
        - **YT 簡介（依 `yt_desc.txt`）**：須完整包含 `【📌 本集精華簡介】`、`【✨ 本集三大核心重點】`、`【⏱️ 時間軸章節快速跳轉】`、`【🗂️ 各章節重點導覽】` 4 大純文字區塊；**YT 相關產出（含 YT 簡介與 YT 封面）預設一律不加節目分類與集數（例如不加 `噗噗聊聊 EPXXX`、`居久屋 EPXXX` 等）**。
        - **社群與視覺（依 `social.txt` / `visual.txt`）**：須完整使用 `[FB_POST_START]`、`[IG_POST_START]`、`[LINE_POST_START]`，以及 `[CAROUSEL_1_START]..[CAROUSEL_4_END]`、`[REELS_1_START]..[REELS_5_END]`、`[REELS_CAPTION_START]`、`[INFOGRAPHIC_ZH_START]`、`[INFOGRAPHIC_EN_START]`、`[YT_THUMB_START]` 拆卡標籤，確保每張卡片都有獨立複製鈕；**所有生圖提示詞預設一律不加 Logo（不含 `@logo-1` / `@logo-2` / 任何浮水印，除非使用者明確指定）**；**所有視覺圖卡與 YT 封面主角一律是該集「講師／來賓」（未指定 `@代號` 時寫 `image1`＋該來賓身分特徵，不可誤寫成主持人），`@BO` 固定為在旁陪伴或協助的配角**；`REELS_1`～`REELS_5` 引號內的圖面文字須精簡（第1張 8–15字、第2張 18–25字、第3–4張 25–35字、第5張 12–20字，且第5張必含邀請看留言的 CTA 如 `「詳情請見留言處」`，醒目但尺寸適中不過大），讓戰情室第 6 區自動算出的 Reels 總片長落在 22–26 秒黃金區間。
     3. 將完整創作內容寫入 `{out_dir}/_meta/agy_creative.json`（含 `best_title`、`series_key`、`custom_cta_html`、**完整 9 組標題 `titles_only_raw`**、`yt_desc_plain`、`yt_chapters_plain`、`blog_title`、`body_html`、`seo_data`、`social_md`、`visual_md`，以及選配但強烈建議寫入的 `reels_audio_clips`：`{"source_media": "<原始音訊/影片路徑>", "clips": [{"slide": 1, "start_ms": ..., "end_ms": ...}, ..., {"slide": 5, "start_ms": ..., "end_ms": ..., "tail_pad_s": 1.5}]}`，採「全集摘要圖卡＋2～3 處完整語氣連貫原音精剪、總長約 25～32 秒」策略，供 `render_reels.py` 自動合成講者原聲配音與底部安全區同步字幕）。
     4. 執行 `run.py "<out_dir>" --stage assemble [--yt-url "<YT網址>"] [參數]`（內建 `_validate_agy_creative` 防呆驗證，通過後自動組裝戰情室 HTML 並推送 Blogger 草稿）。
   - **結案強制檢查、`achieve/` 歸檔與視覺生圖銜接流程**（全部完成後才執行）：
     1. 讀取 `SUMMARY_JSON`，回報黃金三檔連結，並**明確檢查且回報 Google Blogger 草稿推送狀態**（成功與草稿連結，或失敗原因；除非使用者明確指定 `--no-blogger`，否則絕不可默默略過）。
     2. 每次產出戰情室完成，**預設一律要將戰情室 HTML 複製進 `/Users/aliang/Github/ALTA notebooks/achieve/`**：
        - 若使用者在過程中**已指定 `achieve/` 檔名**（例如 `EP192`），直接複製為 `achieve/{檔名}.html` 並執行 `git add` / `git commit` / `git push` **直接推上 GitHub**。
        - 若使用者**尚未指定檔名**，在結案回報時將「詢問 `achieve/` 歸檔檔名」與下方第 3 點「是否立即生圖」**合併一次詢問**，減少來回次數。
     3. **結案主動銜接視覺生圖（接棒 `alta-visual`）**：完成黃金三檔輸出後，務必主動詢問使用者：
        - **是否要用這份戰情室的提示詞立即繪圖？要畫哪些（可複選）**：
          - `YT 封面`（16:9，1 張）
          - `社群輪播圖`（1:1，4 張）
          - `Reels 分鏡圖`（9:16，5 張，生完自動合成講者原聲配音＋同步字幕 MP4）
          - `資訊圖表`（3:4，1 張）
          - （或「先不用」）
        - **要用哪一種方式生圖（單選）**：
          1. **Gemini（網頁版）**
          2. **ChatGPT（網頁版）**
          3. **API Key（`gemini-3.1-flash-image-preview`，1K）**
        - 使用者回覆選擇後，立即讀取並遵循 `alta-visual` Skill 規範執行批次生圖、自動下載歸檔至黃金三檔同一資料夾（Reels 完成後自動剪片）。
