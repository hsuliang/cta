---
name: alta-visual
description: 視覺批次生圖與 Reels 自動剪片 Agent。當使用者要求透過 Gemini 網頁版、ChatGPT 網頁版或 Gemini Image API Key 為指定集數生成 YT 封面、1:1 社群輪播圖（4 張）、9:16 Reels 分鏡圖並自動 FFmpeg 剪輯成講者原聲配音＋同步字幕 MP4、資訊圖表，或要求單張重畫並重剪 Reels 時觸發。
---

# ALTA 視覺生圖與 Reels 自動成片 Agent

## 功能概述
串接 `alta-transcribe` 產出的 `{out_dir}/_meta/agy_creative.json` 與戰情室 HTML，支援 **四軌生圖引擎（1. Gemini 網頁版 / 2. ChatGPT 網頁版 / 3. Gemini Image API Key / 4. Antigravity 內建生圖 `image-generator`）** 進行批次生圖、自動改名歸檔至黃金三檔同一資料夾，並在 Reels 5 張素材備齊後自動呼叫 `alta_agent/render_reels.py`（FFmpeg）一條龍合成 9:16 直式 MP4 影片（支援講者原音精華配音、自動燒錄底部安全區同步字幕，以及選配輕音樂 BGM 鋪底）。

---

## 0. 本機設定載入與全域跨工作區定位（開箱即用）

執行任何生圖或剪片前，主 Agent **必須先定位 `alta_agent/` 工具庫目錄（稱為 `ALTA_AGENT_DIR`）**：
- 若目前工作區底下有 `alta_agent/`，直接使用之；若在獨立節目工作區（如 `噗噗聊聊`、`居久屋微醺夜`、`T++教育+年華`）中以全域 Skill 呼叫，則循本 `SKILL.md` 實體路徑向上解析至 `<SKILL_REPO>/alta_agent/`（共用其 `.venv`、`local_config.json`、`.env` 與腳本）。
- 接著讀取 `{ALTA_AGENT_DIR}/local_config.json`（若不存在，自動回退至 `local_config.example.json` 與相對路徑）：
- `output_root`：該集黃金三檔所在的輸出根目錄（若目前工作區本身即為節目工作資料夾，優先使用該工作區底下的 `{作品名稱}/`）
- `character_refs_dir`：共用角色母版圖庫資料夾（預設 `./00_待處理素材/角色母版`，放跨節目共用角色如 `@BO`、`@A-liang`）
- `style_refs_dir`：共用風格參考圖資料夾（預設 `./00_待處理素材/風格參考`）
- **兩層自動查找規則（節目優先 → 共用母庫備援）**：查找角色母版與風格參考圖時，**優先搜尋目前開啟之工作區底下的 `00_角色母版/` 與 `00_風格參考/`**（例如 `噗噗聊聊/00_角色母版/`、`居久屋微醺夜/00_風格參考/`）；若找不到才自動回退至 `local_config.json` 指定的共用母庫 `character_refs_dir` / `style_refs_dir`。
- `bgm_dir`：Reels 選配輕音樂資料夾（預設 `./00_待處理素材/BGM`）
- `image_api.default_model` / `default_size`：API 生圖預設模型與解析度（預設 `gemini-3.1-flash-image-preview`、`1K`）
- `chatgpt_projects`：依 `series_key`（或目前工作區名稱含 `噗噗聊聊` / `居久屋` / `T++`）對應的 ChatGPT 專案名稱、專案 URL 與 4 種圖卡對話名稱／URL

> 所有私人本機路徑與 ChatGPT 專案網址均存於已列入 `.gitignore` 的 `alta_agent/local_config.json`，不會寫死於 Skill 檔案中。

---

## 1. 四軌生圖引擎總覽

執行生圖前，若使用者尚未指定引擎，先確認使用哪一種方式：

