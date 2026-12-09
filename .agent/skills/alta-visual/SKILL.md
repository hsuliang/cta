---
name: alta-visual
description: ㄚ亮笑長專屬視覺批次生圖與 Reels 自動剪片 Agent。當使用者要求透過 Gemini 網頁版、ChatGPT 網頁版或 Gemini Image API Key 為指定集數（如 EP185、EP202612-1）生成 YT 封面、1:1 社群輪播圖（4 張）、9:16 Reels 分鏡圖並自動 FFmpeg 剪輯成講者原聲配音＋同步字幕 MP4、資訊圖表，或要求單張重畫並重剪 Reels 時觸發。
---

# ALTA 視覺生圖與 Reels 自動成片 Agent

## 功能概述
串接 `alta-transcribe` 產出的 `{out_dir}/_meta/agy_creative.json` 與戰情室 HTML，支援 **三軌生圖引擎（1. Gemini 網頁版 / 2. ChatGPT 網頁版 / 3. Gemini Image API Key）** 進行批次生圖、自動下載改名歸檔至黃金三檔同一資料夾，並在 Reels 5 張素材備齊後自動呼叫 `alta_agent/render_reels.py`（FFmpeg）一條龍合成 9:16 直式 MP4 影片（支援講者原音精華配音、自動燒錄底部安全區同步字幕，以及選配輕音樂 BGM 鋪底）。

---

## 1. 三軌生圖引擎總覽

執行生圖前，若使用者尚未指定引擎，先確認使用哪一種方式：

### 引擎 1：Gemini 網頁版（`gemini.google.com`）
- 透過 `browser` 子代理（`Model: "flash"`）操作使用者已登入的 `https://gemini.google.com/` 逐張送出提示詞並下載。
- **角色母版對照**：因 Gemini 網頁版無法直接識別 ChatGPT 的 `@代號`，主 Agent 必須先到 **`/Users/aliang/Github/ALTA notebooks/00_待處理素材/角色母版/`** 依提示詞中的 `@代號`（如 `BO.png`、`Sunny.png`、`A-liang.png`、`GECKO.png`）尋找對應參考圖：
  - 若找到對應圖檔：採「**首張上傳、後續沿用**」鐵律（複製至 `<Artifact Directory Path>/browser_sandbox/uploads/`，僅第 1 張上傳一次，第 2 張起改在提示詞開頭註明「請嚴格沿用本對話首張上傳的角色參考圖外型」）。
  - 若無對應圖檔：自動將 `@代號` 改寫為具體人物外觀描述，0 次上傳彈窗。

### 引擎 2：ChatGPT 網頁版（`chatgpt.com` — 專案母版角色一致性最強）
- 透過 `browser` 子代理（`Model: "flash"`）依戰情室 `series_key` 自動路由至對應 ChatGPT 專案與固定對話（見下方第 2 節路由表）。
- 已有 `@代號` 時（如 `@Sunny`、`@BO`）**全程 0 次檔案上傳**，直接逐張貼上提示詞生圖並下載。

### 引擎 3：API Key（`alta_agent/generate_images.py` — 最快、免開瀏覽器）
- 讀取 `alta_agent/.env` 中的 `GEMINI_IMAGE_API_KEY`（未設定時自動沿用 `GEMINI_API_KEY`）。
- 預設模型：`gemini-3.1-flash-image-preview`，預設解析度：**`1K`**，依類型自動套用比例（YT `16:9`、輪播 `1:1`、Reels `9:16`、資訊圖表 `3:4`）。
- 自動掃描 `00_待處理素材/角色母版/`（以及 `{out_dir}/speaker.*`）夾帶對應角色參考圖送給 API 維持一致，生完直接存進標準路徑；若含 `reels`，完成後自動銜接 `render_reels.py` 剪片。
- 執行指令：
  ```bash
  "/Users/aliang/Github/ALTA notebooks/alta_agent/.venv/bin/python" \
    "/Users/aliang/Github/ALTA notebooks/alta_agent/generate_images.py" \
    "<out_dir>" --types "yt,carousel" --model gemini-3.1-flash-image-preview --size 1K
  ```
  （`--types` 支援複選逗號分隔：`yt,carousel,reels,infographic`；單張重畫可加 `--only 2`。）

---

## 2. ChatGPT 專案自動路由表（引擎 2 專用）

執行 ChatGPT 生圖前，主 Agent **必須先讀取 `{out_dir}/_meta/agy_creative.json`（`series_key`）或戰情室 HTML／檔名**，自動判斷所屬系列，並嚴格路由到對應專案與固定對話（絕不可跑錯專案，也不要在專案外開零散對話）：

