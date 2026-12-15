#!/usr/bin/env python3
"""publish_adapter.py — Fail-closed downstream publishing adapter for `07-publish/`.

Reads `publish-manifest.json`, enforces `all_gates_passed == true` AND
`director_approved == true`, and emits draft/private-only plans (dry-run by default).

Usage:
  python scripts/publish_adapter.py <manifest_or_job_dir> [--adapter all|youtube|postiz|x|instagram] [--execute] [--json]
"""
from __future__ import annotations

import argparse
import json
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)


def _resolve_manifest(target: Path) -> tuple[Path, Path]:
    if target.is_file():
        return target, target.parent.resolve()
    if (target / "publish-manifest.json").is_file():
        m = target / "publish-manifest.json"
        return m, target.resolve()
    if (target / "07-publish" / "publish-manifest.json").is_file():
        m = target / "07-publish" / "publish-manifest.json"
        return m, (target / "07-publish").resolve()
    raise FileNotFoundError(f"publish-manifest.json bulunamadi: {target}")


def _safe_pub_file(pub_dir: Path, rel: str | None) -> Path | None:
    if not rel or not isinstance(rel, str):
        return None
    stripped = rel.strip()
    if not stripped or stripped in (".", ".."):
        return None
    try:
        resolved = (pub_dir / stripped).resolve()
        resolved.relative_to(pub_dir.resolve())
        return resolved
    except (ValueError, OSError, RuntimeError):
        return None


def _as_dict_list(val: object) -> list[dict]:
    return [item for item in val if isinstance(item, dict)] if isinstance(val, list) else []


def _collect_artifact_paths(artifacts: dict) -> list[str]:
    paths: list[str] = []
    yt = artifacts.get("youtube_long")
    if isinstance(yt, dict):
        for k in ("video", "captions_srt", "chapters", "metadata"):
            if yt.get(k):
                paths.append(str(yt[k]))
        if isinstance(yt.get("thumbnails"), list):
            paths.extend(str(t) for t in yt["thumbnails"] if t)
    for v in _as_dict_list(artifacts.get("vertical_clips")):
        for k in ("video", "ass_subtitles"):
            if v.get(k):
                paths.append(str(v[k]))
    for c in _as_dict_list(artifacts.get("instagram_carousels")):
        if isinstance(c.get("slides"), list):
            paths.extend(str(s) for s in c["slides"] if s)
        for k in ("contact_sheet", "caption_file", "alt_text_file"):
            if c.get(k):
                paths.append(str(c[k]))
    for x in _as_dict_list(artifacts.get("x_posts")):
        if x.get("markdown"):
            paths.append(str(x["markdown"]))
        if isinstance(x.get("cards"), list):
            paths.extend(str(card) for card in x["cards"] if card)
    if artifacts.get("companion_site"):
        paths.append(str(artifacts["companion_site"]))
    return paths


def validate_gate(manifest: object, pub_dir: Path, manifest_path: Path) -> list[str]:
    failures: list[str] = []
    if manifest_path.is_symlink():
        failures.append("Guvenlik ihlali: publish-manifest.json sembolik bag olamaz.")
    if not isinstance(manifest, dict):
        return ["publish-manifest.json koku JSON nesnesi (dict) olmalidir."]
    sv = manifest.get("schema_version")
    if not isinstance(sv, str) or not sv.strip():
        failures.append("publish-manifest.json icinde gecerli schema_version eksik.")
    qc = manifest.get("qc_summary")
    if not isinstance(qc, dict):
        failures.append("publish-manifest.json icinde qc_summary nesnesi eksik.")
        qc = {}
    if qc.get("all_gates_passed") is not True:
        failures.append("QC kapilari gecilmedi (`qc_summary.all_gates_passed != true`).")
    if qc.get("director_approved") is not True:
        failures.append("Yonetmen onayi yok (`qc_summary.director_approved != true`).")

    artifacts = manifest.get("artifacts")
    if artifacts is not None and not isinstance(artifacts, dict):
        failures.append("publish-manifest.json icinde artifacts nesnesi gecersiz.")
        return failures
    for rel in _collect_artifact_paths(artifacts or {}):
        safe = _safe_pub_file(pub_dir, rel)
        if safe is None:
            failures.append(f"Guvenlik ihlali — 07-publish disi veya gecersiz yol: {rel}")
        elif not safe.is_file():
            failures.append(f"Eksik manifest dosyasi: {rel}")
    return failures