### 引擎 1：Gemini 網頁版（`gemini.google.com`）
- 透過 `browser` 子代理（`Model: "flash"`）操作使用者已登入的 `https://gemini.google.com/` 逐張送出提示詞並下載。
- **角色母版對照**：因 Gemini 網頁版無法直接識別 ChatGPT 的 `@代號`，主 Agent 必須先到設定檔的 `character_refs_dir`（預設 `./00_待處理素材/角色母版/`）依提示詞中的 `@代號`（如 `Speaker.png`、`Mascot.png`）尋找對應參考圖：
  - 若找到對應圖檔：採「**首張上傳、後續沿用**」鐵律（複製至 `<Artifact Directory Path>/browser_sandbox/uploads/`，僅第 1 張上傳一次，第 2 張起改在提示詞開頭註明「請嚴格沿用本對話首張上傳的角色參考圖外型」）。
  - 若無對應圖檔：自動將 `@代號` 改寫為具體人物外觀描述，0 次上傳彈窗。

### 引擎 2：ChatGPT 網頁版（`chatgpt.com` — 專案母版角色一致性最強）
- 透過 `browser` 子代理（`Model: "flash"`）依戰情室 `series_key` 查詢 `alta_agent/local_config.json` 中的 `chatgpt_projects` 路由至對應專案與固定對話（見第 2 節）。
- 已有 `@代號` 時**全程 0 次檔案上傳**，直接逐張貼上提示詞生圖並下載。

### 引擎 3：API Key（`alta_agent/generate_images.py` — 最快、免開瀏覽器）
- 讀取 `alta_agent/.env` 中的 `GEMINI_IMAGE_API_KEY`（未設定時自動沿用 `GEMINI_API_KEY`）。
- 預設模型：`gemini-3.1-flash-image-preview`，預設解析度：**`1K`**，依類型自動套用比例（YT `16:9`、輪播 `1:1`、Reels `9:16`、資訊圖表 `3:4`）。
- 自動掃描 `character_refs_dir`（以及 `{out_dir}/speaker.*`）夾帶對應角色參考圖送給 API 維持一致，生完直接存進標準路徑；若含 `reels`，完成後自動銜接 `render_reels.py` 剪片。
- 執行指令（於工作區根目錄執行）：
  ```bash
  ./alta_agent/.venv/bin/python ./alta_agent/generate_images.py \
    "<out_dir>" --types "yt,carousel" --model gemini-3.1-flash-image-preview --size 1K
  ```
  （`--types` 支援複選逗號分隔：`yt,carousel,reels,infographic`；單張重畫可加 `--only 2`。）

### 引擎 4：Antigravity 內建生圖（`image-generator` 子代理 — 免 API Key、免開瀏覽器、0 彈窗，推薦！）
- **完全免外部 API Key、免開 Chrome、0 次上傳確認彈窗**，直接呼叫 `invoke_subagent(TypeName="image-generator")` 逐張生圖。
- **同時支援「本機角色母版」＋「風格參考圖」**：
  - 依「**節目工作區優先 → 共用母庫備援**」規則，優先從目前工作區的 `00_角色母版/` 與 `00_風格參考/` 查找對應圖片，找不到再回退至 `character_refs_dir`（如 `BO.png`）與 `style_refs_dir`（如 `招牌漫畫風.jpg`），亦支援直接沿用使用者於對話中臨時上傳的參考圖！
  - 多張輪播圖生圖時，第 2～4 張可一併附上第 1 張剛生成的成圖路徑作為風格與角色一致性鎖定參考。
- **自動歸檔**：因 `image-generator` 產出位於對話 Artifact 目錄，主 Agent 生成完每張後須自動複製（或轉存）至標準歸檔路徑（`{out_dir}/{作品名稱}_YT_Thumb.png`、`{out_dir}/Carousel/{作品名稱}_Carousel_01.png`～`_04.png`、`{out_dir}/{作品名稱}_Infographic.png`）。

---

## 2. ChatGPT 專案動態路由規則（引擎 2 專用）

