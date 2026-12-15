#!/usr/bin/env python3
"""tts_local.py — Local TTS synthesizer emitting a per-segment manifest.json.

Backends (the channel lock `tts.backend` picks one; `auto` probes in this order and fails if none exist):
  - `chatterbox` : Local Chatterbox HTTP server (`CHATTERBOX_URL`). Upstream retired the project; use only if already running.
  - `piper`      : External `piper` CLI subprocess (GPL-3.0 kept out of process)
  - `kokoro`     : `kokoro` package or an OpenAI-compatible `KOKORO_URL` server (English; no Turkish voice upstream)
  - `edge`       : Online draft only; requires explicit `--allow-unofficial-online`

Usage:
  python scripts/tts_local.py segments.json --outdir 04-audio/tts --backend piper --voice tr_TR-fahrettin-medium.onnx --json
"""
from __future__ import annotations

import argparse
import http.client
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import wave
from pathlib import Path


def _load_segments(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8-sig").strip()
    if not raw:
        raise ValueError("Girdi metin/JSON bos.")
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
        if isinstance(data, dict):
            if isinstance(data.get("segments"), list):
                items = data["segments"]
            elif "text" in data:
                items = [data]
            else:
                raise ValueError("JSON sozlugu `segments` listesi icermelidir.")
        elif isinstance(data, list):
            items = data
        else:
            raise ValueError("JSON koku liste veya `segments` iceren nesne olmalidir.")
        segs = []
        for idx, item in enumerate(items, start=1):
            if isinstance(item, str):
                txt, sid = item.strip(), f"{idx:02d}-seg"
            elif isinstance(item, dict):
                txt = str(item.get("text") or "").strip()
                sid = str(item.get("id") or f"{idx:02d}-seg")
            else:
                raise ValueError(f"Gecersiz segment ogesi (satir {idx}).")
            if txt:
                segs.append({"id": sid, "text": txt})
        if not segs:
            raise ValueError("Islenecek gecerli segment bulunamadi.")
        return segs
    segs = [{"id": f"{idx:02d}-seg", "text": ln.strip()} for idx, ln in enumerate(raw.splitlines(), start=1) if ln.strip()]
    if not segs:
        raise ValueError("Islenecek gecerli metin satiri bulunamadi.")
    return segs


def _wav_info(path: Path) -> tuple[float, int]:
    try:
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate() or 24000
            return round(frames / rate, 3), rate
    except (wave.Error, EOFError):
        ffprobe = shutil.which("ffprobe")
        if ffprobe:
            res = subprocess.run(
                [ffprobe, "-v", "error", "-show_entries", "format=duration:stream=sample_rate", "-of", "json", str(path)],
                capture_output=True, text=True, check=False,
            )
            if res.returncode == 0:
                try:
                    d = json.loads(res.stdout)
                    dur = float(d.get("format", {}).get("duration") or 0.0)
                    sr = int((d.get("streams") or [{}])[0].get("sample_rate") or 24000)
                    if dur > 0:
                        return round(dur, 3), sr
                except (json.JSONDecodeError, ValueError, TypeError):
                    pass
        raise RuntimeError(f"Ses suresi olculemedi (bozuk dosya veya ffprobe eksik): {path.name}")


def _synth_chatterbox(text: str, out_wav: Path, base_url: str, lang: str, voice: str | None) -> None:
    url = f"{base_url.rstrip('/')}/tts"
    payload = {"text": text, "language": lang}
    if voice:
        payload["voice"] = voice
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            audio_bytes = resp.read()
        if not audio_bytes:
            raise RuntimeError(f"Chatterbox bos yanit dondu ({url}).")
        out_wav.write_bytes(audio_bytes)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:200]
        raise RuntimeError(f"Chatterbox HTTP {exc.code} ({url}): {body}") from exc
    except (urllib.error.URLError, TimeoutError, http.client.HTTPException, OSError) as exc:
        raise RuntimeError(f"Chatterbox sunucusuna ulasilamadi ({url}): {exc}") from exc


def _synth_piper(text: str, out_wav: Path, piper_bin: str, model_path: str) -> None:
    if not Path(model_path).is_file():
        raise RuntimeError(f"Piper ONNX ses modeli bulunamadi: {model_path}")
    # Strictly invoke external GPL-3.0 binary out-of-process
    res = subprocess.run(
        [piper_bin, "--model", model_path, "--output_file", str(out_wav)],
        input=text.encode("utf-8"),
        capture_output=True,
        check=False,
    )
    if res.returncode != 0 or not out_wav.is_file():
        err = res.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(err or f"piper cikis hatasi ({res.returncode})")


