---
name: alta-transcribe
description: 個人影音轉錄與全媒體創作 Agent。當使用者丟入本機影音檔（mp4/mov/mp3/m4a/wav）、YouTube 網址，或現成 SRT/TXT 字幕文稿，並要求轉錄、產出字幕或全媒體創作戰情室時觸發。
---

# ALTA 影音轉錄與全媒體創作 Agent

## 功能概述
在 Apple Silicon 本機透過 `mlx-whisper`（預設 `large-v3`）進行高精度語音辨識與字幕清洗，並支援**雙軌創作模式**與 **Google Blogger 草稿自動推送**，最終輸出黃金三檔至 `{output_root}/{作品名稱}/`（路徑優先讀取 `alta_agent/local_config.json` 的 `output_root`；若尚未建立本機設定檔，預設輸出至工作區 `./output/{作品名稱}/`）：

1. `{作品名稱}.srt`（鎖定時間碼的 AI 校對字幕）
2. `{作品名稱}.txt`（保留原敘述脈絡、自然分段附小標的全本順稿）
3. `{作品名稱}_全媒體創作戰情室.html`（含 9 組爆款標題、YT 簡介與時間軸、Blog 專欄、FB/IG/LINE 貼文、分張獨立複製的視覺生圖提示詞等）

---

## 本機設定載入、全域定位與工作區自動分類（開箱即用）

1. **工具庫根目錄定位（支援全域跨工作區執行）**：
   - 若目前工作區底下有 `alta_agent/`，直接使用該 `alta_agent/`（稱為 `ALTA_AGENT_DIR`）。
   - 若使用者開啟的是其他工作區（例如 `噗噗聊聊`、`居久屋微醺夜`、`T++教育+年華`），則循本 `SKILL.md` 實體路徑向上解析至 `<SKILL_REPO>/alta_agent/`（本機預設為 `/Users/aliang/Github/ALTA notebooks/alta_agent/`），共用該目錄內的 `.venv`、`local_config.json`、`.env`、`.blogger_auth.json` 與提示詞範本。
2. **依目前工作區名稱自動對應系列與輸出目錄**：
   - 檢查目前開啟的工作區資料夾名稱（`WORKSPACE_NAME`）：
     - 若含 `噗噗聊聊` → 自動套用 `--series "噗噗聊聊"`（含對應 CTA 與 ChatGPT 專案路由），且預設輸出目錄改為目前工作區 `{WORKSPACE}/{作品名稱}/`（透過 `--out "{WORKSPACE}"` 傳入）。
     - 若含 `居久屋` → 自動套用 `--series "居久屋"`，預設輸出至 `{WORKSPACE}/{作品名稱}/`。
     - 若含 `T++` 或 `年華` → 自動套用 `--series "T++"`，預設輸出至 `{WORKSPACE}/{作品名稱}/`。
   - 若於 `ALTA notebooks` 或其他未歸類工作區執行，則沿用 `local_config.json` 的 `output_root` 與自動偵測系列。
3. **本機設定檔防呆**：
   - 讀取 `{ALTA_AGENT_DIR}/local_config.json`（若不存在則回退至 `local_config.example.json` 預設相對路徑），取得 `output_root`、`inbox_dir`、`archive_dir`、`google_drive`、`default_mascot_ref` 等個人化環境設定。

---

## 雙軌創作模式切換

* **軌道 2（預設 — `用 AGY 創作` / 本機轉錄 ＋ AGY 全接手）**：
  預設一律走軌道 2！執行 `alta_agent/run.py --stage 1 --no-proofread --no-titles` 僅以本機 `mlx-whisper` ＋ 規則清洗完成語音辨識與時間碼鎖定（**完全不呼叫任何外部 Gemini API**，不消耗額度也不會因外部限流逾時卡住）。後續的**字幕錯字/專有名詞校對、自然分段順稿（含小標）、9 組標題與所有全媒體創作**，一律由 **AGY 對話中的 Agent 親自接手完成**（校對字幕時以腳本回寫 `.srt` 與 `stage1_state.json`，確保毫秒級時間碼 100% 不跑位），最後透過 `alta_agent/run.py --stage assemble` 自動打包戰情室並推送 Blogger 草稿。
* **軌道 1（指定時才使用 — Gemini API 兩段式）**：
  僅當使用者明確要求「用軌道 1」或「用 Gemini API 創作」時，才由 `run.py` 呼叫外部 Gemini API 完成標題與創作。

---

## 執行流程

1. **檢查執行環境與設定**：
   - 確認工作區下 `alta_agent/.venv/bin/python` 存在。
   - 若使用軌道 1 或 API 生圖，確認 `GEMINI_API_KEY` 已設定於環境變數或 `alta_agent/.env`。
   - 讀取 `alta_agent/local_config.json`（若無則套用 `local_config.example.json` 預設路徑）。