### 系列 A：噗噗聊聊（`series_key == "噗噗聊聊"` 或戰情室含「噗噗聊聊」）
- **目標專案**：「`噗噗聊聊｜角色與影音創作`」
  （入口：`https://chatgpt.com/g/g-p-6b0a875fa16881919f238ff7ef28af5e-pu-pu-liao-liao-jiao-se-yu-ying-yin-chuang-zuo/project`）

| 生圖類型 | 目標對話名稱 | 對應提示詞標籤（`agy_creative.json`） | 張數 | 備註 / 已知 URL |
| :--- | :--- | :--- | :---: | :--- |
| **YT 封面（16:9）** | `03 \| YouTube封面` | `[YT_THUMB_START]..[YT_THUMB_END]` | 1 | 由專案內點選進入 |
| **社群輪播圖（1:1）** | `04｜社群輪播圖` | `[CAROUSEL_1_START]..[CAROUSEL_4_END]` | 4 | 由專案內點選進入 |
| **Reels 分鏡圖（9:16）** | `05｜Reels 分鏡圖` | `[REELS_1_START]..[REELS_5_END]` | 5 | `https://chatgpt.com/g/g-p-6b0a875fa16881919f238ff7ef28af5e-pu-pu-liao-liao-jiao-se-yu-ying-yin-chuang-zuo/c/6b153308-3258-83ec-8901-58a5c774ade8` |
| **資訊圖表（3:4）** | `06｜資訊圖表` | `[INFOGRAPHIC_ZH_START]..[INFOGRAPHIC_ZH_END]` | 1 | 首次使用時在該專案內新建並命名為 `06｜資訊圖表` |

### 系列 B：居久屋微醺夜（`series_key == "居久屋"` 或戰情室含「居久屋」、「居久屋微醺夜」）
- **目標專案**：「`居久屋微醺夜｜角色與影音創作`」（由 ChatGPT 左側欄專案清單點選進入）

| 生圖類型 | 目標對話名稱 | 對應提示詞標籤（`agy_creative.json`） | 張數 | 備註 |
| :--- | :--- | :--- | :---: | :--- |
| **YT 封面（16:9）** | `11｜YouTube封面` | `[YT_THUMB_START]..[YT_THUMB_END]` | 1 | 由專案內點選進入 |
| **社群輪播圖（1:1）** | `12｜社群輪播圖` | `[CAROUSEL_1_START]..[CAROUSEL_4_END]` | 4 | 由專案內點選進入 |
| **Reels 分鏡圖（9:16）** | `13 \| Reels 分鏡圖` | `[REELS_1_START]..[REELS_5_END]` | 5 | 由專案內點選進入 |
| **資訊圖表（3:4）** | `15｜資訊圖表` | `[INFOGRAPHIC_ZH_START]..[INFOGRAPHIC_ZH_END]` | 1 | 首次使用時在該專案內新建並命名為 `15｜資訊圖表` |

### 系列 C：T++ 教育+年華（`series_key == "T++"` 或戰情室含「T++」、「T++教育+年華」）
- **目標專案**：「`T++教育+年華｜角色與影音創作`」
  （入口：`https://chatgpt.com/g/g-p-6b18b2dad6048191b20267c0b7d6c7c7/project`）
- 對話命名規則比照「居久屋微醺夜」（若對話尚未建立則在該專案內開新對話並依表命名）：

| 生圖類型 | 目標對話名稱 | 對應提示詞標籤（`agy_creative.json`） | 張數 | 備註 / 已知 URL |
| :--- | :--- | :--- | :---: | :--- |
| **YT 封面（16:9）** | `11｜YouTube封面` | `[YT_THUMB_START]..[YT_THUMB_END]` | 1 | 首次使用時於專案內新建並命名 |
| **社群輪播圖（1:1）** | `12｜社群輪播圖` | `[CAROUSEL_1_START]..[CAROUSEL_4_END]` | 4 | `https://chatgpt.com/g/g-p-6b18b2dad6048191b20267c0b7d6c7c7-t-jiao-yu-nian-hua-jiao-se-yu-ying-yin-chuang-zuo/c/6b18b7d5-5988-83e8-9bf6-2a6deb9bc80a` |
| **Reels 分鏡圖（9:16）** | `13｜Reels 分鏡圖` | `[REELS_1_START]..[REELS_5_END]` | 5 | 首次使用時於專案內新建並命名 |
| **資訊圖表（3:4）** | `15｜資訊圖表` | `[INFOGRAPHIC_ZH_START]..[INFOGRAPHIC_ZH_END]` | 1 | 首次使用時於專案內新建並命名 |

