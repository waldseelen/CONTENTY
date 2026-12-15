#!/usr/bin/env python3
"""yt_upload.py — Fail-closed YouTube Data API v3 resumable uploader (private-locked).

Safety invariants:
  - Always sets status.privacyStatus = "private" (never public).
  - Always sets paidProductPlacementDetails.hasPaidProductPlacement = False.
  - Supports publishAt, notifySubscribers (default False), containsSyntheticMedia,
    tags, categoryId, defaultLanguage, selfDeclaredMadeForKids, thumbnail (<2MB),
    SRT captions, and playlist assignment.
  - --dry-run requires zero external Google libraries and prints exact API payloads.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio import secret_path

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]
MAX_THUMB_BYTES = 2 * 1024 * 1024


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _resolve_description(raw: str | None) -> str:
    if not raw:
        return ""
    p = Path(raw)
    text = p.read_text(encoding="utf-8-sig", errors="replace") if p.is_file() else raw
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    cleaned_lines: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if s == "# YouTube Metadata" or re.match(r"^-\s*\*\*(Title|Thumbnail Text|Privacy Default):\*\*", s):
            continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines).strip()


def build_request_body(args: argparse.Namespace, ch_data: dict) -> dict:
    ch_yt = ch_data.get("youtube") or {}
    lang = args.lang or ch_yt.get("default_language") or ch_data.get("lang") or "en"
    category_id = args.category_id or ch_yt.get("category_id") or "27"
    made_for_kids = args.made_for_kids or bool(ch_yt.get("made_for_kids", False))
    synthetic = args.synthetic_media or bool(ch_yt.get("contains_synthetic_media", False))
    tags = [t.strip() for t in (args.tags or "").split(",") if t.strip()]

    title = args.title.strip()
    if not title:
        raise ValueError("Title cannot be empty.")

    snippet: dict = {
        "title": title[:100],
        "description": _resolve_description(args.description),
        "categoryId": str(category_id),
        "defaultLanguage": lang,
    }
    if tags:
        snippet["tags"] = tags

    status: dict = {
        "privacyStatus": "private",
        "selfDeclaredMadeForKids": bool(made_for_kids),
    }
    if args.publish_at:
        pub_raw = args.publish_at.strip()
        dt.datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
        status["publishAt"] = pub_raw
    if synthetic:
        status["containsSyntheticMedia"] = True

    return {
        "snippet": snippet,
        "status": status,
        "paidProductPlacementDetails": {"hasPaidProductPlacement": False},
    }


def _get_credentials(token_path: Path, secrets_path: Path):
    try:
        from google.auth.transport.requests import Request  # type: ignore
        from google.oauth2.credentials import Credentials  # type: ignore
        from google_auth_oauthlib.flow import InstalledAppFlow  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "Missing Google API packages. Run: pip install google-api-python-client google-auth-oauthlib"
        ) from exc

    creds = None
    if token_path.is_file():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not secrets_path.is_file():
                raise RuntimeError(f"OAuth client secrets not found: {secrets_path}")
            flow = InstalledAppFlow.from_client_secrets_file(str(secrets_path), SCOPES)
            creds = flow.run_local_server(port=0)
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds


def _execute_upload(args: argparse.Namespace, body: dict, notify_subs: bool, token_path: Path, secrets_path: Path) -> dict:
    try:
        from googleapiclient.discovery import build  # type: ignore
        from googleapiclient.http import MediaFileUpload  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "Missing Google API packages. Run: pip install google-api-python-client google-auth-oauthlib"
        ) from exc

    creds = _get_credentials(token_path, secrets_path)
    youtube = build("youtube", "v3", credentials=creds)

    media = MediaFileUpload(str(args.video.resolve()), chunksize=8 * 1024 * 1024, resumable=True)
    req = youtube.videos().insert(
        part="snippet,status,paidProductPlacementDetails",
        body=body,
        notifySubscribers=notify_subs,
        media_body=media,
    )
    response = None
    while response is None:
        _, response = req.next_chunk()
    video_id = response["id"]

    extras: dict = {}
    if args.thumbnail:
        t_media = MediaFileUpload(str(args.thumbnail.resolve()))
        youtube.thumbnails().set(videoId=video_id, media_body=t_media).execute()
        extras["thumbnail_uploaded"] = True

    if args.captions:
        cap_lang = body["snippet"].get("defaultLanguage") or "en"
        c_media = MediaFileUpload(str(args.captions.resolve()), mimetype="application/octet-stream")
        youtube.captions().insert(
            part="snippet",
            body={"snippet": {"videoId": video_id, "language": cap_lang, "name": cap_lang.upper(), "isDraft": False}},
            media_body=c_media,
        ).execute()
        extras["captions_uploaded"] = True

    if args.playlist_id:
        youtube.playlistItems().insert(
            part="snippet",
            body={
                "snippet": {
                    "playlistId": args.playlist_id.strip(),
                    "resourceId": {"kind": "youtube#video", "videoId": video_id},
                }
            },
        ).execute()
        extras["playlist_id"] = args.playlist_id.strip()

    return {"uploaded": True, "video_id": video_id, "privacyStatus": "private", **extras}


def main() -> int:
    parser = argparse.ArgumentParser(description="CONTENTY YouTube Data API v3 Resumable Uploader (private-locked)")
    parser.add_argument("--video", type=Path, required=True, help="Path to MP4 video file")
    parser.add_argument("--title", required=True, help="YouTube video title (max 100 chars)")
    parser.add_argument("--description", default="", help="Description text or path to .md/.txt file")
    parser.add_argument("--channel", type=Path, default=None, help="Optional locked channel.json config")
    parser.add_argument("--token", type=Path, default=None, help="Per-channel OAuth token.json path")
    parser.add_argument("--client-secrets", type=Path, default=Path(".secrets/client_secret.json"))
    parser.add_argument("--publish-at", default=None, help="Optional ISO-8601 schedule timestamp (requires private)")
    parser.add_argument("--notify-subscribers", action="store_true", help="Notify subscribers (default: false)")
    parser.add_argument("--tags", default="", help="Comma-separated tags")
    parser.add_argument("--category-id", default=None, help="YouTube categoryId (default: 27)")
    parser.add_argument("--lang", default=None, help="Default language code (e.g. en, tr)")
    parser.add_argument("--made-for-kids", action="store_true", help="Mark selfDeclaredMadeForKids=true")
    parser.add_argument("--synthetic-media", action="store_true", help="Set containsSyntheticMedia=true")
    parser.add_argument("--thumbnail", type=Path, default=None, help="Thumbnail image path (<2 MB)")
    parser.add_argument("--captions", type=Path, default=None, help="SRT captions file path")
    parser.add_argument("--playlist-id", default=None, help="Optional playlist ID")
    parser.add_argument("--dry-run", action="store_true", help="Print exact API request payload without uploading")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args()

    video_path = args.video.resolve()
    if not video_path.is_file():
        print(f"ERROR [VIDEO_NOT_FOUND]: {video_path}", file=sys.stderr)
        return 2

    if args.thumbnail is not None:
        tpath = args.thumbnail.resolve()
        if not tpath.is_file():
            print(f"ERROR [THUMBNAIL_NOT_FOUND]: {tpath}", file=sys.stderr)
            return 2
        if tpath.stat().st_size > MAX_THUMB_BYTES:
            print(f"ERROR [THUMBNAIL_TOO_LARGE]: {tpath.stat().st_size} bytes > 2MB", file=sys.stderr)
            return 2

    if args.captions is not None and not args.captions.resolve().is_file():
        print(f"ERROR [CAPTIONS_NOT_FOUND]: {args.captions}", file=sys.stderr)
        return 2

    ch_data: dict = {}
    if args.channel is not None:
        cpath = args.channel.resolve()
        if not cpath.is_file():
            print(f"ERROR [CHANNEL_NOT_FOUND]: {cpath}", file=sys.stderr)
            return 2
        ch_data = _load_json(cpath)

    ch_yt = ch_data.get("youtube") or {}
    notify_subs = bool(args.notify_subscribers or ch_yt.get("notify_subscribers", False))
    token_path = secret_path(args.token or Path(str(ch_yt.get("token_path") or ".secrets/youtube_token.json")))
    args.client_secrets = secret_path(args.client_secrets)
    try:
        body = build_request_body(args, ch_data)
    except ValueError as exc:
        print(f"ERROR [INVALID_INPUT]: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        payload = {
            "dry_run": True,
            "video": str(video_path),
            "notifySubscribers": notify_subs,
            "token_path": str(token_path),
            "thumbnail": str(args.thumbnail) if args.thumbnail else None,
            "captions": str(args.captions) if args.captions else None,
            "playlist_id": args.playlist_id,
            "request_body": body,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    try:
        result = _execute_upload(args, body, notify_subs, token_path, args.client_secrets)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"[UPLOAD OK] video_id={result['video_id']} (privacy=private)")
        return 0
    except RuntimeError as exc:
        err = {"uploaded": False, "error": str(exc)}
        print(json.dumps(err, ensure_ascii=False) if args.json else f"ERROR [UPLOAD_FAILED]: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
