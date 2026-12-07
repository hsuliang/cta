---
name: alta-visual
description: ㄚ亮笑長專屬視覺批次生圖與 Reels 自動剪片 Agent。當使用者要求透過 ChatGPT 網頁版為指定集數（如 EP185、EP187）生成 YT 封面、1:1 社群輪播圖（4 張）、9:16 Reels 分鏡圖並自動 FFmpeg 剪輯成 MP4、資訊圖表，或要求單張重畫並重剪 Reels 時觸發。
---

# ALTA 視覺生圖與 Reels 自動成片 Agent

## 功能概述
串接 `alta-transcribe` 產出的 `{out_dir}/_meta/agy_creative.json` 與戰情室 HTML，透過內建 `browser` 子代理操作使用者已登入的 ChatGPT 專案對話進行批次生圖、自動下載改名歸檔，並在 Reels 素材備齊後自動呼叫 `alta_agent/render_reels.py`（FFmpeg）一條龍合成 9:16 直式 MP4 影片。

---

## 1. 依戰情室自動判斷系列與 ChatGPT 專案路由表

執行任何生圖前，主 Agent **必須先讀取該集的 `{out_dir}/_meta/agy_creative.json`（`series_key`）或戰情室 HTML／檔名**，自動判斷所屬系列，並嚴格路由到對應的 ChatGPT 專案與固定對話（絕不可跑錯專案，也不要在專案外開零散對話）：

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

### 其他／未歸類系列防呆
- 若戰情室偵測結果不屬於「噗噗聊聊」或「居久屋」（例如 T++ 或單次演講），**先詢問使用者要使用哪一個 ChatGPT 專案與對話**，確認後再開始生圖。

> 若瀏覽器尚未登入或出現 Cloudflare 人機驗證，**立刻暫停並請使用者在瀏覽器窗格手動完成登入／驗證**，絕不嘗試繞過任何驗證。

---

## 2. 主角參考圖 3 態自動分流（最小化彈窗鐵律）

在派發 `browser` 子代理前，主 Agent 必須先檢查提示詞中的主角設定與使用者是否提供照片，依下列 3 態自動處理：

1. **狀態 A：已有 ChatGPT `@代號`**（例如 `@GECKO`、`@A-liang`）
   - **全程不執行檔案上傳**（0 次上傳彈窗），直接進對應對話逐張貼上提示詞生圖。
2. **狀態 B：無 `@代號`，但有本機來賓照片（`image1`）**
   - 來源：使用者於對話夾帶的附件照片，或 `{out_dir}/speaker.jpg`（／`.png`）。
   - **「首張上傳、後續沿用」黃金鐵律**：
     - 將照片暫存至 `<Artifact Directory Path>/browser_sandbox/uploads/<filename>`，**僅在該批次的第 1 張**執行 1 次上傳（使用者只需點 1 次「允許」）。
     - 第 2 張起**嚴禁重複上傳檔案**！改在提示詞開頭自動加上：「`請沿用本對話稍早所上傳的主角參考照片（image1）與角色外型，以及 @BO 角色設定。`」直接送出。
3. **狀態 C：完全無 `@代號` 也無本機照片**
   - 第 1 張送出前，自動將提示詞中的 `image1` 替換為具體人物外觀描述（避免 ChatGPT 反問「請上傳 image1」），第 2 張起加上「嚴格沿用本對話第 1 張生成的主角外觀與畫風」，**0 次上傳彈窗**。

---

## 3. 永不截斷提示詞機制（檔案傳遞）

為避免長批次生圖造成 `browser` 子代理上下文壓縮而遺失後段提示詞：
1. 主 Agent 先從 `{out_dir}/_meta/agy_creative.json` 擷取本次需要生成的完整提示詞，寫入：
   `<Artifact Directory Path>/browser_sandbox/references/<stem>_prompts.txt`
2. 指示 `browser` 子代理先透過 `read_file` 讀取該檔案，**依序逐張送出提示詞並於圖片完全渲染後點擊下載**，確保 100% 不會遺漏或截斷任何一字。
3. 呼叫 `invoke_subagent` 時 `TypeName: "browser"`、預設 `Model: "flash"`；若同一對話已有開啟 ChatGPT 的閒置 `browser` 子代理，優先用 `send_message` 複用它（不需要重新登入）。

---

## 4. 標準檔案命名與歸檔結構

下載回來的 PNG 檔（位於 `browser_sandbox/downloads/`）經 `file` 確認為完整圖片後，一律依下列結構歸檔至該集產出資料夾 `/Users/aliang/Documents/阿亮的文件/B個人/ALTA轉錄成果/{作品名稱}/`：

- **社群輪播圖（4 張）**：`Carousel/{作品名稱}_Carousel_01.png` ～ `_04.png`
- **Reels 素材（5 張）**：`Reels/{作品名稱}_Reels_01.png` ～ `_05.png`
- **Reels 成片影片**：`{作品名稱}_Reels.mp4`（直接放該集根目錄，一眼可見）
- **YT 封面**：`{作品名稱}_YT_Thumb.png`
- **資訊圖表**：`{作品名稱}_Infographic.png`

---

## 5. Reels 一條龍自動剪片與單張重畫重剪

1. **預設一條龍出片**：5 張 Reels 圖卡下載歸檔至 `{out_dir}/Reels/` 後，**立刻自動執行**剪片腳本產出 `{out_dir}/{作品名稱}_Reels.mp4`：
   ```bash
   "/Users/aliang/Github/ALTA notebooks/alta_agent/.venv/bin/python" \
     "/Users/aliang/Github/ALTA notebooks/alta_agent/render_reels.py" \
     "<out_dir>"
   ```
2. **內建防呆與規格**：
   - 自動從戰情室 HTML（或 `agy_creative.json`）讀取 5 張精算秒數。
   - **9:16 比例防呆**：逐張檢查圖片長寬比；若偏離 9:16 過多（例如誤生為 2:3 或 1:1），自動改以「不裁切安全縮放＋柔和毛玻璃背景補邊」並於結案時提醒使用者該張比例異常可單張重畫，絕不硬裁文字。
   - 2 倍超取樣（`2160×3840`）＋中心緩慢放大（`1.00 → 1.02`）＋0.4s 分段混搭轉場（`zoomin → smoothleft → smoothleft → fadeblack`）＋ `H.264` / `yuv420p` / `+faststart` 無音軌純畫面 MP4。
3. **單張重畫並重剪（極速修正）**：
   - 若使用者回饋「第 N 張有錯字，幫我重畫第 N 張並重剪」：
     - 只需在 `05｜Reels 分鏡圖` 對話重送第 N 張提示詞（可加註修正錯字要求，沿用原角色不重傳照片）。
     - 下載覆蓋 `Reels/{作品名稱}_Reels_0N.png`。
     - 重新執行 `render_reels.py "<out_dir>"`（約 7 秒即可重新輸出最新 MP4）。
