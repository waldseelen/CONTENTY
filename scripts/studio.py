#!/usr/bin/env python3
"""studio.py — The personal workspace that the engine reads but never owns.

    studio/                 $CONTENTY_STUDIO, default <repo>/studio (ignored by Git)
    ├── PROFILE.md          who the creator is; read by agents before any creative work
    ├── <channel_id>/       channel.json (lock) + CHANNEL.md + assets/ + scripts/
    ├── jobs/<job_id>/      one video each ($STUDIO_JOBS overrides the location)
    └── .secrets/           OAuth client secret and per-channel tokens

This module is the single owner of those paths and of studio/channel creation.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import unicodedata
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = REPO_ROOT / "templates" / "studio"
RESERVED = ("jobs", ".secrets")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")
_TRANSLIT = str.maketrans({"ı": "i", "İ": "I", "ş": "s", "Ş": "S", "ğ": "g", "Ğ": "G", "ö": "o", "Ö": "O", "ü": "u", "Ü": "U", "ç": "c", "Ç": "C", "ß": "ss", "ø": "o", "Ø": "O", "æ": "ae", "Æ": "AE", "ł": "l", "Ł": "L"})


class StudioError(RuntimeError):
    """Studio layout problem. `code` is machine-readable; `message` is safe to show."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def studio_root() -> Path:
    """$CONTENTY_STUDIO, else the parent folder when it carries a `.contenty-studio` marker
    (engine embedded in a studio repository, e.g. as a submodule), else <repo>/studio."""
    env = os.environ.get("CONTENTY_STUDIO")
    if env:
        return Path(env)
    return REPO_ROOT.parent if (REPO_ROOT.parent / ".contenty-studio").is_file() else REPO_ROOT / "studio"


def jobs_root() -> Path:
    env = os.environ.get("STUDIO_JOBS")
    return Path(env) if env else studio_root() / "jobs"


def secret_path(path: Path) -> Path:
    """Relative secret paths (`.secrets/x_token.json`) resolve inside the studio, never inside the engine."""
    return path if path.is_absolute() else studio_root() / path


def slugify(text: str, limit: int = 40) -> str:
    """ASCII slug that keeps Turkish and other accented letters readable instead of dropping them."""
    folded = unicodedata.normalize("NFKD", text.strip().translate(_TRANSLIT)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "-", folded).strip("-").lower()[:limit].strip("-")


def profile_path() -> Path:
    return studio_root() / "PROFILE.md"


def channel_dir(channel_id: str) -> Path:
    return studio_root() / channel_id


def channel_lock(channel_id: str) -> Path:
    return channel_dir(channel_id) / "channel.json"


def list_channels() -> list[str]:
    root = studio_root()
    if not root.is_dir():
        return []
    return sorted(p.parent.name for p in root.glob("*/channel.json") if p.parent.name not in RESERVED)


def create_studio(name: str, about: str = "", language: str = "en") -> Path:
    """Create the studio folder and PROFILE.md. Never overwrites an existing profile."""
    root = studio_root()
    root.mkdir(parents=True, exist_ok=True)
    (root / "jobs").mkdir(exist_ok=True)
    profile = profile_path()
    if profile.exists():
        raise StudioError("STUDIO_EXISTS", f"{profile} already exists; edit it instead of re-running init.")
    text = (TEMPLATES / "PROFILE.md").read_text(encoding="utf-8")
    profile.write_text(
        text.replace("{{name}}", name.strip() or "Unnamed creator")
            .replace("{{about}}", about.strip() or "<!-- one or two sentences: who you are and what you make -->")
            .replace("{{language}}", language),
        encoding="utf-8",
    )
    return profile


def create_channel(channel_id: str, display_name: str, language: str, fmt: str,
                   tts_backend: str | None = None, voice: str | None = None) -> Path:
    """Create studio/<channel_id>/ from the template. `fmt` is 'faceless' or 'recorded'."""
    if not ID_RE.match(channel_id) or channel_id in RESERVED:
        raise StudioError("CHANNEL_ID_INVALID", f"'{channel_id}': use 2-40 lowercase letters, digits or dashes; not {RESERVED}.")
    if not studio_root().is_dir():
        raise StudioError("STUDIO_MISSING", f"{studio_root()} does not exist. Run `factory.py init` first.")
    target = channel_dir(channel_id)
    if (target / "channel.json").exists():
        raise StudioError("CHANNEL_EXISTS", f"{target} already holds a channel lock.")
    lock = json.loads((TEMPLATES / "channel" / "channel.template.json").read_text(encoding="utf-8"))
    lock.update({"channel_id": channel_id, "display_name": display_name.strip() or channel_id, "lang": language})
    lock["youtube"]["default_language"] = language
    lock["youtube"]["token_path"] = f".secrets/{channel_id}_token.json"
    if fmt == "faceless":
        if not tts_backend:
            raise StudioError("TTS_BACKEND_REQUIRED", "A faceless channel needs --tts-backend (kokoro, piper, chatterbox or edge).")
        lock["tts"] = {"backend": tts_backend, "voice": voice or "", "speed": 1.0}
        lock["youtube"]["contains_synthetic_media"] = True
    else:
        lock.pop("tts", None)
    for sub in ("assets", "scripts"):
        (target / sub).mkdir(parents=True, exist_ok=True)
    (target / "channel.json").write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = (TEMPLATES / "channel" / "CHANNEL.md").read_text(encoding="utf-8")
    (target / "CHANNEL.md").write_text(
        md.replace("{{display_name}}", lock["display_name"]).replace("{{channel_id}}", channel_id)
          .replace("{{format}}", fmt).replace("{{language}}", language),
        encoding="utf-8",
    )
    shutil.copyfile(TEMPLATES / "channel" / "STRATEGY.md", target / "STRATEGY.md")
    return target


def _ask(prompt: str, default: str = "") -> str:
    answer = input(f"{prompt}{f' [{default}]' if default else ''}: ").strip()
    return answer or default


def wizard_init(args) -> tuple[str, str, str]:
    """Fill missing init answers from the terminal. Agents pass flags instead (see skills/onboarding)."""
    name = args.name or _ask("Your name or creator name")
    about = args.about if args.about is not None else _ask("In one or two sentences: who are you and what do you want to make")
    language = args.language or _ask("Main language of your videos (en, tr, ...)", "en")
    return name, about, language


def wizard_channel(args) -> tuple[str, str, str, str, str | None, str | None]:
    channel_id = args.id or _ask("Short channel id (lowercase, dashes; becomes the folder name)")
    name = args.name or _ask("Channel display name", channel_id)
    language = args.language or _ask("Language", "en")
    fmt = args.format or _ask("Do you record yourself (recorded) or want slides + synthetic voice (faceless)", "recorded")
    backend = args.tts_backend or (_ask("Voice engine (kokoro, piper, chatterbox, edge)", "kokoro") if fmt == "faceless" else None)
    return channel_id, name, language, fmt, backend, args.voice
