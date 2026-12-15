"""Dual-engine Gemini AI workbench: proofreading, manuscript, two-stage titles, and multimedia warroom."""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from blogger_client import push_or_update_post_to_blogger
from subtitles import build_outputs_from_cues, clean_text_deterministic, parse_existing_text_or_srt, render, validate_and_fix_cues
from warroom_html import build_all_in_one_warroom_html, strip_md_to_plain

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"

CAROUSEL_HEADER_TEMPLATE = (
    "# 多張圖片獨立生成任務\n\n"
    "本次任務共需生成 4 張獨立圖片。\n\n"
    "請使用 AI 原生繪圖工具，依照第 1 張至第 4 張的順序完成全部圖片。\n\n"
    "**執行規則：**\n\n"
    "1. 將每一張圖片視為獨立的繪圖任務。\n"
    "2. 每次呼叫繪圖工具時，只能使用目前編號對應的提示詞，且只生成 1 張圖片。\n"
    "3. 每次生成前，必須重新讀取目前編號的完整規格，包括人物設定、動作、場景、風格、標題、副標題與重點文字。\n"
    "4. 禁止直接重複使用前一張的完整提示詞。\n"
    "5. 各張圖片必須保留指定的共同視覺風格及人物身分特徵，但場景、動作、文字與畫面內容應依個別規格變化。\n"
    "6. 每張都是獨立完整的圖片，禁止將多張圖片合併成拼貼、九宮格、分割畫面、contact sheet、grid、panel 或 comic strip。\n"
    "7. 每完成一張，核對圖片編號與對應規格，再進行下一張。\n"
    "8. 如果圖片內容與目前編號不符，或明顯重複上一張，應判定為生成失敗，不可計入完成數量。\n"
    "9. 不得以重複圖片充數，也不得擅自改用程式合成或簡報排版冒充 AI 原生繪圖。\n"
    "10. 若無法完成指定張數，必須如實回報已完成與失敗的張數，不得宣稱全部完成。\n\n"
    "完成第 i 張並核對後，接續生成第 i+1 張，直到第 4 張完成；不要把完成單張視為整體任務結束，也不要等待使用者再次下達下一張指令。\n\n"
    "以下為各張圖片的獨立生成規格。"
)

REELS_HEADER_TEMPLATE = (
    "# 多張圖片獨立生成任務\n\n"
    "本次任務共需生成 5 張獨立圖片。\n\n"
    "請使用 AI 原生繪圖工具，依照第 1 張至第 5 張的順序完成全部圖片。\n\n"
    "**執行規則：**\n\n"
    "1. 將每一張圖片視為獨立的繪圖任務。\n"
    "2. 每次呼叫繪圖工具時，只能使用目前編號對應的提示詞，且只生成 1 張圖片。\n"
    "3. 每次生成前，必須重新讀取目前編號的完整規格，包括人物設定、動作、場景、風格、標題、副標題與重點文字。\n"
    "4. 禁止直接重複使用前一張的完整提示詞。\n"
    "5. 各張圖片必須保留指定的共同視覺風格及人物身分特徵，但場景、動作、文字與畫面內容應依個別規格變化。\n"
    "6. 每張都是獨立完整的圖片，禁止將多張圖片合併成拼貼、九宮格、分割畫面、contact sheet、grid、panel 或 comic strip。\n"
    "7. 每完成一張，核對圖片編號與對應規格，再進行下一張。\n"
    "8. 如果圖片內容與目前編號不符，或明顯重複上一張，應判定為生成失敗，不可計入完成數量。\n"
    "9. 不得以重複圖片充數，也不得擅自改用程式合成或簡報排版冒充 AI 原生繪圖。\n"
    "10. 若無法完成指定張數，必須如實回報已完成與失敗的張數，不得宣稱全部完成。\n\n"
    "以下為各張圖片的獨立生成規格。"
)

SINGLE_IMAGE_RESTRICTION_TEMPLATE = (
    "**單張完整圖片與獨立任務限制：**\n\n"
    "本段提示詞僅適用於第 N 張圖片。\n\n"
    "生成本張圖片時，必須使用本段指定的人物動作、場景、文字與構圖，不得混入其他編號的畫面內容或標題。\n\n"
    "這是一張單一且完整的圖片，禁止使用分割畫面、拼貼、多格漫畫、contact sheet、grid、panel、comic strip 或多圖合併。"
)


