"""Load optional user-local configuration without hardcoding personal paths.

Lookup order:
  1. ALTA_LOCAL_CONFIG env var (if set)
  2. alta_agent/local_config.json (gitignored, user-specific)
  3. alta_agent/local_config.example.json (repo defaults)
  4. Built-in workspace-relative defaults
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


AGENT_DIR = Path(__file__).resolve().parent
REPO_ROOT = AGENT_DIR.parent

BUILTIN_DEFAULTS: dict[str, Any] = {
    "output_root": "./output",
    "inbox_dir": "./00_待處理素材",
    "character_refs_dir": "./00_待處理素材/角色母版",
    "bgm_dir": "./00_待處理素材/BGM",
    "archive_dir": "./achieve",
    "default_mascot_ref": "無",
    "image_api": {
        "default_model": "gemini-3.1-flash-image-preview",
        "default_size": "1K",
    },
    "chatgpt_projects": {},
}


def load_local_config(config_path: Path | None = None) -> dict[str, Any]:
    cfg = dict(BUILTIN_DEFAULTS)
    candidates: list[Path] = []
    if config_path is not None:
        candidates.append(config_path)
    else:
        env_p = os.environ.get("ALTA_LOCAL_CONFIG", "").strip()
        if env_p:
            candidates.append(Path(env_p).expanduser())
        candidates.append(AGENT_DIR / "local_config.json")
        candidates.append(AGENT_DIR / "local_config.example.json")

    for p in candidates:
        if p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    cfg.update(data)
                break
            except (OSError, json.JSONDecodeError):
                continue
    return cfg


def resolve_cfg_path(cfg: dict[str, Any], key: str, fallback: str) -> Path:
    raw = str(cfg.get(key) or fallback).strip()
    p = Path(raw).expanduser()
    return p if p.is_absolute() else (REPO_ROOT / p).resolve()
