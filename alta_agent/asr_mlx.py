"""Apple Silicon MLX-Whisper ASR engine and media input helpers."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from subtitles import friendly_exports

MLX_MODEL_MAP = {
    "large-v3": "mlx-community/whisper-large-v3-mlx",
    "large-v3-turbo": "mlx-community/whisper-large-v3-turbo",
    "medium": "mlx-community/whisper-medium-mlx",
    "small": "mlx-community/whisper-small-mlx",
}


def find_bin(name: str) -> str:
    """Locate a CLI binary on PATH or common Homebrew locations."""
    found = shutil.which(name)
    if found:
        return found
    for prefix in ("/opt/homebrew/bin", "/usr/local/bin"):
        candidate = Path(prefix) / name
        if candidate.is_file():
            return str(candidate)
    raise FileNotFoundError(f"找不到 `{name}`，請先透過 Homebrew 安裝（brew install {name}）。")


def ensure_brew_on_path() -> None:
    """Ensure /opt/homebrew/bin is on PATH so mlx-whisper/yt-dlp can find ffmpeg."""
    hb = "/opt/homebrew/bin"
    cur = os.environ.get("PATH", "")
    if hb not in cur.split(os.pathsep) and Path(hb).is_dir():
        os.environ["PATH"] = f"{hb}{os.pathsep}{cur}" if cur else hb


def extract_youtube_id(url_or_id: str) -> str:
    s = (url_or_id or "").strip()
    if not s:
        return ""
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", s):
        return s
    for pat in (
        r"(?:v=|/v/|/embed/|/shorts/|/live/|youtu\.be/)([A-Za-z0-9_-]{11})",
        r"youtube\.com/watch\?.*?v=([A-Za-z0-9_-]{11})",
    ):
        m = re.search(pat, s)
        if m:
            return m.group(1)
    return ""


def sanitize_stem(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return cleaned or "轉錄結果"


def download_youtube_audio(url: str, work_dir: Path) -> tuple[Path, str, str]:
    """Download best audio from YouTube using yt-dlp. Returns (audio_path, stem, yt_id)."""
    ensure_brew_on_path()
    yt_dlp = find_bin("yt-dlp")
    yt_id = extract_youtube_id(url)
    work_dir.mkdir(parents=True, exist_ok=True)

    title_proc = subprocess.run(
        [yt_dlp, "--no-playlist", "--get-title", url],
        capture_output=True,
        text=True,
        check=True,
    )
    raw_title = (title_proc.stdout or "").strip().splitlines()[0] if title_proc.stdout else ""
    stem = sanitize_stem(raw_title or (f"YouTube_{yt_id}" if yt_id else "YouTube_轉錄"))

    out_tmpl = str(work_dir / f"{stem}.%(ext)s")
    print(f"📥 正在下載 YouTube 音軌：{stem}...", flush=True)
    subprocess.run(
        [
            yt_dlp,
            "--no-playlist",
            "-f",
            "bestaudio/best",
            "-x",
            "--audio-format",
            "m4a",
            "--audio-quality",
            "0",
            "-o",
            out_tmpl,
            url,
        ],
        check=True,
    )
    downloaded = sorted(work_dir.glob(f"{stem}.*"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not downloaded:
        raise RuntimeError("yt-dlp 下載完成但找不到音訊檔案。")
    return downloaded[0], stem, yt_id


def probe_duration_seconds(media_path: Path) -> float:
    """Probe media duration via ffprobe; returns 0.0 on failure."""
    try:
        ffprobe = find_bin("ffprobe")
        res = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(media_path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return max(1.0, float((res.stdout or "0").strip()))
    except Exception:
        return 0.0


def transcribe_with_mlx(
    media_path: Path,
    model_size: str = "large-v3",
    positive_terms: list[str] | None = None,
    replace_rules: list[dict] | None = None,
    max_chars: int = 22,
    max_seconds: float = 6.0,
    auto_split: bool = True,
    auto_punctuation: bool = False,
    intro_music_seconds: float = 0.0,
) -> dict:
    """Run MLX-Whisper on Apple Silicon and return normalized cues & segments."""
    ensure_brew_on_path()
    import mlx_whisper

    repo = MLX_MODEL_MAP.get(model_size, model_size)
    pos_list = positive_terms or []
    terms_hint = ("專有名詞參考：" + "、".join(pos_list[:25]) + "。") if pos_list else ""
    initial_prompt = "以下是臺灣繁體中文內容，請使用繁體中文輸出，包含常見標點符號。" + terms_hint

    print(f"🎙️ 正在使用 MLX-Whisper（{repo}）進行 Apple Silicon GPU 加速轉錄...", flush=True)
    result = mlx_whisper.transcribe(
        str(media_path),
        path_or_hf_repo=repo,
        language="zh",
        word_timestamps=True,
        initial_prompt=initial_prompt,
        condition_on_previous_text=False,
        verbose=False,
    )

    raw_segments = result.get("segments") or []
    duration = probe_duration_seconds(media_path)
    if duration <= 0.0 and raw_segments:
        duration = max(1.0, float(raw_segments[-1].get("end", 1.0)))
    duration = max(1.0, duration)

    rows = []
    for seg in raw_segments:
        start = max(0.0, float(seg.get("start", 0.0)))
        end = min(duration, max(start, float(seg.get("end", start))))
        text = (seg.get("text") or "").strip()
        if start >= end or not text:
            continue
        words = []
        for w in seg.get("words") or []:
            w_s = max(start, min(end, float(w.get("start", start))))
            w_e = max(start, min(end, float(w.get("end", end))))
            w_txt = str(w.get("word", ""))
            if w_s < w_e and w_txt:
                words.append({"start": w_s, "end": w_e, "word": w_txt})
        rows.append(
            {
                "start": start,
                "end": end,
                "avg_logprob": seg.get("avg_logprob"),
                "no_speech_prob": seg.get("no_speech_prob"),
                "text": text,
                "words": words,
            }
        )

    if not rows:
        raise RuntimeError("未辨識出任何語音內容，請確認影音檔案是否包含語音。")

    converted, outputs, timing_methods, cues, rule_hits = friendly_exports(
        rows,
        duration,
        split=auto_split,
        punctuation=auto_punctuation,
        max_chars=max_chars,
        max_seconds=max_seconds,
        intro_music_seconds=intro_music_seconds,
        replace_rules=replace_rules or [],
    )
    print(
        f"✅ MLX-Whisper 轉錄與字幕清洗完成：由 {len(rows)} 段原始語音切分為 {len(cues)} 句標準字幕，套用替換規則 {rule_hits} 處。",
        flush=True,
    )
    return {
        "asr_engine": "mlx_whisper",
        "model_id": repo,
        "duration": duration,
        "segments": converted,
        "outputs": outputs,
        "timing_methods": timing_methods,
        "cues": [{"start_ms": s, "end_ms": e, "text": t} for s, e, t in cues],
        "rule_hits": rule_hits,
    }