### 其他／未歸類系列防呆
- 若戰情室偵測結果不屬於上述三個系列，**先詢問使用者要使用哪一個 ChatGPT 專案與對話**，確認後再開始生圖。

> 若瀏覽器尚未登入或出現 Cloudflare 人機驗證，**立刻暫停並請使用者在瀏覽器窗格手動完成登入／驗證**，絕不嘗試繞過任何驗證。

---

## 3. 主角參考圖 3 態自動分流與角色母版圖庫

- **本機角色母版圖庫**：`/Users/aliang/Github/ALTA notebooks/00_待處理素材/角色母版/`（已列入 `.gitignore`，檔名對應 `@代號` 如 `BO.png`、`Sunny.png`、`A-liang.png`、`GECKO.png`）。
- 派發任務前依下列 3 態自動處理：
  1. **狀態 A：ChatGPT 網頁版且已有 `@代號`** → 全程 0 次檔案上傳，直接送出提示詞。
  2. **狀態 B：Gemini 網頁版／API Key，或無 `@代號` 但有本機照片** → 優先從 `00_待處理素材/角色母版/` 或 `{out_dir}/speaker.*` 自動配對。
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

下載或 API 生成的 PNG 檔經確認完整後，一律歸檔至該集黃金三檔同一資料夾 `/Users/aliang/Documents/阿亮的文件/B個人/ALTA轉錄成果/{作品名稱}/`：

- **社群輪播圖（4 張）**：`Carousel/{作品名稱}_Carousel_01.png` ～ `_04.png`
- **Reels 素材（5 張）**：`Reels/{作品名稱}_Reels_01.png` ～ `_05.png`
- **Reels 成片影片**：`{作品名稱}_Reels.mp4`（直接放該集根目錄，一眼可見）
- **YT 封面**：`{作品名稱}_YT_Thumb.png`
- **資訊圖表**：`{作品名稱}_Infographic.png`

---

## 6. Reels 一條龍自動剪片（原音配音＋同步字幕＋單張重畫重剪）

1. **預設一條龍出片**：5 張 Reels 圖卡歸檔至 `{out_dir}/Reels/` 後，**立刻自動執行**剪片腳本產出 `{out_dir}/{作品名稱}_Reels.mp4`：
   ```bash
   "/Users/aliang/Github/ALTA notebooks/alta_agent/.venv/bin/python" \
     "/Users/aliang/Github/ALTA notebooks/alta_agent/render_reels.py" \
     "<out_dir>"
   ```
2. **全集摘要圖卡＋連貫講者原音＋安全區同步字幕規格**：
   - 當 `{out_dir}/_meta/agy_creative.json` 內含 `reels_audio_clips`（5 張圖卡各自對應的講者連貫原音時間段 `start_ms`/`end_ms`）且找得到原音檔（宣告路徑或 `00_待處理素材/{stem}.*`）時：
     - **零切點連續擷取＋聲學黏合**：相鄰連續區段自動合併無縫切音，跨段接縫微淡化並執行 EBU R128 響度標準化（`loudnorm`）。
     - **自動對齊畫面秒數**：每張圖停留秒數自動鎖定對齊該幕原音長度（含 0.4s xfade 重疊補償，第 5 張尾端預設保留 `1.5s` 餘韻展示 CTA）。
     - **自動燒錄講者原聲同步字幕**：從 `stage1_state.json` 對應出 Reels 時間軸逐句字幕，透過 Pillow 繪製高對比白字圓角黑底 PNG，精準疊加於畫面下方 **68%～78% 安全區**（完全避開中上方圖卡大字與最下方 Reels 介面按鈕），並於 `_meta/{作品名稱}_Reels.srt` 留存字幕檔。
     - **選配柔和 BGM 鋪底**：若 `00_待處理素材/BGM/` 放有輕音樂檔（或傳入 `--bgm`），自動以 `-24dB` 鋪底並於尾端 1.5s 淡出，讓跨段原音聽起來 100% 無斷層感；未放則純淨講者原音輸出。
   - 若該集無 `reels_audio_clips`（或傳入 `--no-voice`），自動向下相容原本的無聲動態剪輯模式。
   - **9:16 比例防呆**：偏離 9:16 過多時自動毛玻璃補邊不裁切文字，並於結案時提醒。
3. **單張重畫並重剪（極速修正）**：
   - 若使用者回饋「第 N 張有錯字，幫我重畫第 N 張並重剪」：
     - 依原引擎重畫第 N 張並覆蓋 `Reels/{作品名稱}_Reels_0N.png`（API 模式可直接加 `--only N`）。
     - 重新執行 `render_reels.py "<out_dir>"` 即可極速重新輸出最新 MP4。