2. **解析使用者輸入與參數**：
   - **輸入來源（`source`）**：本機音訊/影片路徑、YouTube 網址，或 `.srt`/`.vtt`/`.txt`/`.md` 路徑。
   - **待處理收件匣**：若使用者說「處理待處理資料夾／收件匣的檔案」或只提檔名，自動檢查設定檔中的 `inbox_dir`（預設 `./00_待處理素材`）以及 `{output_root}/00_待處理素材`。
   - **參數對照**：
     - 模型與頻率：`--proofread-model`、`--creative-model`、`--api-interval`、`--model`
     - 模組開關：`--only-srt`、`--no-proofread`、`--no-smart-punct`、`--keep-fillers`、`--no-titles`、`--no-blog`、`--no-social`、`--no-visual`
     - Blog 與 Blogger：`--series`、`--cta`、`--yt-url`、`--publish-at`（預計上架時間 `yyyy/mm/dd hh:mm`，顯示於戰情室標題區上方）、`--pov`、`--length`、`--h2-style`、`--no-summary-table`、`--no-blogger`、`--blogger-publish`
     - 社群與視覺：`--hook-style`、`--speaker-ref`（主角 `@代號` 或 `無`）、`--mascot-ref`（依 `local_config.json` 的 `default_mascot_ref`，預設為 `無` 或使用者指定配角）、`--logo-ref`（預設不加 Logo；僅使用者明確指定時才加入）、`--no-logo`、`--visual-style`（總風格）與分圖種獨立覆寫：`--yt-style`、`--carousel-style`、`--infographic-style`、`--reels-style`
     - 專有名詞：`--terms "詞1,詞2"`

3. **執行第一階段**：
   - **軌道 2（預設）**：執行 `alta_agent/.venv/bin/python alta_agent/run.py "<source>" --stage 1 --no-proofread --no-titles [參數]` 取得純本機轉錄之 `.srt` 與 `_meta/stage1_state.json`（程式於產出與最終交付前均自動執行 6 項 SRT 品質健檢與自動修復：確保 0 重疊、至少 40ms 安全間距、無孤兒標點與極短閃現句，杜絕 YouTube Studio 紅框）；完成後由 **AGY Agent 親自讀取並校對字幕錯別字／專有名詞**（以腳本回寫 `.srt` 與 `stage1_state.json`，不更動時間碼）、**產出自然分段附小標的 `{作品名稱}.txt` 順稿**，並嚴格依 `alta_agent/prompts/titles.txt` 規範產出 9 組精簡去人名標題。
   - **軌道 1（指定時）**：執行 `run.py "<source>" --stage 1 [參數]`，完成後列出 `STAGE1_TITLES_JSON` 的 9 組標題。
   - **參考相片、YT 網址、視覺風格與預計上架時間防呆詢問**：列出 9 組標題時，若使用者尚未提供以下四項，請**一併詢問**（皆可簡答）：
     1. **主角參考相片 `@代號`**：「這集主角（講師／來賓）的參考角色 `@代號` 是什麼？（例如 `@Speaker`；若無請回『無照片』或指定 `image1`，配角則依設定檔預設或另行指定）」
     2. **嵌入 Blog 的 YouTube 網址**：「是否有 **YouTube 影片網址** 要嵌入 Blog 文章頂部？（若沒有或尚未上傳請回『無』）」
     3. **視覺生圖風格（選填）**：「圖片風格要沿用預設（自動智慧匹配），還是本集要指定風格？（可統一指定，或分開指定如：`封面寫實、輪播日系插畫、資訊圖表手繪筆記、Reels 3D風`；常用選項：自動匹配／Q版手繪插畫／現代極簡扁平／日系粉彩繪本／手繪筆記塗鴉／3D黏土公仔／電影級寫實／自訂）」
     4. **預計上架時間（選填）**：「這集有**預計上架時間**嗎？（格式 `yyyy/mm/dd hh:mm`，例如 `2026/12/15 20:00`；若沒有可略過。⚠️ 若使用者只給了日期但沒給時間，務必先追問確認幾點幾分，再寫入 `publish_at`！）」