def _strip_comments(text: str) -> str:
    return COMMENT_RE.sub("", text).strip()


def _read_text(pub_dir: Path, rel: str | None) -> str:
    p = _safe_pub_file(pub_dir, rel)
    if not p or not p.is_file():
        return ""
    return _strip_comments(p.read_text(encoding="utf-8-sig", errors="replace"))


def _parse_yt_title(meta_text: str, project: str) -> str:
    m = re.search(r"\*\*Title:\*\*[ \t]*([^\r\n]+)", meta_text)
    title = m.group(1).strip() if m else ""
    return title or project


def build_youtube_plan(
    manifest: dict, pub_dir: Path, yt_extra: dict | None = None, channel_path: Path | None = None
) -> dict | None:
    yt = (manifest.get("artifacts") or {}).get("youtube_long")
    if not isinstance(yt, dict):
        return None
    vid = _safe_pub_file(pub_dir, yt.get("video"))
    if not vid:
        return None
    extra = yt_extra or {}
    meta_text = _read_text(pub_dir, yt.get("metadata"))
    title = _parse_yt_title(meta_text, str(manifest.get("project", "video")))
    srt_p = _safe_pub_file(pub_dir, yt.get("captions_srt"))
    thumbs = [p for t in (yt.get("thumbnails") or []) if (p := _safe_pub_file(pub_dir, str(t)))]

    upload_args: dict = {
        "file": str(vid),
        "title": title,
        "description": meta_text,
        "privacy_status": "private",
        "notify_subscribers": bool(extra.get("notify_subscribers", False)),
        "category_id": str(extra.get("category_id", "27")),
        "default_language": str(extra.get("default_language", "en")),
        "made_for_kids": bool(extra.get("made_for_kids", False)),
        "contains_synthetic_media": bool(extra.get("contains_synthetic_media", False)),
    }
    if extra.get("publish_at"):
        upload_args["publish_at"] = str(extra["publish_at"])
    if extra.get("tags"):
        upload_args["tags"] = extra["tags"]

    cli_cmd = [
        sys.executable, str(Path(__file__).resolve().parent / "yt_upload.py"),
        "--video", str(vid), "--title", title,
        "--description", str(_safe_pub_file(pub_dir, yt.get("metadata")) or ""),
        "--category-id", upload_args["category_id"], "--lang", upload_args["default_language"],
    ]
    if channel_path is not None:
        cli_cmd.extend(["--channel", str(channel_path.resolve())])
    for flag, key in (("--notify-subscribers", "notify_subscribers"), ("--made-for-kids", "made_for_kids"), ("--synthetic-media", "contains_synthetic_media")):
        if upload_args[key]:
            cli_cmd.append(flag)
    if upload_args.get("publish_at"):
        cli_cmd.extend(["--publish-at", upload_args["publish_at"]])
    if upload_args.get("tags"):
        tags_val = ",".join(upload_args["tags"]) if isinstance(upload_args["tags"], list) else str(upload_args["tags"])
        cli_cmd.extend(["--tags", tags_val])
    if thumbs:
        cli_cmd.extend(["--thumbnail", str(thumbs[0])])
    if srt_p:
        cli_cmd.extend(["--captions", str(srt_p)])

    calls = [{"mcp_server": "youtube-uploader", "tool": "upload_video", "args": upload_args}]
    if srt_p or thumbs:
        upd: dict = {"video_id": "<FROM_UPLOAD_VIDEO>", "privacy_status": "private"}
        if srt_p:
            upd["captions_file"] = str(srt_p)
        if thumbs:
            upd["thumbnail_file"] = str(thumbs[0])
        calls.append({"mcp_server": "youtube-uploader", "tool": "update_video", "args": upd})
    return {
        "adapter": "youtube",
        "mode": "python_uploader",
        "privacy_locked": "private",
        "cli_command": cli_cmd,
        "calls": calls,
    }