執行 ChatGPT 生圖前，主 Agent 依序執行以下路由判斷：
1. 讀取 `{out_dir}/_meta/agy_creative.json` 的 `series_key`（或從戰情室 HTML／檔名辨識系列名稱）。
2. 查詢 `alta_agent/local_config.json` 內的 `chatgpt_projects[series_key]`：
   - 若找到對應專案設定：優先使用該對話已知 `url`；若無 `url`，則進入 `project_url`（或從 ChatGPT 左側欄點擊 `project_name`）開啟對應名稱的固定對話；若該對話尚未存在，則在該專案內開新對話並依設定名稱重新命名。
   - 對應提示詞標籤（`agy_creative.json`）：
     - `yt`（YT 封面 16:9，1 張）：`[YT_THUMB_START]..[YT_THUMB_END]`
     - `carousel`（社群輪播圖 1:1，4 張）：`[CAROUSEL_1_START]..[CAROUSEL_4_END]`
     - `reels`（Reels 分鏡圖 9:16，5 張）：`[REELS_1_START]..[REELS_5_END]`
     - `infographic`（資訊圖表 3:4，1 張）：`[INFOGRAPHIC_ZH_START]..[INFOGRAPHIC_ZH_END]`
3. **未設定／未歸類系列防呆**：若 `local_config.json` 不存在或找不到對應的 `series_key`，**先詢問使用者要使用哪一個 ChatGPT 專案與對話名稱**，確認後再開始生圖（完成後可詢問是否幫使用者把該路由寫入本機 `alta_agent/local_config.json` 供日後自動使用）。

> 若瀏覽器尚未登入或出現 Cloudflare 人機驗證，**立刻暫停並請使用者在瀏覽器窗格手動完成登入／驗證**，絕不嘗試繞過任何驗證。

---

## 3. 主角參考圖 3 態自動分流與角色母版圖庫

- **本機角色母版圖庫**：由 `local_config.json` 的 `character_refs_dir` 指定（預設 `./00_待處理素材/角色母版/`，檔名去掉 `@` 對應角色代號，如 `Speaker.png`、`Mascot.png`）。
- 派發任務前依下列 3 態自動處理：
  1. **狀態 A：ChatGPT 網頁版且已有 `@代號`** → 全程 0 次檔案上傳，直接送出提示詞。
  2. **狀態 B：Gemini 網頁版／API Key，或無 `@代號` 但有本機照片** → 優先從 `character_refs_dir` 或 `{out_dir}/speaker.*` 自動配對。
     - 瀏覽器模式遵循「**首張上傳、後續沿用**」黃金鐵律（僅第 1 張上傳，第 2 張起文字沿用，最小化彈窗）。
     - API Key 模式由 `generate_images.py` 自動隨每張請求夾帶 `inlineData` 參考圖。
  3. **狀態 C：完全無 `@代號` 也無本機參考圖** → 自動將 `image1`／`@代號` 替換為具體外觀描述，第 2 張起沿用第 1 張外觀與畫風，0 次上傳彈窗。

---

## 4. 永不截斷提示詞機制（瀏覽器模式適用）

使用引擎 1（Gemini 網頁版）或引擎 2（ChatGPT 網頁版）時：
1. 主 Agent 先從 `{out_dir}/_meta/agy_creative.json` 擷取本次完整提示詞，寫入：
   `<Artifact Directory Path>/browser_sandbox/references/<stem>_prompts.txt`
2. 指示 `browser` 子代理先用 `read_file` 讀取該檔，**依序逐張送出提示詞並於圖片完全渲染後點擊下載**，確保 100% 不截斷。
3. 呼叫 `invoke_subagent` 時 `TypeName: "browser"`、預設 `Model: "flash"`；同一對話若已有閒置 `browser` 子代理，優先用 `send_message` 複用。

---

## 5. 標準檔案命名與歸檔結構

下載或 API 生成的 PNG 檔經確認完整後，一律歸檔至該集黃金三檔同一資料夾 `{out_dir}/`：