def _synth_kokoro(text: str, out_wav: Path, voice: str, lang: str, speed: float, kokoro_url: str | None) -> None:
    if kokoro_url:
        url = f"{kokoro_url.rstrip('/')}/v1/audio/speech"
        payload = {"model": "kokoro", "input": text, "voice": voice, "speed": speed, "response_format": "wav"}
        req = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
            if not data:
                raise RuntimeError(f"Kokoro server returned empty audio ({url}).")
            out_wav.write_bytes(data)
            return
        except (urllib.error.URLError, TimeoutError, http.client.HTTPException, OSError) as exc:
            raise RuntimeError(f"Kokoro HTTP server unreachable ({url}): {exc}") from exc

    if importlib.util.find_spec("kokoro") is None:
        raise RuntimeError("Kokoro backend requires `pip install kokoro soundfile` or KOKORO_URL env server.")
    import numpy as np  # type: ignore
    import soundfile as sf  # type: ignore
    from kokoro import KPipeline  # type: ignore

    lang_code = "b" if lang.lower().startswith("en-gb") else "a"
    pipe = KPipeline(lang_code=lang_code)
    chunks = [audio for _, _, audio in pipe(text, voice=voice, speed=speed)]
    if not chunks:
        raise RuntimeError("Kokoro returned no audio chunks.")
    sf.write(str(out_wav), np.concatenate(chunks), 24000)


def _synth_edge(text: str, out_mp3: Path, voice: str) -> None:
    edge_cli = shutil.which("edge-tts")
    if edge_cli:
        res = subprocess.run([edge_cli, "--voice", voice, "--text", text, "--write-media", str(out_mp3)], capture_output=True, text=True, check=False)
        if res.returncode == 0 and out_mp3.is_file():
            return
        raise RuntimeError(res.stderr.strip() or "edge-tts failed")
    if importlib.util.find_spec("edge_tts") is not None:
        import asyncio
        import edge_tts  # type: ignore

        asyncio.run(edge_tts.Communicate(text, voice).save(str(out_mp3)))
        return
    raise RuntimeError("edge-tts kurulu degil (`pip install edge-tts`).")