def build_postiz_plan(manifest: dict, pub_dir: Path) -> dict | None:
    arts = manifest.get("artifacts") or {}
    cmds: list[list[str]] = []
    for clip in _as_dict_list(arts.get("vertical_clips")):
        cpath = _safe_pub_file(pub_dir, clip.get("video"))
        if cpath:
            label = str(clip.get("id") or manifest.get("project") or "short")
            cmds.append(["postiz", "posts:create", "-t", "draft", "--media", str(cpath), f"--content={label}"])
    for car in _as_dict_list(arts.get("instagram_carousels")):
        cap = _read_text(pub_dir, car.get("caption_file")) or str(car.get("id") or "carousel")
        cmd = ["postiz", "posts:create", "-t", "draft", f"--content={cap}"]
        for s in car.get("slides") or []:
            sp = _safe_pub_file(pub_dir, str(s))
            if sp:
                cmd.extend(["--media", str(sp)])
        cmds.append(cmd)
    for xp in _as_dict_list(arts.get("x_posts")):
        thread_txt = _read_text(pub_dir, xp.get("markdown"))
        if thread_txt:
            first_post = re.split(r"\n\s*---\s*\n", thread_txt)[0].strip()
            cmd = ["postiz", "posts:create", "-t", "draft", f"--content={first_post}"]
            for c in xp.get("cards") or []:
                if not str(c).lower().endswith("contact_sheet.png"):
                    cp = _safe_pub_file(pub_dir, str(c))
                    if cp:
                        cmd.extend(["--media", str(cp)])
            cmds.append(cmd)
    return {"adapter": "postiz", "mode": "cli_draft_only", "commands": cmds} if cmds else None


def build_x_plan(manifest: dict, pub_dir: Path) -> dict | None:
    calls: list[dict] = []
    for xp in _as_dict_list((manifest.get("artifacts") or {}).get("x_posts")):
        raw = _read_text(pub_dir, xp.get("markdown"))
        posts = [p.strip() for p in re.split(r"\n\s*---\s*\n", raw) if p.strip()] if raw else []
        cards = [
            str(cp)
            for c in (xp.get("cards") or [])
            if not str(c).lower().endswith("contact_sheet.png") and (cp := _safe_pub_file(pub_dir, str(c)))
        ]
        for idx, text in enumerate(posts, start=1):
            tool = "create_tweet" if idx == 1 else "reply_to_tweet"
            args: dict = {"text": text}
            if idx == 1 and cards:
                args["media_paths"] = cards[:4]
                args["media_auth_note"] = "Requires OAuth 2.0 v2 media upload (DataWhisker/x-mcp-server)"
            if idx > 1:
                args["reply_to_tweet_id"] = f"<TWEET_ID_{idx - 1}>"
            calls.append({"mcp_server": "x-mcp-server", "tool": tool, "args": args})
    return {"adapter": "x", "mode": "mcp_plan", "calls": calls} if calls else None


def build_instagram_plan(manifest: dict, pub_dir: Path) -> dict | None:
    arts = manifest.get("artifacts") or {}
    calls: list[dict] = []
    cars = _as_dict_list(arts.get("instagram_carousels"))
    clips = [c for c in _as_dict_list(arts.get("vertical_clips")) if _safe_pub_file(pub_dir, c.get("video"))]
    if cars or clips:
        calls.append({"mcp_server": "instagram-mcp", "tool": "get_content_publishing_limit", "args": {}})
    for car in cars:
        slides = [str(sp) for s in (car.get("slides") or []) if (sp := _safe_pub_file(pub_dir, str(s)))]
        if slides:
            calls.append({
                "mcp_server": "instagram-mcp",
                "tool": "publish_carousel",
                "args": {
                    "caption": _read_text(pub_dir, car.get("caption_file")),
                    "local_slides": slides,
                    "requires_https_staging": True,
                },
            })
    for clip in clips:
        vp = _safe_pub_file(pub_dir, clip.get("video"))
        if vp:
            calls.append({
                "mcp_server": "instagram-mcp",
                "tool": "publish_reel",
                "args": {"local_video": str(vp), "requires_https_staging": True},
            })
    return {"adapter": "instagram", "mode": "mcp_plan", "calls": calls} if calls else None