4. **執行第二階段與交付**：
   - **軌道 1**：執行 `run.py "<out_dir>" --stage 2 --title "<定案標題>" --speaker-ref "<@代號或無>" [--yt-url "<YT網址>"] [相同覆寫參數]`。
   - **軌道 2（預設）**：
     1. Agent 親自讀取 `{作品名稱}.txt`、`_meta/stage1_state.json` 的帶時間碼字幕，以及 `alta_agent/prompts/` 下的 `yt_desc.txt`、`blog.txt`、`social.txt`、`visual.txt`、`series_cta.json`（**嚴禁憑記憶跳過規格**）。
     2. **分步品質規範（與軌道 1 同等深度，由 `run_assemble` 程式強制驗證）**：
        - **Blog（依 `blog.txt`，含 SEO + GEO 強化）**：長度須達 **2,500–3,500 字**（保留講者實戰案例、細節與步驟），含開頭「📌 本集 30 秒精華導讀」卡片（有真實時間碼時**必含 `<b>⏱️ 影片時間軸快速跳轉</b>` 章節清單**；若有提供 YT 網址，系統組裝時會自動升級為可點擊的 YouTube 時間碼超連結）、4～6 個 `<h2>` 與 `<hr>`（每個 `<h2>` 首段採 **GEO 答案前置＋明確主詞**）、短段落 `<p style="color:#263238; ...">`、**2 處**齊左不斜體 `<blockquote>`、步驟 `<ul>`、文末「重點回顧表格」`<table>`、**文末「❓ 常見問題（FAQ）」3～5 題**（`<h3>`＋`<p>`），以及完整 `seo_data`（`seo_title`、`meta_description`、`tldr_summary`、`slug`、`labels`、`core_keywords`、`long_tail_keywords`、`faq_items`；程式會自動組裝 Schema.org `Article`＋`FAQPage` JSON-LD 並內嵌至 Blog HTML 尾端）。
        - **YT 簡介（依 `yt_desc.txt`）**：須完整包含 `【📌 本集精華簡介】`、`【✨ 本集三大核心重點】`、`【⏱️ 時間軸章節快速跳轉】` 3 大純文字區塊（不需輸出各章節重點導覽）；**YT 相關產出（含 YT 簡介與 YT 封面）預設一律不加節目分類與集數前綴**。
        - **社群與視覺（依 `social.txt` / `visual.txt`）**：須完整使用 `[FB_POST_START]`、`[IG_POST_START]`、`[LINE_POST_START]`，以及依序輸出三大視覺與 Reels 文案拆卡標籤：`[YT_THUMB_START]`、`[CAROUSEL_1_START]..[CAROUSEL_4_END]`、`[INFOGRAPHIC_ZH_START]`、`[REELS_CAPTION_START]`（不需輸出 Reels 5 張分鏡圖卡與英文資訊圖表），確保每張卡片都有獨立複製鈕；**所有生圖提示詞預設一律不加 Logo（不含任何浮水印，除非使用者明確指定）**；**所有視覺圖卡與 YT 封面主角一律是該集「講師／來賓」（未指定 `@代號` 時寫 `image1`＋該來賓身分特徵，不可誤寫成主持人）**。
     3. 將完整創作內容寫入 `{out_dir}/_meta/agy_creative.json`（含 `best_title`、`publish_at`〔若有提供預計上架時間則填 `yyyy/mm/dd hh:mm`，無則留空〕、`series_key`、`custom_cta_html`、**完整 9 組標題 `titles_only_raw`**、`yt_desc_plain`、`yt_chapters_plain`、`blog_title`、`body_html`、`seo_data`、`social_md`、`visual_md`，以及強烈建議寫入的 `reels_audio_clips`：`{"source_media": "<原始音訊/影片路徑>", "clips": [{"slide": 1, "start_ms": ..., "end_ms": ...}, ..., {"slide": 5, "start_ms": ..., "end_ms": ..., "tail_pad_s": 1.5}]}`，採「全集摘要圖卡＋2～3 處完整語氣連貫原音精剪、總長約 25～32 秒」策略，供 `render_reels.py` 自動合成講者原聲配音與底部安全區同步字幕）。
     4. 執行 `run.py "<out_dir>" --stage assemble [--yt-url "<YT網址>"] [--publish-at "yyyy/mm/dd hh:mm"] [參數]`（內建 `_validate_agy_creative` 防呆驗證，通過後自動組裝戰情室 HTML 並推送 Blogger 草稿）。
   - **結案強制檢查、`achieve/` 歸檔、Google 雲端硬碟同步與視覺生圖銜接流程**（全部完成後才執行）：
     1. 讀取 `SUMMARY_JSON`，回報黃金三檔連結，並**明確檢查且回報 Google Blogger 草稿推送狀態**（成功與草稿連結，或失敗原因；除非使用者明確指定 `--no-blogger`，否則絕不可默默略過）。
     2. **Google 雲端硬碟同步（讀取 `local_config.json` 的 `google_drive`）**：
        - 若 `google_drive.enabled` 為 `true`：將本集產出的所有交付檔（黃金三檔 `.srt` / `.txt` / `_全媒體創作戰情室.html`，以及後續生圖與簡報產出的封面／輪播圖／資訊圖表／Reels MP4／`Slides/`／`_Slides.pptx`；不含 `_meta/`）同步到指定的雲端硬碟資料夾（`folder_id`）：
          - 若 `local_sync_dir` 有設定且本機資料夾存在，直接複製進 `{local_sync_dir}/{作品名稱}/`；
          - 否則依 `gdrive` Skill 使用 `gdrive` CLI 在 `folder_id` 下建立／沿用 `{作品名稱}` 子資料夾並上傳檔案（若尚未登入 `gdrive` 插件則提示使用者點擊授權後再上傳），結案時一併回報雲端硬碟同步狀態與資料夾連結。
           - **⚠️ 防重複建夾鐵律（冪等檢查）**：呼叫 `gdrive mutate mkdir` 前（包含任何錯誤重試前），**必須先執行 `gdrive readonly ls <parent_id> --json` 檢查是否已存在同名資料夾**，存在就直接沿用該 `id`，絕不盲目新建；且 `gdrive mutate mkdir` / `upload` 回傳為純文字（如 `Created folder: ... (ID: ...)`），**不可對其輸出直接做 `json.loads()`**，以免建夾成功卻因解析失敗重試而產生重複空資料夾。上傳檔案前亦建議先比對同名檔案，已存在則改用 `gdrive mutate update <file_id> <path>` 覆蓋更新。
     3. 每次產出戰情室完成，**預設一律要將戰情室 HTML 複製進設定檔指定的 `archive_dir`（預設 `./achieve/`）**：
        - 若使用者在過程中**已指定歸檔檔名**（例如 `EP001`），直接複製為 `{archive_dir}/{檔名}.html` 並依專案規範提交推送。
        - 若使用者**尚未指定檔名**，在結案回報時將「詢問歸檔檔名」與下方第 3 點「是否立即生圖」**合併一次詢問**，減少來回次數。
     4. **結案主動銜接視覺生圖、Reels 短影音與簡報製作（分工接棒 `alta-visual` / `reels-clipper` / `alta-slides`）**：完成黃金三檔輸出後，務必主動詢問使用者：
        - **是否要用這份戰情室／順稿／音檔繼續製作視覺、短影音或簡報？要製作哪些（可複選）**：
          - `YT 封面`（16:9，1 張）
          - `社群輪播圖`（1:1，4 張）
          - `Reels 短影音`（9:16，講者原聲配音＋同步字幕 MP4）
          - `資訊圖表`（3:4，1 張）
          - `簡報製作`（16:9 簡報圖片／PPTX／Google Slides，交棒 `alta-slides`）
          - （或「先不用」）
        - **靜態圖卡生圖方式（單選，僅勾選 YT 封面／輪播圖／資訊圖表時適用）**：
          1. **Antigravity 內建生圖（推薦！免 API Key、免開瀏覽器、0 彈窗，支援本機角色母版＋風格參考圖）**
          2. **Gemini（網頁版）**
          3. **ChatGPT（網頁版）**
          4. **API Key（`gemini-3.1-flash-image-preview`，1K）**
        - **分工接棒規則**：
          - **YT 封面／社群輪播圖／資訊圖表** → 讀取並遵循 `alta-visual` Skill 執行批次生圖並歸檔至黃金三檔同一資料夾。
          - **Reels 短影音** → **優先呼叫接棒 `reels-clipper` Skill**（直接帶入剛校對好的 `.srt` 與原始音訊／影片檔，跳過 Step 1 重複轉錄，並自動帶入使用者於第 3 步或 `config.json` 的 `visual_styles.reels` 指定之 Reels 專屬風格〔未指定時亦可當場單獨挑選，不影響輪播圖〕，依序走分段提案 → 分鏡腳本表過目確認 → 樣式與生圖通路選擇 → 1.08x 原音精剪＋粗黑體同步字幕合成；若選 ChatGPT 生圖可沿用 `alta_agent/local_config.json` 專案路由，成片存回黃金三檔資料夾）。若執行環境未安裝 `reels-clipper`，則自動回退改由 `alta-visual` 的 `render_reels.py` 完成。
          - **簡報製作** → **直接交棒 `alta-slides` Skill**（自動帶入本集 `{out_dir}` 的 `{作品名稱}.txt`、`_meta/agy_creative.json` 與已使用的主角參考圖／視覺風格，1 輪確認文字處理模式、輸出格式〔A 簡報圖片／B PPTX／C Google Slides〕後，**先展示簡報規劃與頁數預覽待使用者確認**再開始生成；成品歸檔至 `{out_dir}/Slides/` 與 `{out_dir}/{作品名稱}_Slides.pptx`，並同步納入 Google Drive 上傳清單）。