- **社群輪播圖（4 張）**：`Carousel/{作品名稱}_Carousel_01.png` ～ `_04.png`
- **Reels 素材（5 張）**：`Reels/{作品名稱}_Reels_01.png` ～ `_05.png`
- **Reels 成片影片**：`{作品名稱}_Reels.mp4`（直接放該集根目錄，一眼可見）
- **YT 封面**：`{作品名稱}_YT_Thumb.png`
- **資訊圖表**：`{作品名稱}_Infographic.png`

---

## 6. Reels 短影音製作（優先接棒 `reels-clipper`／內建回退 `render_reels.py`）

0. **優先接棒 `reels-clipper`（推薦，不改寫原 Skill）**：
   - 當使用者要製作講者原音＋分鏡腳本對齊的 9:16 Reels，且執行環境已安裝 `reels-clipper` Skill 時，**優先交棒由 `reels-clipper` 執行**（直接沿用該集已校對好的 `.srt` 與原音檔跳過重轉錄，先產出分段提案與分鏡腳本表供使用者過目確認，再依腳本生圖與 1.08x 合成；若選 ChatGPT 生圖仍可參考 `alta_agent/local_config.json` 專案路由，成片存回 `{out_dir}/`）。
   - 若環境未安裝 `reels-clipper`，或使用者僅需直接以戰情室既有 5 張圖卡快速剪片，則自動使用下方內建的 `render_reels.py` 流程。

1. **內建一條龍出片（回退／快速剪片模式）**：5 張 Reels 圖卡歸檔至 `{out_dir}/Reels/` 後，**立刻自動執行**剪片腳本產出 `{out_dir}/{作品名稱}_Reels.mp4`：
   ```bash
   ./alta_agent/.venv/bin/python ./alta_agent/render_reels.py "<out_dir>"
   ```
2. **全集摘要圖卡＋連貫講者原音＋安全區同步字幕規格**：
   - 當 `{out_dir}/_meta/agy_creative.json` 內含 `reels_audio_clips`（5 張圖卡各自對應的講者連貫原音時間段 `start_ms`/`end_ms`）且找得到原音檔（宣告路徑或 `inbox_dir/{stem}.*`）時：
     - **零切點連續擷取＋聲學黏合**：相鄰連續區段自動合併無縫切音，跨段接縫微淡化並執行 EBU R128 響度標準化（`loudnorm`）。
     - **自動對齊畫面秒數**：每張圖停留秒數自動鎖定對齊該幕原音長度（含 0.4s xfade 重疊補償，第 5 張尾端預設保留 `1.5s` 餘韻展示 CTA）。
     - **自動燒錄講者原聲同步字幕**：從 `stage1_state.json` 對應出 Reels 時間軸逐句字幕，透過 Pillow 繪製高對比白字圓角黑底 PNG，精準疊加於畫面下方 **68%～78% 安全區**（完全避開中上方圖卡大字與最下方 Reels 介面按鈕），並於 `_meta/{作品名稱}_Reels.srt` 留存字幕檔。
     - **選配柔和 BGM 鋪底**：若設定檔的 `bgm_dir`（預設 `./00_待處理素材/BGM/`）放有輕音樂檔（或傳入 `--bgm`），自動以 `-24dB` 鋪底並於尾端 1.5s 淡出，讓跨段原音聽起來 100% 無斷層感；未放則純淨講者原音輸出。
   - 若該集無 `reels_audio_clips`（或傳入 `--no-voice`），自動向下相容原本的無聲動態剪輯模式。
   - **9:16 比例防呆**：偏離 9:16 過多時自動毛玻璃補邊不裁切文字，並於結案時提醒。
3. **單張重畫並重剪（極速修正）**：
   - 若使用者回饋「第 N 張有錯字，幫我重畫第 N 張並重剪」：
     - 依原引擎重畫第 N 張並覆蓋 `Reels/{作品名稱}_Reels_0N.png`（API 模式可直接加 `--only N`）。
     - 重新執行 `./alta_agent/.venv/bin/python ./alta_agent/render_reels.py "<out_dir>"` 即可極速重新輸出最新 MP4。