def _load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def _render_prompt(name: str, **kwargs: str) -> str:
    """Safely substitute {key} placeholders without breaking literal JSON braces."""
    text = _load_prompt(name)
    for k, v in kwargs.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def _format_mmss(ms: int) -> str:
    total_sec = max(0, int(ms // 1000))
    hh, rem = divmod(total_sec, 3600)
    mm, ss = divmod(rem, 60)
    if hh > 0:
        return f"{hh:02d}:{mm:02d}:{ss:02d}"
    return f"{mm:02d}:{ss:02d}"


def _resolve_model_candidates(requested_model: str) -> list[str]:
    if "flash-lite" in requested_model:
        ladder = [
            requested_model,
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
            "gemini-2.5-flash-lite",
            "gemini-2.0-flash-lite",
            "gemini-flash-lite-latest",
            "gemini-2.5-flash",
            "gemini-2.0-flash",
        ]
    else:
        ladder = [
            requested_model,
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",
            "gemini-2.0-flash-lite",
            "gemini-flash-lite-latest",
            "gemini-2.0-flash",
            "gemini-1.5-flash",
        ]
    seen = []
    for m in ladder:
        if m and m not in seen:
            seen.append(m)
    return seen


class GeminiCaller:
    """Rate-limited Gemini REST caller with automatic model downgrade ladder."""

    def __init__(self, api_key: str, safe_interval: int = 6):
        self.api_key = api_key
        self.safe_interval = max(4, int(safe_interval))
        self._last_call_ts = 0.0
        self._resolved_cache: dict[str, str] = {}

    def call(
        self,
        prompt: str,
        system_instruction: str,
        requested_model: str,
        max_tokens: int = 16384,
    ) -> tuple[str, str]:
        if requested_model in self._resolved_cache:
            cached = self._resolved_cache[requested_model]
            candidates = [cached] + [m for m in _resolve_model_candidates(requested_model) if m != cached]
        else:
            candidates = _resolve_model_candidates(requested_model)

        for m_idx, model_name in enumerate(candidates):
            curr_max_tokens = max_tokens
            payload = {
                "systemInstruction": {"parts": [{"text": system_instruction}]},
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.25, "maxOutputTokens": curr_max_tokens},
            }
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={self.api_key}"

            for attempt in range(3):
                elapsed = time.time() - self._last_call_ts
                if self._last_call_ts > 0 and elapsed < self.safe_interval:
                    time.sleep(self.safe_interval - elapsed)

                self._last_call_ts = time.time()
                req = urllib.request.Request(
                    url, data=body, headers={"Content-Type": "application/json"}, method="POST"
                )
                try:
                    with urllib.request.urlopen(req, timeout=150) as resp:
                        resp_data = json.loads(resp.read().decode("utf-8"))
                        cands = resp_data.get("candidates") or []
                        if not cands:
                            raise RuntimeError("Gemini API 未回傳候選內容。")
                        parts = (cands[0].get("content") or {}).get("parts") or []
                        text_out = "".join(p.get("text", "") for p in parts).strip()
                        if self._resolved_cache.get(requested_model) != model_name:
                            if model_name != requested_model:
                                print(f"🔄 自動降階並綁定可用模型：[{requested_model}] ➔ [{model_name}]", flush=True)
                            self._resolved_cache[requested_model] = model_name
                        return text_out, model_name
                except urllib.error.HTTPError as err:
                    err_body = ""
                    try:
                        err_body = err.read().decode("utf-8", errors="replace")
                    except Exception:
                        pass
                    if "API_KEY_INVALID" in err_body or "API key not valid" in err_body:
                        raise RuntimeError("❌ GEMINI_API_KEY 無效，請檢查 .env 或環境變數。") from err
                    if err.code == 400 and "maxOutputTokens" in err_body and curr_max_tokens > 8192:
                        curr_max_tokens = 8192
                        payload["generationConfig"]["maxOutputTokens"] = 8192
                        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                        continue
                    has_next = m_idx < len(candidates) - 1
                    is_zero_quota = err.code == 429 and ("limit: 0" in err_body or "Quota exceeded" in err_body)
                    if err.code in (400, 403, 404) or (is_zero_quota and has_next):
                        if has_next:
                            next_m = candidates[m_idx + 1]
                            print(f"🔄 模型 [{model_name}] 不可用（HTTP {err.code}），自動降階至 [{next_m}]...", flush=True)
                            break
                        raise RuntimeError(f"Gemini API 失敗（[{model_name}] HTTP {err.code}）：{err_body[:250]}") from err
                    elif err.code in (429, 500, 502, 503, 504):
                        if has_next and attempt >= 1:
                            next_m = candidates[m_idx + 1]
                            print(f"🔄 模型 [{model_name}] 忙碌（HTTP {err.code}），自動降階至 [{next_m}]...", flush=True)
                            break
                        if attempt < 2:
                            cooldown = 25 * (attempt + 1)
                            print(f"🛡️ API 觸發冷卻（HTTP {err.code}），等待 {cooldown} 秒後重試...", flush=True)
                            time.sleep(cooldown)
                            continue
                        raise RuntimeError(f"🛡️ API 熔斷保護（HTTP {err.code}），請稍後再試。") from err
                    else:
                        raise RuntimeError(f"Gemini API 失敗（[{model_name}] HTTP {err.code}）：{err_body[:250]}") from err
                except Exception as err:
                    if attempt < 2:
                        time.sleep(12)
                        continue
                    raise RuntimeError(f"網路或 API 連線異常：{err}") from err

        raise RuntimeError(f"找不到可用的 Gemini 模型（嘗試清單：{candidates}）。")


def _detect_series_and_cta(
    series_choice: str,
    stem_name: str,
    transcript_text: str,
    caller: GeminiCaller,
    model_name: str,
    custom_cta_override: str = "",
) -> tuple[str, list[str], str, str]:
    """Resolve series & CTA HTML from override, filename, or transcript content via Gemini."""
    if custom_cta_override.strip():
        raw_cta = custom_cta_override.strip()
        cta_html = raw_cta if "<" in raw_cta else f"<h2>📌 延伸閱讀與行動呼籲</h2>\n<p>{raw_cta}</p>"
        return cta_html, ["ㄚ亮笑長練功坊", "教育現場"], "", "自訂 CTA"

    series_cfg = json.loads(_load_prompt("series_cta.json"))

    if not series_choice.startswith("自動偵測"):
        for k in series_cfg:
            if k in series_choice:
                info = series_cfg[k]
                return info["cta_html"], info["base_tags"], info["series_prefix"], info["series_name"]

    if "噗噗聊聊" in stem_name:
        info = series_cfg["噗噗聊聊"]
        return info["cta_html"], info["base_tags"], info["series_prefix"], info["series_name"]
    if "T++" in stem_name or "年華" in stem_name:
        info = series_cfg["T++"]
        return info["cta_html"], info["base_tags"], info["series_prefix"], info["series_name"]
    if "居久屋" in stem_name:
        info = series_cfg["居久屋"]
        return info["cta_html"], info["base_tags"], info["series_prefix"], info["series_name"]

    # Content-based detection using beginning + ending of transcript
    excerpt = (
        transcript_text[:4000] + "\n\n...（中略）...\n\n" + transcript_text[-3500:]
        if len(transcript_text) > 8000
        else transcript_text
    )
    sys_prompt = (
        "你是一位內容分類與行銷顧問。請根據節目逐字稿的開場與結尾內容，判斷這集屬於哪個系列，以及文末 CTA 該怎麼下。\n"
        "已知三個固定系列：\n"
        "1. 噗噗聊聊（Podcast 節目，通常會有「噗噗聊聊」、訪談來賓、聊教育工具或教育現場故事）\n"
        "2. T++（T++教育+年華課程或相關講座）\n"
        "3. 居久屋（居久屋微醺夜、謙懿科技合作課程）\n"
        "4. 其他（不屬於上述三者，例如獨立演講、研習或單集特別企劃）\n\n"
        "請嚴格只回傳合法 JSON：\n"
        '{"series": "噗噗聊聊" | "T++" | "居久屋" | "其他", "reason": "簡短判斷依據", '
        '"custom_cta_html": "若 series 為 其他，請依逐字稿中提到的單位、資源或行動呼籲，撰寫一段溫暖的繁體中文 HTML CTA（包含 <h2> 與 <p>）；否則留空字串", '
        '"custom_tags": ["若為其他，填2~4個標籤"]}'
    )
    try:
        resp, _ = caller.call(
            prompt=f"檔案名稱：{stem_name}\n\n【逐字稿片段】\n{excerpt}",
            system_instruction=sys_prompt,
            requested_model=model_name,
            max_tokens=1024,
        )
        clean_json = re.sub(r"^```json\s*|\s*```$", "", resp.strip(), flags=re.I).strip()
        parsed = json.loads(clean_json)
        matched = str(parsed.get("series") or "").strip()
        reason = str(parsed.get("reason") or "").strip()
        if matched in series_cfg:
            info = series_cfg[matched]
            print(f"🧠 [智慧 CTA 判斷] 依逐字稿判定為「{info['series_name']}」（{reason}）", flush=True)
            return info["cta_html"], info["base_tags"], info["series_prefix"], info["series_name"]
        custom_html = str(parsed.get("custom_cta_html") or "").strip()
        if custom_html:
            print(f"🧠 [智慧 CTA 判斷] 依逐字稿量身生成專屬 CTA（{reason}）", flush=True)
            tags = parsed.get("custom_tags") or ["ㄚ亮笑長練功坊", "數位教學"]
            return custom_html, tags, "", "智慧量身 CTA"
    except Exception as exc:
        print(f"⚠️ 智慧 CTA 判斷失敗，改用預設個人 CTA：{exc}", flush=True)

    fallback_cta = (
        '<h2>📌 喜歡今天的分享嗎？</h2>\n'
        '<p>歡迎追蹤 <a href="https://bit.ly/aliangblog" rel="noopener noreferrer" target="_blank">ㄚ亮笑長練功坊 Blog</a>，一起探索更多教育與 AI 實戰應用！</p>'
    )
    return fallback_cta, ["ㄚ亮笑長練功坊", "教育現場"], "", "預設個人 CTA"


def parse_9_titles(raw_titles_text: str) -> list[dict]:
    """Parse numbered title candidates from Module B1 output."""
    choices = []
    for ln in (raw_titles_text or "").splitlines():
        ln_s = ln.strip()
        if any(k in ln_s for k in ("推薦首選標題", "正選", "備選")) and ("：" in ln_s or ":" in ln_s):
            label, val = re.split(r"[：:]", ln_s, maxsplit=1)
            val_clean = re.sub(r"[（(]\s*設計概念[：:].*$", "", val.strip()).strip()
            if val_clean and len(val_clean) >= 5:
                choices.append({"index": len(choices) + 1, "label": label.strip(), "title": val_clean})
    return choices


def _extract_recommended_title(raw_titles_text: str, fallback_stem: str) -> str:
    choices = parse_9_titles(raw_titles_text)
    if choices:
        return choices[0]["title"]
    return fallback_stem


def _format_blog_post_title(
    base_title: str,
    series_prefix: str,
    detected_series_name: str,
    stem: str,
    ep_override: str = "",
) -> str:
    """Prepend series prefix (e.g. 【居久屋課程筆記】, 【T++教育+年華課程筆記】, 噗噗聊聊 EPXXX ) to Blog title."""
    t = (base_title or "").strip()
    if not t or not series_prefix:
        return t
    if "噗噗聊聊" in detected_series_name or "噗噗聊聊" in series_prefix:
        if t.startswith("噗噗聊聊"):
            return t
        ep_raw = (ep_override or "").strip()
        if not ep_raw:
            m = re.search(r"EP\s*(\d+)", stem, re.I)
            ep_raw = f"EP{m.group(1)}" if m else ""
        elif ep_raw.isdigit():
            ep_raw = f"EP{ep_raw}"
        elif not ep_raw.upper().startswith("EP"):
            ep_raw = f"EP{ep_raw}"
        else:
            ep_raw = ep_raw.upper()
        prefix = f"噗噗聊聊 {ep_raw} " if ep_raw else "噗噗聊聊 "
        return f"{prefix}{t}"
    if t.startswith(series_prefix):
        return t
    return f"{series_prefix}{t}"


def _resolve_fb_series_tags(detected_series_name: str, stem: str = "") -> tuple[str, str]:
    """Return (fb_series_label, fb_series_hashtag) for the given series."""
    combined = f"{detected_series_name} {stem}"
    if "居久屋" in combined:
        return "居久屋微醺夜", "#居久屋微醺夜"
    if "噗噗聊聊" in combined:
        return "噗噗聊聊", "#噗噗聊聊"
    if "T++" in combined or "年華" in combined:
        return "T++教育+年華", "#T加加教育年華"
    return "ㄚ亮笑長練功坊", "#ㄚ亮笑長練功坊"


def _enforce_fb_post_template(social_md: str, fb_series_label: str, fb_series_hashtag: str) -> str:
    """Ensure [FB_POST_START]..[FB_POST_END] has exact required header, CTA footer, and 3 hashtags."""
    if not social_md:
        return social_md
    m = re.search(r"(\[FB_POST_START\])([\s\S]*?)(\[FB_POST_END\])", social_md, re.I)
    if not m:
        return social_md

    body = strip_md_to_plain(m.group(2))
    header_line = f"【{fb_series_label}】補課囉～"
    like_line = "#留言52表示你喜歡"
    cta_line = "👉 點擊留言處連結閱讀「ㄚ亮笑長練功坊」完整部落格文章"

    lines = [ln.rstrip() for ln in body.splitlines()]
    # Extract hashtags from the last line if present (excluding series hashtag)
    extra_tags: list[str] = []
    if lines and "#" in lines[-1]:
        found = re.findall(r"#[^\s#]+", lines[-1])
        for tag in found:
            if tag != fb_series_hashtag and tag != like_line and tag not in extra_tags:
                extra_tags.append(tag)
        if found:
            lines.pop()

    cleaned_lines = []
    for ln in lines:
        s = ln.strip()
        if s == header_line or s == like_line or s == cta_line:
            continue
        if "貼上 Blog 文章連結" in s or "完整部落格文章請看" in s:
            continue
        cleaned_lines.append(ln)

    body_core = "\n".join(cleaned_lines).strip()
    tags_tail = " ".join([fb_series_hashtag] + extra_tags[:2])
    new_fb = f"{header_line}\n{like_line}\n\n{body_core}\n\n{cta_line}\n\n{tags_tail}"
    return social_md[: m.start(2)] + "\n" + new_fb + "\n" + social_md[m.end(2) :]


def run_stage1(
    stem: str,
    raw_data: dict,
    out_dir: Path,
    api_key: str,
    cfg: dict,
    dictionary: dict,
    only_srt: bool = False,
) -> dict:
    """Stage 1: Proofread SRT (Module A), build manuscript (Module A+), and generate 9 titles (Module B1)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_dir = out_dir / "_meta"
    meta_dir.mkdir(parents=True, exist_ok=True)

    raw_cues = raw_data.get("cues") or []
    if not raw_cues:
        raise RuntimeError("沒有字幕 cues 可供處理。")

    pos_terms = dictionary.get("positive_terms") or ["ㄚ亮笑長"]
    neg_terms = dictionary.get("negative_terms") or []
    replace_rules = dictionary.get("replace_rules") or []

    pos_str = "、".join(pos_terms)
    neg_str = ("；請避免出現以下常見誤聽詞並予以修正：" + "、".join(neg_terms)) if neg_terms else ""
    rep_str = "、".join(f"{r['original']}->{r['replacement']}" for r in replace_rules if r.get("original"))
    rep_clause = f"強制替換規則：【{rep_str}】。" if rep_str else ""

    caller = GeminiCaller(api_key=api_key, safe_interval=cfg.get("api_safe_interval_seconds", 6))
    proofread_model = cfg.get("proofread_model", "gemini-3.5-flash-lite")
    creative_model = cfg.get("creative_model", "gemini-4-hydrogen")
    enable_proofread = bool(cfg.get("enable_ai_proofread", True))

    # --- Module A: SRT Proofreading ---
    proofread_texts: dict[int, str] = {}
    used_proof_model = proofread_model
    total_cues = len(raw_cues)
    batch_size = 400

    if enable_proofread:
        filler_rule = (
            "請自然過濾無意義的口語贅字、發語詞或口吃重複（如「呃、嗯、啊、那個那個、就是說」），保持語氣自然且不改變原意；若該句只有語助詞，請保留簡短字詞以免出現空行。"
            if cfg.get("remove_filler_words", True)
            else "請保留講者原本的口語語助詞，僅修正錯別字與同音字。"
        )
        punct_rule = (
            "請在句子內部適當補上自然的繁體中文標點符號（如逗號、頓號、問號），單行短字幕結尾可不加句號。"
            if cfg.get("smart_punctuation", True)
            else "維持原有的標點與斷句格式。"
        )
        sys_prompt_cues = _render_prompt(
            "proofread_cues.txt",
            filler_rule=filler_rule,
            punct_rule=punct_rule,
            pos_str=pos_str,
            neg_str=neg_str,
            rep_clause=rep_clause,
        )
        num_batches = (total_cues + batch_size - 1) // batch_size
        for b_idx in range(num_batches):
            start_i = b_idx * batch_size
            end_i = min(total_cues, start_i + batch_size)
            print(f"✍️ [模組 A] 字幕校對中 ({b_idx + 1}/{num_batches})：第 {start_i}~{end_i - 1} 句...", flush=True)
            batch_lines = [f"{i}|{raw_cues[i]['text']}" for i in range(start_i, end_i)]
            resp_text, used_proof_model = caller.call(
                prompt=f"請校對以下第 {start_i} 至 {end_i - 1} 號字幕，嚴格以「編號|修正後文字」格式逐行回傳：\n" + "\n".join(batch_lines),
                system_instruction=sys_prompt_cues,
                requested_model=proofread_model,
            )
            for raw_line in resp_text.splitlines():
                line = raw_line.strip()
                if not line or "|" not in line:
                    continue
                line = line.lstrip("-*` ")
                id_part, text_part = line.split("|", 1)
                id_part = id_part.strip()
                if id_part.isdigit():
                    idx = int(id_part)
                    cleaned, _ = clean_text_deterministic(text_part.strip(), replace_rules=replace_rules)
                    if cleaned and start_i <= idx < end_i:
                        proofread_texts[idx] = cleaned

    final_cues = []
    changed_count = 0
    for i, c in enumerate(raw_cues):
        orig_t = c["text"]
        new_t = proofread_texts.get(i, orig_t)
        final_cues.append((c["start_ms"], c["end_ms"], new_t))
        if new_t != orig_t:
            changed_count += 1

    intro_seconds = float((raw_data.get("subtitle_settings") or {}).get("intro_music_seconds", 0))
    converted_segments = raw_data.get("segments") or []
    proofread_txt_lines = [t for _, _, t in final_cues]

    new_outputs = build_outputs_from_cues(
        final_cues,
        converted_segments,
        intro_music_seconds=intro_seconds,
        txt_lines=proofread_txt_lines,
    )
    srt_path = out_dir / f"{stem}.srt"
    txt_path = out_dir / f"{stem}.txt"
    srt_path.write_text(new_outputs["transcript.srt"], encoding="utf-8")
    srt_audit = new_outputs.get("srt_audit") or {}
    if srt_audit.get("summary_line"):
        print(f"🔎 [SRT 健檢] {srt_audit['summary_line']}", flush=True)

    # --- Module A+: High-Readability Manuscript (.txt) ---
    readable_full_txt = "\n".join(proofread_txt_lines)
    if enable_proofread and not only_srt:
        manuscript_chunk_size = 180
        num_chunks = (len(final_cues) + manuscript_chunk_size - 1) // manuscript_chunk_size
        sys_prompt_manuscript = _render_prompt("manuscript.txt", pos_str=pos_str)
        manuscript_parts = []
        for m_idx in range(num_chunks):
            m_start = m_idx * manuscript_chunk_size
            m_end = min(len(final_cues), m_start + manuscript_chunk_size)
            print(f"📄 [模組 A+] 整理全本順稿 ({m_idx + 1}/{num_chunks})...", flush=True)
            chunk_text = "\n".join(
                f"[{_format_mmss(final_cues[k][0])}] {final_cues[k][2]}"
                if (k == m_start or (k - m_start) % 25 == 0)
                else final_cues[k][2]
                for k in range(m_start, m_end)
            )
            part_label = f"（第 {m_idx + 1}/{num_chunks} 部分，請直接輸出順稿正文，不要加開場白）"
            m_resp, used_proof_model = caller.call(
                prompt=f"請將以下逐字稿段落整理為高可讀性完整順稿文稿{part_label}：\n" + chunk_text,
                system_instruction=sys_prompt_manuscript,
                requested_model=proofread_model,
            )
            manuscript_parts.append(strip_md_to_plain(m_resp))
        joined = "\n\n".join(p for p in manuscript_parts if p).strip()
        if joined:
            readable_full_txt = f"《{stem}》完整順稿文稿\n" + ("=" * 40) + "\n\n" + joined + "\n"

    txt_path.write_text(readable_full_txt, encoding="utf-8")

    # --- Module B1: 9 Viral Titles ---
    titles_only_raw = ""
    parsed_titles: list[dict] = []
    used_creative_model = creative_model
    if not only_srt and cfg.get("generate_titles_and_chapters", True):
        print("🔥 [模組 B1] 發想 9 組爆款主副標題...", flush=True)
        sys_prompt_titles = _load_prompt("titles.txt")
        t_raw, used_creative_model = caller.call(
            prompt="請根據以下內容發想 3 大方案共 9 組爆款主副標題：\n" + "\n".join(proofread_txt_lines)[:35000],
            system_instruction=sys_prompt_titles,
            requested_model=creative_model,
        )
        titles_only_raw = strip_md_to_plain(t_raw)
        parsed_titles = parse_9_titles(titles_only_raw)

    stage1_state = {
        "stem": stem,
        "out_dir": str(out_dir),
        "srt_path": str(srt_path),
        "txt_path": str(txt_path),
        "youtube_id": raw_data.get("youtube_id") or "",
        "youtube_url": raw_data.get("youtube_url") or "",
        "has_real_timestamps": raw_data.get("has_real_timestamps", True),
        "changed_count": changed_count,
        "proofread_model": used_proof_model,
        "creative_model": used_creative_model,
        "final_cues": [[s, e, t] for s, e, t in final_cues],
        "readable_full_txt": readable_full_txt,
        "srt_text": new_outputs["transcript.srt"],
        "srt_audit": srt_audit,
        "titles_only_raw": titles_only_raw,
        "parsed_titles": parsed_titles,
    }
    state_path = meta_dir / "stage1_state.json"
    state_path.write_text(json.dumps(stage1_state, ensure_ascii=False, indent=2), encoding="utf-8")
    return stage1_state


def run_stage2(
    stage1_state: dict,
    api_key: str,
    cfg: dict,
    dictionary: dict,
    anchored_title: str = "",
    custom_cta: str = "",
) -> dict:
    """Stage 2: Anchor chosen title, detect CTA from transcript, and generate YT/Blog/Social/Visual/Warroom."""
    stem = stage1_state["stem"]
    out_dir = Path(stage1_state["out_dir"])
    meta_dir = out_dir / "_meta"
    meta_dir.mkdir(parents=True, exist_ok=True)

    final_cues = [tuple(x) for x in stage1_state["final_cues"]]
    proofread_txt_lines = [t for _, _, t in final_cues]
    readable_full_txt = stage1_state["readable_full_txt"]
    srt_path_file = Path(stage1_state["srt_path"])
    srt_raw_current = srt_path_file.read_text(encoding="utf-8", errors="replace") if srt_path_file.is_file() else stage1_state["srt_text"]
    parsed_cues_final, _, _, _, _ = parse_existing_text_or_srt(srt_raw_current, ext=".srt", preserve_watermark=True)
    fixed_cues_final, srt_audit_final = validate_and_fix_cues(parsed_cues_final)
    srt_text = render(fixed_cues_final, "srt")
    if srt_path_file.is_file():
        srt_path_file.write_text(srt_text, encoding="utf-8")
    print(f"🔎 [交付前 SRT 健檢] {srt_audit_final['summary_line']}", flush=True)
    titles_only_raw = stage1_state.get("titles_only_raw") or ""
    has_real_ts = stage1_state.get("has_real_timestamps", True)
    job_yt_id = stage1_state.get("youtube_id") or ""
    if cfg.get("blog_youtube_url"):
        m_yt = re.search(r"(?:v=|youtu\.be/|/embed/)([A-Za-z0-9_-]{11})", cfg["blog_youtube_url"])
        if m_yt:
            job_yt_id = m_yt.group(1)

    pos_terms = dictionary.get("positive_terms") or ["ㄚ亮笑長"]
    pos_str = "、".join(pos_terms)

    caller = GeminiCaller(api_key=api_key, safe_interval=cfg.get("api_safe_interval_seconds", 6))
    proofread_model = cfg.get("proofread_model", "gemini-3.5-flash-lite")
    creative_model = cfg.get("creative_model", "gemini-4-hydrogen")
    used_creative_model = stage1_state.get("creative_model") or creative_model

    best_title = anchored_title.strip() or _extract_recommended_title(titles_only_raw, stem)

    timed_lines = []
    last_marked_sec = -20
    for s_ms, _, t_str in final_cues:
        curr_sec = s_ms // 1000
        if curr_sec - last_marked_sec >= 15 or last_marked_sec < 0:
            timed_lines.append(f"[{_format_mmss(s_ms)}] {t_str}")
            last_marked_sec = curr_sec
        else:
            timed_lines.append(t_str)
    timed_transcript_text = "\n".join(timed_lines)
    clean_full_text = "\n".join(proofread_txt_lines)

    # --- Module B2: YT Description & Chapters ---
    yt_desc_plain = ""
    yt_chapters_plain = ""
    chapters_quick_list: list[str] = []
    titles_and_chapters_md = ""
    if cfg.get("generate_titles_and_chapters", True):
        print(f"🎬 [模組 B2] 以標題「{best_title}」產出 YouTube 簡介欄與時間軸...", flush=True)
        sys_prompt_yt = _render_prompt("yt_desc.txt", best_title=best_title, pos_str=pos_str)
        yt_raw, used_creative_model = caller.call(
            prompt=f"請圍繞定案標題「{best_title}」與以下逐字稿產出 YouTube 資訊欄純文字簡介與時間軸：\n" + timed_transcript_text[:45000],
            system_instruction=sys_prompt_yt,
            requested_model=creative_model,
        )
        yt_desc_plain = strip_md_to_plain(yt_raw)
        for line in yt_desc_plain.splitlines():
            line_s = line.strip()
            if re.match(r"^\d{1,2}:\d{2}(?::\d{2})?\s+[^▸]+$", line_s):
                chapters_quick_list.append(line_s)
        yt_chapters_plain = "\n".join(chapters_quick_list)
        titles_and_chapters_md = (
            f"[TITLES_START]\n{titles_only_raw}\n[TITLES_END]\n\n"
            f"[YT_DESC_START]\n{yt_desc_plain}\n[YT_DESC_END]"
        )

    # --- Module C: Blog Post & SEO (with content-based CTA detection) ---
    blog_html_final = ""
    seo_data: dict = {}
    final_post_title = best_title
    detected_series_name = ""

    if cfg.get("generate_blog_post", True):
        cta_html, base_tags, series_prefix, detected_series_name = _detect_series_and_cta(
            series_choice=cfg.get("blog_series_template", "自動偵測"),
            stem_name=stem,
            transcript_text=clean_full_text,
            caller=caller,
            model_name=proofread_model,
            custom_cta_override=custom_cta,
        )
        print("✍️ [模組 C] 撰寫升級版 Blog 專欄文章與 SEO...", flush=True)
        blog_pov = cfg.get("blog_pov", "第一人稱")
        pov_rule = (
            "請化身為本集主講者／來賓的「第一人稱（我）」視角娓娓道來（例如：「大家好，我是...」），保留講者的溫暖口吻、開場幽默自嘲與教學／生命現場的真實故事感。"
            if "第一人稱" in blog_pov
            else "請以專業專欄主編的「第三人稱」視角撰寫，生動側寫講者的核心觀點與實戰分享。"
        )
        h2_style = cfg.get("blog_h2_style", "")
        if "疑問句" in h2_style:
            h2_rule = "每個 `<h2>` 段落標題請採用「引發讀者好奇與反思的疑問句」形式（例如：`<h2>為什麼發再多考卷，孩子還是學不會？</h2>`）。"
        elif "Emoji" in h2_style:
            h2_rule = "每個 `<h2>` 段落標題開頭請加上一個貼切的 Emoji，語氣活潑有感染力。"
        else:
            h2_rule = "每個 `<h2>` 段落標題請採用「主題背景：核心亮點」的雙段式簡潔有力標題。"

        table_rule = (
            '在文章最後一個段落結束後，請生成一個排版清晰的 HTML 重點回顧表格（`<table style="width:100%; border-collapse:collapse; margin:20px 0; font-size:15px;">`，表頭使用 `<th style="background:#00897b; color:#ffffff; padding:10px; border:1px solid #cfd8dc; text-align:left;">`，儲存格使用 `<td style="padding:10px; border:1px solid #cfd8dc; color:#263238;">`），彙整本集 3~5 個關鍵概念或實戰步驟。'
            if cfg.get("blog_include_summary_table", True)
            else "不需生成 HTML 表格。"
        )
        chapters_intro_clause = (
            "，以及 `<b>⏱️ 影片時間軸快速跳轉</b>`（放入真實 `00:00` 時間軸章節清單）"
            if (chapters_quick_list and has_real_ts)
            else ""
        )
        sys_prompt_blog = _render_prompt(
            "blog.txt",
            pov_rule=pov_rule,
            blog_length=cfg.get("blog_length", "約 1500 字（深度完整專欄）"),
            chapters_intro_clause=chapters_intro_clause,
            h2_rule=h2_rule,
            table_rule=table_rule,
            pos_str=pos_str,
        )
        chapters_ref = (
            "\n【本集真實時間軸章節參考】\n" + "\n".join(chapters_quick_list[:12]) + "\n"
            if (chapters_quick_list and has_real_ts)
            else ""
        )
        blog_raw_resp, used_creative_model = caller.call(
            prompt=f"請根據以下節目內容撰寫升級版 Blog 專欄文章（【務必以這組定案標題為核心命題與文章標題】：{best_title}，系列前綴參考：{series_prefix}）："
            + chapters_ref
            + "\n【節目完整文稿】\n"
            + clean_full_text[:45000],
            system_instruction=sys_prompt_blog,
            requested_model=creative_model,
        )
        m_html = re.search(r"\[BLOG_HTML_START\](.*?)\[BLOG_HTML_END\]", blog_raw_resp, re.S)
        m_seo = re.search(r"\[SEO_JSON_START\](.*?)\[SEO_JSON_END\]", blog_raw_resp, re.S)
        body_html = (
            m_html.group(1).strip()
            if m_html
            else blog_raw_resp.split("[SEO_JSON_START]")[0].replace("[BLOG_HTML_START]", "").strip()
        )
        body_html = re.sub(r"^```html\s*|\s*```$", "", body_html, flags=re.I).strip()
        body_html = _normalize_blog_blockquotes(body_html)
        body_html = _linkify_blog_timestamps(body_html, job_yt_id)

        seo_data = {
            "post_title": f"{series_prefix}{best_title}" if (series_prefix and series_prefix not in best_title) else best_title,
            "seo_title": best_title,
            "meta_description": "",
            "slug": "aliang-edu-post",
            "labels": list(base_tags),
            "core_keywords": [],
            "long_tail_keywords": [],
        }
        if m_seo:
            try:
                seo_raw = re.sub(r"^```json\s*|\s*```$", "", m_seo.group(1).strip(), flags=re.I).strip()
                parsed_seo = json.loads(seo_raw)
                if isinstance(parsed_seo, dict):
                    seo_data.update(parsed_seo)
            except Exception:
                pass
        merged_labels = list(dict.fromkeys(base_tags + (seo_data.get("labels") or [])))
        seo_data["labels"] = merged_labels
        raw_blog_t = best_title if best_title and best_title != stem else (seo_data.get("post_title") or best_title)
        final_post_title = _format_blog_post_title(
            raw_blog_t, series_prefix, detected_series_name, stem, cfg.get("ep_number", "")
        )

        yt_iframe_html = (
            f'<iframe src="https://www.youtube.com/embed/{job_yt_id}" style="width: 100%; aspect-ratio: 16/9;" title="YouTube video player" frameborder="0" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen="allowfullscreen"></iframe>\n\n'
            if job_yt_id
            else ""
        )
        jsonld_script = _build_seo_geo_jsonld(
            post_title=final_post_title,
            seo_data=seo_data,
            author_name="ㄚ亮笑長",
            publisher_name="ㄚ亮笑長練功坊",
            publisher_url="https://aliang6724.blogspot.com",
        )
        seo_data["jsonld_script"] = jsonld_script
        embed_jsonld = bool(cfg.get("blog_embed_jsonld", True))
        jsonld_tail = f"\n{jsonld_script}\n" if embed_jsonld else ""
        blog_html_final = f"{yt_iframe_html}{body_html}\n<hr>\n{cta_html}\n{jsonld_tail}"
        (meta_dir / "blog_post.html").write_text(blog_html_final, encoding="utf-8")
        (meta_dir / "blog_seo_meta.json").write_text(
            json.dumps({"post_title": final_post_title, "labels": merged_labels, "seo_data": seo_data}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    downstream_source = blog_html_final if blog_html_final else clean_full_text[:35000]

    # --- Module D: Social Posts ---
    social_md = ""
    if cfg.get("generate_social_posts", True):
        print("📱 [模組 D] 撰寫 FB / IG / LINE 三平台純文字社群貼文...", flush=True)
        fb_series_label, fb_series_hashtag = _resolve_fb_series_tags(detected_series_name, stem)
        sys_prompt_social = _render_prompt(
            "social.txt",
            social_hook_style=cfg.get("social_hook_style", "自動選擇最適鉤子"),
            fb_series_label=fb_series_label,
            fb_series_hashtag=fb_series_hashtag,
            pos_str=pos_str,
        )
        social_md, used_creative_model = caller.call(
            prompt=f"請根據以下內容（推薦標題：{best_title}）撰寫 FB / IG / LINE 三平台純文字社群貼文：\n" + downstream_source[:35000],
            system_instruction=sys_prompt_social,
            requested_model=creative_model,
        )
        social_md = _enforce_fb_post_template(social_md, fb_series_label, fb_series_hashtag)

    # --- Module E: Visual Prompts ---
    visual_md = ""
    if cfg.get("generate_visual_prompts", True):
        print("🎨 [模組 E] 設計四大視覺生圖提示詞大禮包...", flush=True)
        speaker_raw = (cfg.get("speaker_ref") or "").strip()
        if speaker_raw and speaker_raw.lower() not in ("無", "無照片", "none"):
            speaker_handle = speaker_raw if speaker_raw.startswith("@") else f"@{speaker_raw}"
            speaker_clause = f"使用 ChatGPT 參考圖片 {speaker_handle}（本集講師／來賓，擔任畫面主角）"
            speaker_short = speaker_handle
        else:
            speaker_clause = "本集講師／來賓（無參考照片，請依節目內容以文字具體描述講師的性別、年齡層、穿著與親切專業的臺灣教育／科技工作者形象，擔任畫面主角）"
            speaker_short = "本集講師／來賓（依文字描述呈現形象）"

        mascot_raw = (cfg.get("mascot_ref") or "@BO").strip()
        mascot_handle = mascot_raw if mascot_raw.startswith("@") else f"@{mascot_raw}"
        mascot_clause = f"{mascot_handle}（吉祥物啵亮，作為配角／陪伴者，在畫面中陪著主角互動、拿道具、比手勢或協助導讀、指著重點或做出可愛反應）"

        include_logo = bool(cfg.get("visual_include_logo", False))
        logo_raw = (cfg.get("logo_ref") or "").strip()
        logo_handle = ""
        if include_logo:
            if logo_raw and logo_raw.lower() not in ("無", "none"):
                logo_handle = logo_raw if logo_raw.startswith("@") else f"@{logo_raw}"
            elif "噗噗聊聊" in detected_series_name or "噗噗聊聊" in stem:
                logo_handle = "@logo-1"
            elif "居久屋" in detected_series_name or "居久屋" in stem:
                logo_handle = "@logo-2"

        if logo_handle:
            logo_rule = f"並在畫面適當角落包含品牌 Logo 參考圖 {logo_handle}。"
            logo_inline_hint = f"（並在畫面適當角落呈現品牌 Logo {logo_handle}）"
            logo_restriction_line = f"禁止拼貼、分割畫面、多格漫畫，並於指定角落呈現品牌 Logo {logo_handle}。"
            yt_logo_hint = f"適當角落包含品牌 Logo {logo_handle}。"
        else:
            logo_rule = "不包含品牌 Logo 圖示。"
            logo_inline_hint = ""
            logo_restriction_line = "禁止拼貼、分割畫面、多格漫畫及額外品牌 Logo。"
            yt_logo_hint = ""

        v_styles = cfg.get("visual_styles") or {}
        default_style = (v_styles.get("default") or cfg.get("visual_style_preset") or "自動智慧匹配（依內容主題推薦）").strip()
        yt_style = (v_styles.get("yt_thumb") or default_style).strip()
        carousel_style = (v_styles.get("carousel") or default_style).strip()
        infographic_style = (v_styles.get("infographic") or default_style).strip()

        sys_prompt_visual = _render_prompt(
            "visual.txt",
            speaker_clause=speaker_clause,
            speaker_short=speaker_short,
            mascot_clause=mascot_clause,
            mascot_handle=mascot_handle,
            logo_rule=logo_rule,
            logo_inline_hint=logo_inline_hint,
            logo_restriction_line=logo_restriction_line,
            yt_logo_hint=yt_logo_hint,
            visual_style_preset=default_style,
            yt_style=yt_style,
            carousel_style=carousel_style,
            infographic_style=infographic_style,
            best_title=best_title,
        )
        visual_md, used_creative_model = caller.call(
            prompt="請根據以下內容產出標籤化的【四大視覺生圖提示詞大禮包】：\n" + downstream_source[:35000],
            system_instruction=sys_prompt_visual,
            requested_model=creative_model,
        )

    publish_at_norm = _normalize_publish_at(cfg.get("publish_at") or "")
    warroom_html = build_all_in_one_warroom_html(
        stem=stem,
        readable_txt=readable_full_txt,
        srt_txt=srt_text,
        mod_b_raw=titles_and_chapters_md,
        yt_desc_plain=yt_desc_plain,
        yt_chapters_plain=yt_chapters_plain,
        blog_title=final_post_title,
        blog_html=blog_html_final,
        seo_data=seo_data,
        social_raw=social_md,
        visual_raw=visual_md,
        out_dir=str(out_dir),
        publish_at=publish_at_norm,
    )
    warroom_path = out_dir / f"{stem}_全媒體創作戰情室.html"
    warroom_path.write_text(warroom_html, encoding="utf-8")

    blogger_result = None
    if blog_html_final and cfg.get("blogger_enabled", True):
        blogger_result = push_or_update_post_to_blogger(
            meta_dir=meta_dir,
            post_title=final_post_title,
            post_html=blog_html_final,
            post_labels=seo_data.get("labels") or [],
            is_draft=bool(cfg.get("blogger_draft", True)),
        )

    print(f"🎉 全媒體創作完成！黃金三檔已儲存至：{out_dir}", flush=True)
    return {
        "stem": stem,
        "best_title": best_title,
        "detected_series": detected_series_name,
        "out_dir": str(out_dir),
        "srt_path": stage1_state["srt_path"],
        "txt_path": stage1_state["txt_path"],
        "warroom_path": str(warroom_path),
        "blogger_post": blogger_result,
        "changed_count": stage1_state["changed_count"],
        "proofread_model": stage1_state["proofread_model"],
        "creative_model": used_creative_model,
    }


def _normalize_publish_at(raw: str) -> str:
    """Normalize publish datetime string into yyyy/mm/dd hh:mm (24-hour)."""
    s = (raw or "").strip()
    if not s:
        return ""
    m = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})[T\s]+(\d{1,2}):(\d{2})(?::\d{2})?$", s)
    if m:
        y, mo, d, hh, mm = (int(x) for x in m.groups())
        return f"{y:04d}/{mo:02d}/{d:02d} {hh:02d}:{mm:02d}"
    return s


def _build_seo_geo_jsonld(
    *,
    post_title: str,
    seo_data: dict,
    author_name: str = "ㄚ亮笑長",
    publisher_name: str = "ㄚ亮笑長練功坊",
    publisher_url: str = "https://aliang6724.blogspot.com",
) -> str:
    """Build valid Schema.org Article + FAQPage JSON-LD script tag for SEO & GEO."""
    seo = seo_data or {}
    desc = (seo.get("meta_description") or seo.get("tldr_summary") or "").strip()
    keywords_raw = (seo.get("core_keywords") or []) + (seo.get("long_tail_keywords") or []) + (seo.get("labels") or [])
    keywords = list(dict.fromkeys(str(k).strip() for k in keywords_raw if str(k).strip()))

    article_obj: dict = {
        "@type": "Article",
        "headline": post_title or seo.get("seo_title") or "",
        "description": desc,
        "inLanguage": "zh-TW",
        "author": {"@type": "Person", "name": author_name or publisher_name or "Author"},
        "publisher": {"@type": "Organization", "name": publisher_name or author_name or "Blog"},
    }
    if publisher_url:
        article_obj["publisher"]["url"] = publisher_url
    if keywords:
        article_obj["keywords"] = ", ".join(keywords[:12])

    graph: list[dict] = [article_obj]

    faq_items = seo.get("faq_items") or []
    main_entity = []
    for item in faq_items:
        if isinstance(item, dict):
            q = str(item.get("q") or item.get("question") or "").strip()
            a = str(item.get("a") or item.get("answer") or "").strip()
            if q and a:
                main_entity.append({
                    "@type": "Question",
                    "name": q,
                    "acceptedAnswer": {"@type": "Answer", "text": a},
                })
    if main_entity:
        graph.append({
            "@type": "FAQPage",
            "mainEntity": main_entity,
        })

    payload = {"@context": "https://schema.org", "@graph": graph}
    json_str = json.dumps(payload, ensure_ascii=False, indent=2)
    return f'<script type="application/ld+json">\n{json_str}\n</script>'


def _normalize_blog_blockquotes(html_str: str) -> str:
    """Force all <blockquote> elements to be left-aligned, non-italic, and bold."""
    if not html_str:
        return html_str
    default_bq_style = (
        "background:#fff8e1; border-left:5px solid #ffb300; padding:14px 18px; margin:18px 0; "
        "border-radius:6px; color:#4e342e; font-size:16px; font-weight:bold; text-align:left; font-style:normal;"
    )

    def _fix_tag(m: re.Match) -> str:
        attrs = m.group(1) or ""
        sm = re.search(r'style=(["\'])(.*?)\1', attrs, flags=re.I | re.S)
        if sm:
            style_val = sm.group(2)
            style_val = re.sub(r"\b(?:text-align|font-style|font-weight)\s*:[^;]+;?", "", style_val, flags=re.I).strip()
            if style_val and not style_val.endswith(";"):
                style_val += ";"
            new_style = f"{style_val} font-weight:bold; text-align:left; font-style:normal;".strip()
            new_attrs = attrs[:sm.start(2)] + new_style + attrs[sm.end(2):]
            return f"<blockquote{new_attrs}>"
        return f'<blockquote{attrs} style="{default_bq_style}">'

    return re.sub(r"<blockquote([^>]*)>", _fix_tag, html_str, flags=re.I)


def _linkify_blog_timestamps(html_str: str, yt_id: str) -> str:
    """Upgrade MM:SS / HH:MM:SS items inside the '影片時間軸快速跳轉' <ul> into clickable YouTube links."""
    if not html_str or not yt_id:
        return html_str

    def _to_seconds(ts_str: str) -> int:
        parts = [int(p) for p in ts_str.split(":")]
        if len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
        return parts[0] * 60 + parts[1]

    def _replace_ul(match: re.Match) -> str:
        prefix, ul_body, suffix = match.group(1), match.group(2), match.group(3)

        def _replace_li(li_m: re.Match) -> str:
            open_li, ts_str, rest = li_m.group(1), li_m.group(2), li_m.group(3)
            sec = _to_seconds(ts_str)
            link = (
                f'<a href="https://youtu.be/{yt_id}?t={sec}" target="_blank" '
                f'rel="noopener noreferrer" style="color:#00796b; font-weight:bold; text-decoration:none;">'
                f'{ts_str}</a>'
            )
            return f"{open_li}{link}{rest}"

        new_ul_body = re.sub(
            r"(<li[^>]*>\s*)(?!<a\b)(\d{1,2}:\d{2}(?::\d{2})?)(\s+)",
            _replace_li,
            ul_body,
        )
        return f"{prefix}{new_ul_body}{suffix}"

    return re.sub(
        r"(影片時間軸快速跳轉\s*</b>\s*<ul[^>]*>)(.*?)(</ul>)",
        _replace_ul,
        html_str,
        count=1,
        flags=re.S,
    )


def _validate_agy_creative(agy_creative: dict, has_real_ts: bool = True) -> None:
    """Enforce Track 1 quality & tag parity on Track 2 agy_creative.json before assembling."""
    errors = []
    body_html = _normalize_blog_blockquotes((agy_creative.get("body_html") or "").strip())
    if not body_html:
        errors.append("缺少 body_html（Blog 正文）")
    else:
        plain_len = len(re.sub(r"<[^>]+>", "", body_html).strip())
        if plain_len < 1500:
            errors.append(f"Blog 正文純文字長度僅 {plain_len} 字，低於品質門檻 1500 字（目標 2500~3500 字）")
        if "精華導讀" not in body_html:
            errors.append("Blog 缺少開頭『📌 本集 30 秒精華導讀』HTML 卡片")
        if has_real_ts and "影片時間軸快速跳轉" not in body_html:
            errors.append("Blog 開頭精華導讀卡片缺少『⏱️ 影片時間軸快速跳轉』章節清單")
        if body_html.count("<h2") < 3:
            errors.append("Blog 至少需有 3 個以上 <h2> 主題段落")
        if "<hr" not in body_html:
            errors.append("Blog <h2> 區塊之間缺少 <hr> 分隔線")
        if body_html.count("<blockquote") < 2:
            errors.append("Blog 至少需包含 2 處核心金句 <blockquote>（且須含 text-align:left; font-style:normal;）")
        if "<table" not in body_html:
            errors.append("Blog 缺少文末『重點回顧表格』（<table>）")
        if "常見問題" not in body_html and "FAQ" not in body_html.upper():
            errors.append("Blog 缺少文末『❓ 常見問題（FAQ）』區塊（SEO/GEO 必備）")

    seo = agy_creative.get("seo_data") or {}
    for k in ("seo_title", "meta_description", "slug", "labels", "core_keywords", "long_tail_keywords"):
        if not seo.get(k):
            errors.append(f"seo_data 缺少欄位：{k}")

    yt_desc = (agy_creative.get("yt_desc_plain") or "").strip()
    for sec in ("【📌 本集精華簡介】", "【✨ 本集三大核心重點】", "【⏱️ 時間軸章節快速跳轉】"):
        if sec not in yt_desc:
            errors.append(f"yt_desc_plain 缺少必要區塊：{sec}")

    social_md = (agy_creative.get("social_md") or "").strip()
    for tag in ("[FB_POST_START]", "[IG_POST_START]", "[LINE_POST_START]"):
        if tag not in social_md:
            errors.append(f"social_md 缺少拆卡標籤：{tag}")

    visual_md = (agy_creative.get("visual_md") or "").strip()
    required_vis_tags = (
        ["[YT_THUMB_START]"]
        + [f"[CAROUSEL_{i}_START]" for i in range(1, 5)]
        + ["[INFOGRAPHIC_ZH_START]", "[REELS_CAPTION_START]"]
    )
    missing_vis = [t for t in required_vis_tags if t not in visual_md]
    if missing_vis:
        errors.append(f"visual_md 缺少拆卡標籤：{', '.join(missing_vis)}")

    if errors:
        raise ValueError("❌ Track 2 (agy_creative.json) 品質／格式防呆檢查未通過：\n- " + "\n- ".join(errors))


def run_assemble(stage1_state: dict, agy_creative: dict, cfg: dict) -> dict:
    """Track 2: Assemble warroom HTML & push Blogger draft from AGY-authored creative JSON."""
    _validate_agy_creative(agy_creative, has_real_ts=bool(stage1_state.get("has_real_timestamps", True)))
    stem = stage1_state["stem"]
    out_dir = Path(stage1_state["out_dir"])
    meta_dir = out_dir / "_meta"
    meta_dir.mkdir(parents=True, exist_ok=True)

    readable_full_txt = stage1_state["readable_full_txt"]
    srt_path_file = Path(stage1_state["srt_path"])
    srt_raw_current = srt_path_file.read_text(encoding="utf-8", errors="replace") if srt_path_file.is_file() else stage1_state["srt_text"]
    parsed_cues_final, _, _, _, _ = parse_existing_text_or_srt(srt_raw_current, ext=".srt", preserve_watermark=True)
    fixed_cues_final, srt_audit_final = validate_and_fix_cues(parsed_cues_final)
    srt_text = render(fixed_cues_final, "srt")
    if srt_path_file.is_file():
        srt_path_file.write_text(srt_text, encoding="utf-8")
    print(f"🔎 [交付前 SRT 健檢] {srt_audit_final['summary_line']}", flush=True)
    job_yt_id = stage1_state.get("youtube_id") or ""
    if cfg.get("blog_youtube_url"):
        m_yt = re.search(r"(?:v=|youtu\.be/|/embed/)([A-Za-z0-9_-]{11})", cfg["blog_youtube_url"])
        if m_yt:
            job_yt_id = m_yt.group(1)

    best_title = (agy_creative.get("best_title") or stem).strip()
    series_key = (agy_creative.get("series_key") or "").strip()
    series_cfg = json.loads(_load_prompt("series_cta.json"))

    if series_key in series_cfg:
        info = series_cfg[series_key]
        cta_html = info["cta_html"]
        base_tags = list(info["base_tags"])
        series_prefix = info.get("series_prefix", "")
        detected_series_name = info["series_name"]
    else:
        cta_html = (agy_creative.get("custom_cta_html") or "").strip() or (
            '<h2>📌 喜歡今天的分享嗎？</h2>\n'
            '<p>歡迎追蹤 <a href="https://bit.ly/aliangblog" rel="noopener noreferrer" target="_blank">ㄚ亮笑長練功坊 Blog</a>，一起探索更多教育與 AI 實戰應用！</p>'
        )
        base_tags = list(agy_creative.get("custom_tags") or ["ㄚ亮笑長練功坊", "數位教學"])
        series_prefix = ""
        detected_series_name = agy_creative.get("detected_series") or "智慧量身 CTA"

    seo_data = dict(agy_creative.get("seo_data") or {})
    merged_labels = list(dict.fromkeys(base_tags + (seo_data.get("labels") or [])))
    seo_data["labels"] = merged_labels
    raw_blog_t = (agy_creative.get("blog_title") or best_title).strip()
    final_post_title = _format_blog_post_title(
        raw_blog_t, series_prefix, detected_series_name, stem, cfg.get("ep_number", "")
    )

    body_html = _normalize_blog_blockquotes((agy_creative.get("body_html") or "").strip())
    body_html = _linkify_blog_timestamps(body_html, job_yt_id)
    blog_html_final = ""
    if body_html:
        yt_iframe_html = (
            f'<iframe src="https://www.youtube.com/embed/{job_yt_id}" style="width: 100%; aspect-ratio: 16/9;" title="YouTube video player" frameborder="0" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen="allowfullscreen"></iframe>\n\n'
            if job_yt_id
            else ""
        )
        jsonld_script = _build_seo_geo_jsonld(
            post_title=final_post_title,
            seo_data=seo_data,
            author_name="ㄚ亮笑長",
            publisher_name="ㄚ亮笑長練功坊",
            publisher_url="https://aliang6724.blogspot.com",
        )
        seo_data["jsonld_script"] = jsonld_script
        embed_jsonld = bool(cfg.get("blog_embed_jsonld", True))
        jsonld_tail = f"\n{jsonld_script}\n" if embed_jsonld else ""
        blog_html_final = f"{yt_iframe_html}{body_html}\n<hr>\n{cta_html}\n{jsonld_tail}"
        (meta_dir / "blog_post.html").write_text(blog_html_final, encoding="utf-8")
        (meta_dir / "blog_seo_meta.json").write_text(
            json.dumps({"post_title": final_post_title, "labels": merged_labels, "seo_data": seo_data}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    yt_desc_plain = strip_md_to_plain(agy_creative.get("yt_desc_plain") or "")
    yt_chapters_plain = (agy_creative.get("yt_chapters_plain") or "").strip()
    titles_only_raw = strip_md_to_plain(agy_creative.get("titles_only_raw") or "")
    titles_and_chapters_md = (
        f"[TITLES_START]\n{titles_only_raw}\n[TITLES_END]\n\n"
        f"[YT_DESC_START]\n{yt_desc_plain}\n[YT_DESC_END]"
    )

    fb_series_label, fb_series_hashtag = _resolve_fb_series_tags(detected_series_name, stem)
    social_md_final = _enforce_fb_post_template(
        agy_creative.get("social_md") or "", fb_series_label, fb_series_hashtag
    )

    publish_at_norm = _normalize_publish_at(cfg.get("publish_at") or agy_creative.get("publish_at") or "")
    warroom_html = build_all_in_one_warroom_html(
        stem=stem,
        readable_txt=readable_full_txt,
        srt_txt=srt_text,
        mod_b_raw=titles_and_chapters_md,
        yt_desc_plain=yt_desc_plain,
        yt_chapters_plain=yt_chapters_plain,
        blog_title=final_post_title,
        blog_html=blog_html_final,
        seo_data=seo_data,
        social_raw=social_md_final,
        visual_raw=agy_creative.get("visual_md") or "",
        out_dir=str(out_dir),
        publish_at=publish_at_norm,
    )
    warroom_path = out_dir / f"{stem}_全媒體創作戰情室.html"
    warroom_path.write_text(warroom_html, encoding="utf-8")

    blogger_result = None
    if blog_html_final and cfg.get("blogger_enabled", True):
        blogger_result = push_or_update_post_to_blogger(
            meta_dir=meta_dir,
            post_title=final_post_title,
            post_html=blog_html_final,
            post_labels=merged_labels,
            is_draft=bool(cfg.get("blogger_draft", True)),
        )

    print(f"🎉 [軌道 2：AGY 直寫創作] 組裝完成！黃金三檔已儲存至：{out_dir}", flush=True)
    return {
        "stem": stem,
        "best_title": best_title,
        "detected_series": detected_series_name,
        "out_dir": str(out_dir),
        "srt_path": stage1_state["srt_path"],
        "txt_path": stage1_state["txt_path"],
        "warroom_path": str(warroom_path),
        "blogger_post": blogger_result,
        "changed_count": stage1_state["changed_count"],
        "proofread_model": stage1_state["proofread_model"],
        "creative_model": "AGY (Gemini 4 Hydrogen)",
    }
