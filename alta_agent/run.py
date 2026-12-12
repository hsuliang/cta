#!/usr/bin/env python3
"""Unified CLI for ALTA local transcription & multimedia content agent."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from ai_workbench import run_assemble, run_stage1, run_stage2
from asr_mlx import download_youtube_audio, extract_youtube_id, sanitize_stem, transcribe_with_mlx
from subtitles import parse_existing_text_or_srt

TEXT_EXTS = {".srt", ".vtt", ".txt", ".md"}


def load_env_file(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def is_youtube_url(val: str) -> bool:
    s = (val or "").strip()
    return bool(extract_youtube_id(s)) and ("youtube.com" in s or "youtu.be" in s or len(s) == 11)


def resolve_stage1_state(source: str, out_root: Path, custom_stem: str = "") -> Path | None:
    p = Path(source).expanduser()
    if p.is_file() and p.name == "stage1_state.json":
        return p
    if p.is_dir() and (p / "_meta" / "stage1_state.json").is_file():
        return p / "_meta" / "stage1_state.json"
    stem = sanitize_stem(custom_stem or (p.stem if p.suffix else source))
    candidate = out_root / stem / "_meta" / "stage1_state.json"
    if candidate.is_file():
        return candidate
    return None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="ALTA 個人轉錄與全媒體創作 Agent (M4 Pro MLX-Whisper + Gemini)"
    )
    parser.add_argument("source", help="本機影音檔、YouTube 網址、現成文稿，或 stage2 作品資料夾")
    parser.add_argument("--stage", choices=["1", "2", "all", "assemble"], default="all", help="執行階段：1=產出SRT/TXT與9組標題；2=依選定標題產戰情室；assemble=軌道2由AGY直寫組裝；all=全自動一次完成")
    parser.add_argument("--stem", default="", help="自訂輸出作品名稱（預設自動取檔名或 YT 標題）")
    parser.add_argument("--out", default="", help="自訂輸出根目錄（覆寫 config.json）")

    # ASR & Subtitle options
    parser.add_argument("--model", default="", help="Whisper 模型：large-v3（預設）/ large-v3-turbo / medium / small")
    parser.add_argument("--terms", default="", help="額外專有名詞提示（逗號分隔）")

    # Gemini Model & Rate Limit
    parser.add_argument("--proofread-model", default="", help="第一棒字幕校對模型（預設 gemini-3.5-flash-lite）")
    parser.add_argument("--creative-model", default="", help="第二棒深度創作模型（預設 gemini-4-hydrogen）")
    parser.add_argument("--api-interval", type=int, default=0, help="API 安全請求間隔秒數（預設 6）")

    # Module toggles
    parser.add_argument("--only-srt", action="store_true", help="僅產出校對後 .srt 與 .txt，不跑全媒體創作")
    parser.add_argument("--no-proofread", action="store_true", help="略過 Gemini 字幕校對")
    parser.add_argument("--no-smart-punct", action="store_true", help="關閉自動補上智慧標點")
    parser.add_argument("--keep-fillers", action="store_true", help="保留口語贅字不過濾")
    parser.add_argument("--no-titles", action="store_true", help="停用模組 B（爆款標題與時間軸）")
    parser.add_argument("--no-blog", action="store_true", help="停用模組 C（Blog 專欄）")
    parser.add_argument("--no-social", action="store_true", help="停用模組 D（FB/IG/LINE 社群貼文）")
    parser.add_argument("--no-visual", action="store_true", help="停用模組 E（四大視覺生圖提示詞）")

    # Blog & CTA options
    parser.add_argument("--title", default="", help="指定定案標題（或給 --title-index 1~9）")
    parser.add_argument("--title-index", type=int, default=0, help="在 --stage 2 時依編號 (1~9) 挑選標題")
    parser.add_argument("--series", default="", help="指定專欄系列（自動偵測 / 噗噗聊聊 / T++ / 居久屋）")
    parser.add_argument("--ep", default="", help="指定集數編號（如 EP189 或 189，供噗噗聊聊 Blog 標題前綴使用）")
    parser.add_argument("--cta", default="", help="單次自訂 CTA 文字或 HTML")
    parser.add_argument("--yt-url", default="", help="嵌入 Blog 頂部之 YouTube 網址")
    parser.add_argument("--publish-at", default="", help="預計上架時間（格式 yyyy/mm/dd hh:mm，顯示於戰情室標題區上方）")
    parser.add_argument("--pov", default="", help="文章敘事人稱（第一人稱 / 第三人稱）")
    parser.add_argument("--length", default="", help="文章字數深度（如：約 1500 字 / 約 1200 字 / 約 800 字）")
    parser.add_argument("--h2-style", default="", help="段落 H2 標題風格（雙段式 / 疑問句 / Emoji）")
    parser.add_argument("--no-summary-table", action="store_true", help="不加入文末重點回顧表格")
    parser.add_argument("--no-blogger", action="store_true", help="停用自動推送 Google Blogger 草稿")
    parser.add_argument("--blogger-publish", action="store_true", help="直接公開發布至 Google Blogger（預設為草稿）")

    # Social & Visual options
    parser.add_argument("--hook-style", default="", help="社群貼文開頭鉤子風格（自動 / 犀利提問 / 痛點共鳴 / 真實故事）")
    parser.add_argument("--speaker-ref", default="", help="主角（講師/來賓）ChatGPT 參考相片 @代號（如 @A-liang；無照片填「無」）")
    parser.add_argument("--mascot-ref", default="", help="配角吉祥物 ChatGPT 參考相片 @代號（預設 @BO）")
    parser.add_argument("--logo-ref", default="", help="Logo 參考相片 @代號（預設依系列：噗噗聊聊 @logo-1、居久屋 @logo-2）")
    parser.add_argument("--character", default="", help="視覺提示詞主角補充描述")
    parser.add_argument("--no-logo", action="store_true", help="視覺提示詞不包含品牌 Logo")
    parser.add_argument("--visual-style", default="", help="統一視覺藝術風格（覆寫預設）")
    parser.add_argument("--yt-style", default="", help="單獨指定 YT 封面視覺風格")
    parser.add_argument("--carousel-style", default="", help="單獨指定社群輪播圖視覺風格")
    parser.add_argument("--infographic-style", default="", help="單獨指定資訊圖表視覺風格")
    parser.add_argument("--reels-style", default="", help="單獨指定 Reels 短影音視覺風格（供接棒 reels-clipper 使用）")

    args = parser.parse_args()

    load_env_file(AGENT_DIR / ".env")
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        print("❌ 找不到有效的 GEMINI_API_KEY！請先設定環境變數或在 alta_agent/.env 中填入。", file=sys.stderr)
        return 1

    cfg = json.loads((AGENT_DIR / "config.json").read_text(encoding="utf-8"))
    dictionary = json.loads((AGENT_DIR / "prompts" / "dictionary.json").read_text(encoding="utf-8"))

    # Apply CLI overrides onto cfg
    if args.model:
        cfg["whisper_model"] = args.model
    if args.proofread_model:
        cfg["proofread_model"] = args.proofread_model
    if args.creative_model:
        cfg["creative_model"] = args.creative_model
    if args.api_interval > 0:
        cfg["api_safe_interval_seconds"] = args.api_interval
    if args.no_proofread:
        cfg["enable_ai_proofread"] = False
    if args.no_smart_punct:
        cfg["smart_punctuation"] = False
    if args.keep_fillers:
        cfg["remove_filler_words"] = False
    if args.no_titles:
        cfg["generate_titles_and_chapters"] = False
    if args.no_blog:
        cfg["generate_blog_post"] = False
    if args.no_social:
        cfg["generate_social_posts"] = False
    if args.no_visual:
        cfg["generate_visual_prompts"] = False
    if args.series:
        cfg["blog_series_template"] = args.series
    if args.ep:
        cfg["ep_number"] = args.ep
    if args.yt_url:
        cfg["blog_youtube_url"] = args.yt_url
    if args.publish_at:
        cfg["publish_at"] = args.publish_at
    if args.pov:
        cfg["blog_pov"] = args.pov
    if args.length:
        cfg["blog_length"] = args.length
    if args.h2_style:
        cfg["blog_h2_style"] = args.h2_style
    if args.no_summary_table:
        cfg["blog_include_summary_table"] = False
    if args.no_blogger:
        cfg["blogger_enabled"] = False
    if args.blogger_publish:
        cfg["blogger_draft"] = False
    if args.hook_style:
        cfg["social_hook_style"] = args.hook_style
    if args.speaker_ref:
        cfg["speaker_ref"] = args.speaker_ref
    if args.mascot_ref:
        cfg["mascot_ref"] = args.mascot_ref
    if args.logo_ref:
        cfg["logo_ref"] = args.logo_ref
        if args.logo_ref.strip().lower() not in ("無", "none", ""):
            cfg["visual_include_logo"] = True
    if args.character:
        cfg["visual_character_desc"] = args.character
    if args.no_logo:
        cfg["visual_include_logo"] = False
    if args.visual_style:
        cfg["visual_style_preset"] = args.visual_style
        cfg.setdefault("visual_styles", {})["default"] = args.visual_style
    if args.yt_style:
        cfg.setdefault("visual_styles", {})["yt_thumb"] = args.yt_style
    if args.carousel_style:
        cfg.setdefault("visual_styles", {})["carousel"] = args.carousel_style
    if args.infographic_style:
        cfg.setdefault("visual_styles", {})["infographic"] = args.infographic_style
    if args.reels_style:
        cfg.setdefault("visual_styles", {})["reels"] = args.reels_style

    if args.terms:
        extra = [t.strip() for t in args.terms.split(",") if t.strip()]
        dictionary["positive_terms"] = list(dict.fromkeys((dictionary.get("positive_terms") or []) + extra))

    out_root = Path(args.out or cfg["output_dir"]).expanduser()
    src_str = args.source.strip()

    # Track 2: Assemble from AGY-authored creative JSON
    if args.stage == "assemble":
        state_file = resolve_stage1_state(src_str, out_root, args.stem)
        if not state_file:
            print(f"❌ 找不到第一階段暫存檔 (stage1_state.json)：{src_str}", file=sys.stderr)
            return 1
        stage1_state = json.loads(state_file.read_text(encoding="utf-8"))
        creative_file = state_file.parent / "agy_creative.json"
        if not creative_file.is_file():
            print(f"❌ 找不到 AGY 創作檔 (agy_creative.json)：{creative_file}", file=sys.stderr)
            return 1
        agy_creative = json.loads(creative_file.read_text(encoding="utf-8"))
        summary = run_assemble(stage1_state=stage1_state, agy_creative=agy_creative, cfg=cfg)
        print("\n=== SUMMARY_JSON ===")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    # Stage 2 shortcut
    if args.stage == "2":
        state_file = resolve_stage1_state(src_str, out_root, args.stem)
        if not state_file:
            print(f"❌ 找不到第一階段暫存檔 (stage1_state.json)：{src_str}", file=sys.stderr)
            return 1
        stage1_state = json.loads(state_file.read_text(encoding="utf-8"))
        chosen_title = args.title.strip()
        if not chosen_title and args.title_index > 0:
            for item in stage1_state.get("parsed_titles") or []:
                if item.get("index") == args.title_index:
                    chosen_title = item.get("title", "")
                    break
        summary = run_stage2(
            stage1_state=stage1_state,
            api_key=api_key,
            cfg=cfg,
            dictionary=dictionary,
            anchored_title=chosen_title,
            custom_cta=args.cta,
        )
        print("\n=== SUMMARY_JSON ===")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    # Stage 1 or All: ingest source & run ASR if needed
    work_tmp = AGENT_DIR / "work" / "tmp_dl"
    raw_data: dict = {}

    if is_youtube_url(src_str):
        media_path, yt_stem, yt_id = download_youtube_audio(src_str, work_tmp)
        stem = sanitize_stem(args.stem or yt_stem)
        asr_res = transcribe_with_mlx(
            media_path=media_path,
            model_size=cfg.get("whisper_model", "large-v3"),
            positive_terms=dictionary.get("positive_terms"),
            replace_rules=dictionary.get("replace_rules"),
            max_chars=int(cfg.get("max_subtitle_chars", 22)),
            max_seconds=float(cfg.get("max_subtitle_seconds", 6.0)),
            auto_split=bool(cfg.get("auto_split", True)),
            auto_punctuation=bool(cfg.get("auto_punctuation", False)),
            intro_music_seconds=float(cfg.get("intro_music_seconds", 0)),
        )
        raw_data = {**asr_res, "stem": stem, "youtube_id": yt_id, "youtube_url": src_str, "has_real_timestamps": True}
        shutil.rmtree(work_tmp, ignore_errors=True)
    else:
        src_path = Path(src_str).expanduser().resolve()
        if not src_path.is_file():
            print(f"❌ 找不到輸入檔案：{src_path}", file=sys.stderr)
            return 1
        stem = sanitize_stem(args.stem or src_path.stem)
        if src_path.suffix.lower() in TEXT_EXTS:
            print(f"📝 偵測到現成文稿（{src_path.name}），跳過語音辨識直接進入 AI 工作台...", flush=True)
            cues_tuples, converted_segs, rule_hits, has_real_ts, duration = parse_existing_text_or_srt(
                src_path.read_text(encoding="utf-8", errors="replace"),
                ext=src_path.suffix.lower(),
                replace_rules=dictionary.get("replace_rules"),
            )
            raw_data = {
                "stem": stem,
                "youtube_id": "",
                "youtube_url": "",
                "duration": duration,
                "segments": converted_segs,
                "cues": [{"start_ms": s, "end_ms": e, "text": t} for s, e, t in cues_tuples],
                "has_real_timestamps": has_real_ts,
                "rule_hits": rule_hits,
            }
        else:
            asr_res = transcribe_with_mlx(
                media_path=src_path,
                model_size=cfg.get("whisper_model", "large-v3"),
                positive_terms=dictionary.get("positive_terms"),
                replace_rules=dictionary.get("replace_rules"),
                max_chars=int(cfg.get("max_subtitle_chars", 22)),
                max_seconds=float(cfg.get("max_subtitle_seconds", 6.0)),
                auto_split=bool(cfg.get("auto_split", True)),
                auto_punctuation=bool(cfg.get("auto_punctuation", False)),
                intro_music_seconds=float(cfg.get("intro_music_seconds", 0)),
            )
            raw_data = {**asr_res, "stem": stem, "youtube_id": "", "youtube_url": "", "has_real_timestamps": True}

    episode_dir = out_root / stem
    stage1_state = run_stage1(
        stem=stem,
        raw_data=raw_data,
        out_dir=episode_dir,
        api_key=api_key,
        cfg=cfg,
        dictionary=dictionary,
        only_srt=args.only_srt,
    )

    if args.only_srt:
        print(f"✅ 僅產出字幕模式完成！已儲存：{stage1_state['srt_path']} 與 {stage1_state['txt_path']}", flush=True)
        return 0

    if args.stage == "1":
        print("\n=== STAGE1_TITLES_JSON ===")
        print(
            json.dumps(
                {
                    "stem": stem,
                    "out_dir": stage1_state["out_dir"],
                    "srt_path": stage1_state["srt_path"],
                    "txt_path": stage1_state["txt_path"],
                    "parsed_titles": stage1_state["parsed_titles"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    summary = run_stage2(
        stage1_state=stage1_state,
        api_key=api_key,
        cfg=cfg,
        dictionary=dictionary,
        anchored_title=args.title,
        custom_cta=args.cta,
    )
    print("\n=== SUMMARY_JSON ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
