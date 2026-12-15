# 🎙️ ㄚ亮笑長的 Colab 轉錄助手

> 「ㄚ亮笑長的內容助手」Colab 版本（版本日期：2026.11.23）

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/hsuliang/cta/blob/main/%E3%84%9A%E4%BA%AE%E7%AC%91%E9%95%B7%E7%9A%84%20Colab%E8%BD%89%E9%8C%84%E5%8A%A9%E6%89%8B.ipynb)

- 📖 **新手無痛上手圖文指南（GitHub Pages 線上版）**：👉 **[https://hsuliang.github.io/cta/](https://hsuliang.github.io/cta/)**
- 🚀 **一鍵在 Google Colab 開啟程式**：👉 **[點此直接在 Colab 開啟《ㄚ亮笑長的 Colab 轉錄助手》](https://colab.research.google.com/github/hsuliang/cta/blob/main/%E3%84%9A%E4%BA%AE%E7%AC%91%E9%95%B7%E7%9A%84%20Colab%E8%BD%89%E9%8C%84%E5%8A%A9%E6%89%8B.ipynb)**
- 🌐 **同功能網頁版本**：👉 **[ㄚ亮笑長的內容創作助手 (https://ctb.52hal.cc)](https://ctb.52hal.cc)**

---

### ✨ 功能與雙軌流程簡介
1. 🎧 **音檔／YouTube 轉錄軌**：開啟 **T4 GPU**，依序執行 **步驟 1 ➔ 步驟 2A ➔ 步驟 3 ➔ 步驟 4 ➔ 步驟 5**。
2. 📝 **支援現成 SRT / TXT 匯入（免開 GPU）**：已有字幕或逐字稿時，**免執行步驟 1 與步驟 3**，直接於 **步驟 2B** 或 **步驟 4** 匯入文稿即可產出全套作品。
3. 🌟 **極簡黃金 3 檔輸出**（自動存入個人雲端硬碟 `Colab Notebooks/轉錄成果_ㄚ亮笑長助手/{音檔同名資料夾}/`）：
   - `{音檔名}.srt`：100% 鎖定原始時間碼的 AI 校對後最終字幕。
   - `{音檔名}.txt`：保留原敘述脈絡、不省略細節、自然分段並附有段落小標的高可讀性全本順稿讀本。
   - `{音檔名}_全媒體創作戰情室.html`：一頁式互動總覽網頁（內含 9 組爆款標題、去 Markdown 化直貼 YouTube 簡介欄與 `00:00` 時間軸、升級版 Blog 專欄與自訂永久連結、FB/IG/LINE 貼文、輪播圖 4 張與 Reels 5 張一鍵複製生圖指令，每一區塊皆附獨立複製按鈕！）。

---

### 📜 Agent 工具鏈近期更新（`alta-transcribe` / `alta-visual`）
- **2026-12-15**：
  - 修正 Facebook 專頁貼文結尾 CTA 與最後一行 Hashtag 之間強制空至少一行（`alta_agent/ai_workbench.py` 與 `prompts/social.txt`）。
  - 結案接棒流程正式整合 **`alta-slides` 簡報製作**（同步納入 Google Drive 上傳清單）。
  - 同步修復搭配之 `reels-clipper`（v3.6）Reels MP4 第一格黑畫面問題。