def _resolve_backend(requested: str, chatterbox_url: str) -> str:
    if requested != "auto":
        return requested
    try:
        with urllib.request.urlopen(f"{chatterbox_url.rstrip('/')}/health", timeout=1.5):
            return "chatterbox"
    except Exception:
        pass
    if os.environ.get("PIPER_BIN") or shutil.which("piper"):
        return "piper"
    if os.environ.get("KOKORO_URL") or importlib.util.find_spec("kokoro") is not None:
        return "kokoro"
    raise LookupError(
        "No TTS backend available. Install one from requirements-tts.txt or set `tts.backend` in channel.json / pass --backend."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Multi-backend local TTS runner emitting manifest.json")
    parser.add_argument("input", type=Path, help="Input JSON segments or plain-text script")
    parser.add_argument("--outdir", type=Path, required=True, help="Output directory for WAV/MP3 & manifest.json")
    parser.add_argument("--channel", type=Path, default=None, help="Optional locked channel.json config")
    parser.add_argument("--backend", choices=["auto", "chatterbox", "kokoro", "piper", "edge"], default=None)
    parser.add_argument("--lang", default=None, help="Language code (default: channel.lang or tr)")
    parser.add_argument("--voice", default=None, help="Voice name or Piper .onnx model path")
    parser.add_argument("--speed", type=float, default=None, help="Speech speed multiplier (e.g. 1.0)")
    parser.add_argument("--chatterbox-url", default=os.environ.get("CHATTERBOX_URL", "http://127.0.0.1:8004"))
    parser.add_argument("--kokoro-url", default=os.environ.get("KOKORO_URL"))
    parser.add_argument("--allow-unofficial-online", action="store_true", help="Explicit opt-in for unofficial Edge TTS draft backend")
    parser.add_argument("--dry-run", action="store_true", help="Validate inputs & emit planned manifest.json without audio synthesis")
    parser.add_argument("--json", action="store_true", help="Print manifest JSON")
    args = parser.parse_args()

    ch_data: dict = {}
    if args.channel is not None:
        ch_path = args.channel.resolve()
        if not ch_path.is_file():
            print(f"ERROR [CHANNEL_NOT_FOUND]: {ch_path}", file=sys.stderr)
            return 2
        ch_data = json.loads(ch_path.read_text(encoding="utf-8-sig"))
    ch_tts = ch_data.get("tts") or {}
    lang = args.lang or ch_data.get("lang") or "tr"
    req_backend = args.backend or ch_tts.get("backend") or "auto"
    voice = args.voice or ch_tts.get("voice")
    speed = args.speed if args.speed is not None else float(ch_tts.get("speed") or 1.0)

    if not args.input.is_file():
        print(f"ERROR [INPUT_NOT_FOUND]: {args.input}", file=sys.stderr)
        return 2

    try:
        backend = _resolve_backend(req_backend, args.chatterbox_url)
    except LookupError as exc:
        print(f"ERROR [NO_TTS_BACKEND]: {exc}", file=sys.stderr)
        return 2
    if backend == "edge" and not args.allow_unofficial_online:
        print("ERROR [UNOFFICIAL_BACKEND_LOCKED]: `edge` requires explicit `--allow-unofficial-online`.", file=sys.stderr)
        return 2

    warnings: list[str] = []
    if backend == "piper":
        piper_bin = os.environ.get("PIPER_BIN") or shutil.which("piper")
        if not voice:
            env_voice = os.environ.get("PIPER_VOICE_MODEL")
            if env_voice:
                voice = env_voice
            elif lang == "tr":
                voice = "tr_TR-fahrettin-medium.onnx"
            else:
                print(
                    f"ERROR [PIPER_VOICE_REQUIRED]: No --voice or PIPER_VOICE_MODEL specified for lang='{lang}'.",
                    file=sys.stderr,
                )
                return 2
        if "dfki" in voice.lower():
            warnings.append("LICENSE_WARN: `tr_TR-dfki-medium` is CC BY-NC-SA 4.0 (non-commercial); use CC0 models for commercial work.")
        if not args.dry_run and not piper_bin:
            print("ERROR [MISSING_PIPER_BIN]: `piper` binary not found in PATH or PIPER_BIN.", file=sys.stderr)
            return 2
    elif backend == "kokoro" and not voice:
        voice = "am_onyx"
    elif backend == "edge" and not voice:
        voice = "tr-TR-AhmetNeural" if lang == "tr" else "en-US-AndrewNeural"

    try:
        segs = _load_segments(args.input)
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR [INPUT_PARSE_FAILED]: {exc}", file=sys.stderr)
        return 2

    args.outdir.mkdir(parents=True, exist_ok=True)
    ext = "mp3" if backend == "edge" else "wav"
    cursor = 0.0
    sample_rate = 24000
    manifest_segs: list[dict] = []
    seen_ids: set[str] = set()

    try:
        for item in segs:
            base_id = "".join(c if (c.isalnum() or c in "-_") else "-" for c in item["id"]).strip("-") or "seg"
            safe_id = base_id
            suffix_n = 2
            while safe_id in seen_ids:
                safe_id = f"{base_id}_{suffix_n}"
                suffix_n += 1
            seen_ids.add(safe_id)
            out_file = args.outdir / f"{safe_id}.{ext}"
            if args.dry_run:
                dur = round(max(0.8, len(item["text"]) / (14.0 * max(speed, 0.5))), 3)
            else:
                if backend == "chatterbox":
                    _synth_chatterbox(item["text"], out_file, args.chatterbox_url, lang, voice)
                elif backend == "kokoro":
                    _synth_kokoro(item["text"], out_file, str(voice), lang, speed, args.kokoro_url)
                elif backend == "piper":
                    _synth_piper(item["text"], out_file, str(piper_bin), str(voice))
                else:
                    _synth_edge(item["text"], out_file, str(voice))
                dur, sample_rate = _wav_info(out_file)
            manifest_segs.append({
                "id": safe_id,
                "file": out_file.name,
                "start": round(cursor, 3),
                "end": round(cursor + dur, 3),
                "duration": dur,
                "text": item["text"],
            })
            cursor += dur
    except RuntimeError as exc:
        print(f"ERROR [TTS_SYNTH_FAILED]: {exc}", file=sys.stderr)
        return 2

    manifest = {
        "backend": backend,
        "lang": lang,
        "voice": voice,
        "speed": speed,
        "dry_run": args.dry_run,
        "sample_rate": sample_rate,
        "duration": round(cursor, 3),
        "warnings": warnings,
        "segments": manifest_segs,
    }
    manifest_path = args.outdir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    else:
        for w in warnings:
            print(f"UYARI: {w}", file=sys.stderr)
        print(f"TTS manifest hazir ({len(manifest_segs)} parca, {manifest['duration']}s, backend={backend}): {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