def _execute_postiz(postiz_plan: dict, executed: list[dict]) -> str | None:
    postiz_bin = shutil.which("postiz")
    if not postiz_bin:
        return "`--execute` icin `postiz` CLI PATH icinde bulunamadi."
    if platform.system() == "Windows" and postiz_bin.lower().endswith(".ps1"):
        return f"Windows .ps1 shim dogrudan calistirilamaz: {postiz_bin}"
    is_win_batch = platform.system() == "Windows" and postiz_bin.lower().endswith((".cmd", ".bat"))
    for cmd in postiz_plan["commands"]:
        argv = [arg.replace("\r\n", " ").replace("\n", " ") if is_win_batch else arg for arg in cmd[1:]]
        res = subprocess.run(
            [postiz_bin, *argv],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        executed.append({"cmd": [postiz_bin, *argv], "returncode": res.returncode, "stdout": res.stdout.strip()[:300]})
        if res.returncode != 0:
            return f"postiz cikis kodu {res.returncode}: {res.stderr.strip()}"
    return None


def _execute_youtube(yt_plan: dict, executed: list[dict]) -> str | None:
    cmd = yt_plan.get("cli_command")
    if not cmd:
        return "Missing yt_upload.py cli_command in youtube plan."
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    executed.append({"cmd": cmd, "returncode": res.returncode, "stdout": res.stdout.strip()[:400]})
    if res.returncode != 0:
        return f"yt_upload.py exited {res.returncode}: {res.stderr.strip()}"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Fail-closed downstream publish adapter (draft/private only)")
    parser.add_argument("target", type=Path, help="publish-manifest.json or project directory")
    parser.add_argument("--adapter", choices=["all", "youtube", "postiz", "x", "instagram"], default="all")
    parser.add_argument("--channel", type=Path, default=None, help="Optional locked channel.json config")
    parser.add_argument("--publish-at", default=None, help="Optional ISO-8601 schedule timestamp for YouTube private upload")
    parser.add_argument("--tags", default="", help="Optional comma-separated YouTube tags")
    parser.add_argument("--use-python-uploader", action="store_true", help="Execute YouTube upload via yt_upload.py")
    parser.add_argument("--execute", action="store_true", help="Execute supported CLI draft commands (default: dry-run)")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args()

    try:
        manifest_path, pub_dir = _resolve_manifest(args.target)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (FileNotFoundError, json.JSONDecodeError, OSError) as exc:
        print(json.dumps({"blocked": True, "error": str(exc)}, ensure_ascii=False) if args.json else f"ERROR: {exc}", file=sys.stderr)
        return 2

    yt_extra: dict = {}
    channel_resolved: Path | None = None
    if args.channel is not None:
        channel_resolved = args.channel.resolve()
        if not channel_resolved.is_file():
            print(json.dumps({"blocked": True, "error": f"Channel not found: {channel_resolved}"}) if args.json else f"ERROR: Channel not found: {channel_resolved}", file=sys.stderr)
            return 2
        ch_data = json.loads(channel_resolved.read_text(encoding="utf-8-sig"))
        yt_extra.update(ch_data.get("youtube") or {})
    if args.publish_at:
        yt_extra["publish_at"] = args.publish_at
    if args.tags:
        yt_extra["tags"] = args.tags

    failures = validate_gate(manifest, pub_dir, manifest_path)
    if failures:
        payload = {"blocked": True, "mode": "dry_run", "manifest": str(manifest_path), "failures": failures}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("PUBLISH BLOCKED (Fail-Closed):", file=sys.stderr)
            for f in failures:
                print(f"  - {f}", file=sys.stderr)
        return 1

    plans: list[dict] = []
    if args.adapter in ("all", "youtube"):
        yp = build_youtube_plan(manifest, pub_dir, yt_extra, channel_resolved)
        if yp is not None:
            plans.append(yp)
    for name, fn in (("postiz", build_postiz_plan), ("x", build_x_plan), ("instagram", build_instagram_plan)):
        if args.adapter in ("all", name):
            p = fn(manifest, pub_dir)
            if p is not None:
                plans.append(p)

    executed: list[dict] = []
    if args.execute:
        yt_plan = next((p for p in plans if p["adapter"] == "youtube"), None)
        if yt_plan and (args.adapter == "youtube" or args.use_python_uploader):
            err = _execute_youtube(yt_plan, executed)
            if err:
                err_payload = {"blocked": True, "mode": "execute", "error": err, "executed_cli": executed}
                print(json.dumps(err_payload, ensure_ascii=False, indent=2) if args.json else f"ERROR: {err}", file=sys.stderr)
                return 2
        postiz_plan = next((p for p in plans if p["adapter"] == "postiz"), None)
        if postiz_plan:
            err = _execute_postiz(postiz_plan, executed)
            if err:
                err_payload = {"blocked": True, "mode": "execute", "error": err, "executed_cli": executed}
                print(json.dumps(err_payload, ensure_ascii=False, indent=2) if args.json else f"ERROR: {err}", file=sys.stderr)
                return 2

    payload = {
        "blocked": False,
        "mode": "execute" if args.execute else "dry_run",
        "manifest": str(manifest_path),
        "plans": plans,
        "executed_cli": executed,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Adapter plani hazir (mode={payload['mode']}, {len(plans)} hedef).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
