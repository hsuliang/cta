#!/usr/bin/env python3
"""Render 5 Reels 9:16 PNG/JPG slides into an IG/FB-ready MP4 using FFmpeg.

Features:
- Auto-discovers 5 slides in <out_dir>/Reels/ (or <out_dir>/ matching Reels naming).
- Auto-reads exact per-slide durations from the episode's warroom HTML (or falls back
  to calculating durations from agy_creative.json Reels quote counts).
- 9:16 aspect-ratio guard: normal 9:16 slides get 2x supersampled center 1.00->1.02
  slow push-in; off-ratio slides use blur-padded fit so text is never cropped and emit
  a clear warning.
- Mixed 0.4s xfade transitions: zoomin -> smoothleft -> smoothleft -> fadeblack.
- Outputs H.264 yuv420p +faststart silent MP4 directly to <out_dir>/<stem>_Reels.mp4.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path


IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
DEFAULT_DURS = [4.0, 6.0, 6.5, 6.5, 5.0]
TRANSITIONS = ["zoomin", "smoothleft", "smoothleft", "fadeblack"]


def get_image_size(path: Path) -> tuple[int, int]:
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0:s=x",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    w_s, h_s = res.stdout.strip().split("x")
    return int(w_s), int(h_s)


def find_reels_images(out_dir: Path) -> list[Path]:
    reels_dir = out_dir / "Reels"
    candidates: list[Path] = []
    if reels_dir.is_dir():
        candidates = sorted(
            p for p in reels_dir.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS
        )
    if len(candidates) < 5:
        root_imgs = sorted(
            p
            for p in out_dir.iterdir()
            if p.is_file()
            and p.suffix.lower() in IMG_EXTS
            and (re.match(r"^\d+", p.stem) or re.search(r"[-_]\d+$", p.stem))
        )
        vertical = []
        for p in root_imgs:
            w, h = get_image_size(p)
            if h > w:
                vertical.append(p)
        if len(vertical) >= 5:
            candidates = vertical[:5]

    if len(candidates) != 5:
        raise SystemExit(
            f"❌ 找不到剛好 5 張 Reels 圖卡（目前在 {reels_dir} / {out_dir} 找到 {len(candidates)} 張）。"
        )
    return candidates


def read_durations(out_dir: Path) -> list[float]:
    # 1. Try reading from warroom HTML ("第1張 12字 → 4.0s")
    html_files = list(out_dir.glob("*_全媒體創作戰情室.html"))
    if html_files:
        txt = html_files[0].read_text(encoding="utf-8", errors="ignore")
        matches = re.findall(r"第\s*([1-5])\s*張[^→\n]{0,20}→\s*([0-9]+(?:\.[0-9]+)?)s", txt)
        if len(matches) >= 5:
            dur_map = {int(idx): float(sec) for idx, sec in matches[:5]}
            if all(i in dur_map for i in range(1, 6)):
                return [dur_map[i] for i in range(1, 6)]

    # 2. Fallback: estimate from agy_creative.json quote counts
    creative_file = out_dir / "_meta" / "agy_creative.json"
    if creative_file.exists():
        data = json.loads(creative_file.read_text(encoding="utf-8"))
        v = data.get("visual_md") or ""
        durs: list[float] = []
        for i in range(1, 6):
            m = re.search(rf"\[REELS_{i}_START\](.*?)\[REELS_{i}_END\]", v, re.S)
            if not m:
                return DEFAULT_DURS
            chars = sum(len(q) for q in re.findall(r"「([^」]+)」", m.group(1)))
            sec = round(max(3.5, min(7.0, 2.2 + chars * 0.16)) * 2) / 2
            durs.append(sec)
        return durs

    return DEFAULT_DURS


def render_reels(
    out_dir: Path,
    durs: list[float],
    td: float = 0.4,
    fps: int = 30,
    bgm: Path | None = None,
) -> Path:
    imgs = find_reels_images(out_dir)
    stem = out_dir.name
    out_mp4 = out_dir / f"{stem}_Reels.mp4"

    cmd = ["ffmpeg", "-y"]
    for img in imgs:
        cmd += ["-i", str(img)]
    if bgm:
        cmd += ["-stream_loop", "-1", "-i", str(bgm)]

    target_ratio = 9.0 / 16.0
    filters: list[str] = []
    warnings: list[str] = []

    for i, (img, d) in enumerate(zip(imgs, durs)):
        w, h = get_image_size(img)
        ratio = w / h
        frames = int(round(d * fps))
        if abs(ratio - target_ratio) / target_ratio > 0.12:
            warnings.append(
                f"⚠️ 第 {i+1} 張 ({img.name}) 尺寸 {w}x{h} 偏離 9:16，已自動改用不裁切毛玻璃補邊保護文字！"
            )
            # Blur background + centered contained foreground, then slow push-in
            filters.append(
                f"[{i}:v]split=2[bg{i}][fg{i}];"
                f"[bg{i}]scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,gblur=sigma=40[bgb{i}];"
                f"[fg{i}]scale=2160:3840:force_original_aspect_ratio=decrease[fgb{i}];"
                f"[bgb{i}][fgb{i}]overlay=(W-w)/2:(H-h)/2,setsar=1,"
                f"zoompan=z='1+0.02*(on/{frames})':d={frames}:"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps},"
                f"fps={fps},settb=AVTB,format=yuv420p[v{i}]"
            )
        else:
            filters.append(
                f"[{i}:v]scale=2160:3840:force_original_aspect_ratio=increase,"
                f"crop=2160:3840,setsar=1,"
                f"zoompan=z='1+0.02*(on/{frames})':d={frames}:"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps},"
                f"fps={fps},settb=AVTB,format=yuv420p[v{i}]"
            )

    offset = 0.0
    prev = "v0"
    for i, tr in enumerate(TRANSITIONS):
        offset = round(offset + durs[i] - td, 3)
        nxt = f"v{i+1}"
        out_lbl = f"xf{i+1}" if i < len(TRANSITIONS) - 1 else "vout"
        filters.append(
            f"[{prev}][{nxt}]xfade=transition={tr}:duration={td}:offset={offset}[{out_lbl}]"
        )
        prev = out_lbl

    total_est = round(sum(durs) - td * len(TRANSITIONS), 2)
    print(f"🎬 開始渲染 {out_mp4.name}（秒數：{durs}，預估總長：{total_est}s）")
    for warn in warnings:
        print(warn)

    cmd += ["-filter_complex", ";".join(filters), "-map", "[vout]"]
    if bgm:
        cmd += [
            "-map",
            f"{len(imgs)}:a",
            "-shortest",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-af",
            f"afade=t=out:st={max(0.0, total_est - 1.5)}:d=1.5",
        ]
    else:
        cmd += ["-an"]

    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print("❌ FFmpeg 錯誤：\n", res.stderr[-2000:], file=sys.stderr)
        raise SystemExit(res.returncode)

    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,pix_fmt,width,height,r_frame_rate",
            "-show_entries",
            "format=duration,size",
            "-of",
            "default=noprint_wrappers=1",
            str(out_mp4),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    print(f"✅ 渲染完成：{out_mp4}")
    print(probe.stdout.strip())
    return out_mp4


def main() -> None:
    ap = argparse.ArgumentParser(description="ALTA Reels 9:16 自動剪片工具 (FFmpeg)")
    ap.add_argument("out_dir", help="該集產出資料夾路徑（內含 Reels/ 5 張圖卡）")
    ap.add_argument("--durs", help="自訂 5 張秒數，逗號分隔（例如 4.0,6.5,6.5,6.5,5.0）")
    ap.add_argument("--bgm", help="選配：背景音樂檔案路徑（預設無音軌）")
    args = ap.parse_args()

    out_dir = Path(args.out_dir).expanduser().resolve()
    if not out_dir.is_dir():
        raise SystemExit(f"❌ 找不到資料夾：{out_dir}")

    if args.durs:
        durs = [float(x.strip()) for x in args.durs.split(",")]
        if len(durs) != 5:
            raise SystemExit("❌ --durs 必須提供剛好 5 個秒數")
    else:
        durs = read_durations(out_dir)

    bgm = Path(args.bgm).expanduser().resolve() if args.bgm else None
    render_reels(out_dir=out_dir, durs=durs, bgm=bgm)


if __name__ == "__main__":
    main()
