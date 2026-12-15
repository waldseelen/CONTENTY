#!/usr/bin/env python3
"""caption_and_chapters.py — Apply ASR term corrections, emit SRT / 9:16 safe-zone ASS
(with optional active-word karaoke), and validate YouTube chapters.txt rules.

Usage:
  python scripts/caption_and_chapters.py transcript/raw_timed.json \
    --corrections brand/caption-corrections.example.json \
    --srt exports/captions.srt \
    --ass exports/shorts.ass --karaoke --platform universal

  python scripts/caption_and_chapters.py --validate-chapters metadata/chapters.txt --duration 620
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import textwrap
from pathlib import Path

PLATFORM_MARGINS: dict[str, tuple[int, int, int]] = {
    # (MarginL, MarginR, MarginV) on 1080x1920 vertical canvas
    "universal": (120, 300, 680),
    "tiktok": (120, 200, 680),
    "reels": (100, 160, 420),
    "shorts": (100, 180, 380),
}

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},72,{primary_color},{secondary_color},&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,{margin_l},{margin_r},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def fmt_srt_time(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000)))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_ass_time(sec: float) -> str:
    cs_total = max(0, int(round(sec * 100)))
    h, rem = divmod(cs_total, 360_000)
    m, rem = divmod(rem, 6_000)
    s, cs = divmod(rem, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_escape(text: str) -> str:
    return text.replace("{", r"\{").replace("}", r"\}")


def load_replacements(path: Path | None) -> list[tuple[re.Pattern[str], str]]:
    if path is None or not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    raw_map = data.get("replace", {})
    pairs = sorted(raw_map.items(), key=lambda kv: len(kv[0]), reverse=True)
    compiled: list[tuple[re.Pattern[str], str]] = []
    for wrong, right in pairs:
        pat = re.compile(rf"(?<!\w){re.escape(wrong)}(?!\w)", re.IGNORECASE | re.UNICODE)
        compiled.append((pat, right))
    return compiled


def apply_corrections(text: str, rules: list[tuple[re.Pattern[str], str]]) -> str:
    out = text.strip()
    for pat, repl in rules:
        out = pat.sub(lambda _, r=repl: r, out)
    return out


def wrap_caption(text: str, width: int, max_lines: int) -> str:
    lines = textwrap.wrap(text, width=width, break_long_words=False)
    if len(lines) <= max_lines:
        return "\n".join(lines)
    kept = lines[: max_lines - 1]
    kept.append(" ".join(lines[max_lines - 1 :]))
    return "\n".join(kept)


def write_srt(segments: list[dict], out_path: Path) -> None:
    blocks: list[str] = []
    for idx, seg in enumerate(segments, start=1):
        st = float(seg["start"])
        en = max(st + 0.04, float(seg["end"]))
        wrapped = wrap_caption(seg["text"], width=42, max_lines=2)
        blocks.append(f"{idx}\n{fmt_srt_time(st)} --> {fmt_srt_time(en)}\n{wrapped}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


def _apply_word_phrase_rules(words: list[dict], rules: list[tuple[re.Pattern[str], str]]) -> list[dict]:
    if not words or not rules:
        return words
    cur = list(words)
    for pat, repl in rules:
        joined = " ".join(w["word"] for w in cur)
        if not pat.search(joined):
            continue
        # Map character spans of each word in `joined` to merge/split multi-word replacements
        spans: list[tuple[int, int, dict]] = []
        pos = 0
        for w in cur:
            end = pos + len(w["word"])
            spans.append((pos, end, w))
            pos = end + 1
        updated: list[dict] = []
        w_idx = 0
        for m in pat.finditer(joined):
            ms, me = m.start(), m.end()
            while w_idx < len(spans) and spans[w_idx][1] <= ms:
                updated.append(spans[w_idx][2])
                w_idx += 1
            matched: list[dict] = []
            while w_idx < len(spans) and spans[w_idx][0] < me:
                matched.append(spans[w_idx][2])
                w_idx += 1
            if not matched:
                continue
            span_start = matched[0]["start"]
            span_end = max(span_start + 0.04, matched[-1]["end"])
            repl_tokens = repl.split() or [repl]
            step = (span_end - span_start) / len(repl_tokens)
            for k, tok in enumerate(repl_tokens):
                updated.append({"word": tok, "start": span_start + k * step, "end": span_start + (k + 1) * step})
        while w_idx < len(spans):
            updated.append(spans[w_idx][2])
            w_idx += 1
        cur = updated
    return cur


def _extract_words(seg: dict, rules: list[tuple[re.Pattern[str], str]]) -> list[dict]:
    seg_start = float(seg["start"])
    seg_end = max(seg_start + 0.05, float(seg["end"]))
    raw_words = seg.get("words")
    if isinstance(raw_words, list) and raw_words:
        words: list[dict] = []
        cursor = seg_start
        for w in raw_words:
            txt = str(w.get("word") or "").strip()
            if not txt:
                continue
            raw_ws = w.get("start")
            raw_we = w.get("end")
            ws = float(raw_ws) if raw_ws is not None else cursor
            ws = max(cursor, min(seg_end - 0.02, ws))
            we = float(raw_we) if raw_we is not None else ws + 0.2
            we = max(ws + 0.02, min(seg_end, we))
            words.append({"word": txt, "start": ws, "end": we})
            cursor = we
        if words:
            return _apply_word_phrase_rules(words, rules)

    tokens = apply_corrections(seg["text"], rules).split()
    if not tokens:
        return []
    dur = seg_end - seg_start
    weights = [max(1, len(tok)) for tok in tokens]
    total_w = sum(weights)
    cursor = seg_start
    out: list[dict] = []
    for tok, w in zip(tokens, weights):
        step = dur * (w / total_w)
        out.append({"word": tok, "start": cursor, "end": cursor + step})
        cursor += step
    out[-1]["end"] = max(out[-1]["start"] + 0.02, seg_end)
    return out


def _chunk_words(words: list[dict], max_words: int, max_chars: int = 24) -> list[list[dict]]:
    chunks: list[list[dict]] = []
    cur: list[dict] = []
    cur_len = 0
    for w in words:
        wlen = len(w["word"]) + (1 if cur else 0)
        gap = (w["start"] - cur[-1]["end"]) if cur else 0.0
        if cur and (len(cur) >= max_words or cur_len + wlen > max_chars or gap > 0.25):
            chunks.append(cur)
            cur = [w]
            cur_len = len(w["word"])
        else:
            cur.append(w)
            cur_len += wlen
    if cur:
        chunks.append(cur)
    return chunks


def _format_karaoke_line(chunk: list[dict], tag: str) -> tuple[float, float, str]:
    st_cs = max(0, int(round(chunk[0]["start"] * 100)))
    en_cs = max(st_cs + len(chunk), int(round(chunk[-1]["end"] * 100)))
    total_cs = en_cs - st_cs
    weights = [max(0.01, w["end"] - w["start"]) for w in chunk]
    w_sum = sum(weights)
    raw = [1 + (total_cs - len(chunk)) * (wt / w_sum) for wt in weights]
    cs_list = [int(v) for v in raw]
    remainder = total_cs - sum(cs_list)
    if remainder > 0:
        order = sorted(range(len(raw)), key=lambda idx: raw[idx] - cs_list[idx], reverse=True)
        for idx in order[:remainder]:
            cs_list[idx] += 1
    parts = [rf"{{\{tag}{cs}}}{_ass_escape(w['word'])}" for w, cs in zip(chunk, cs_list)]
    return st_cs / 100.0, en_cs / 100.0, " ".join(parts)


def write_ass(
    segments: list[dict],
    out_path: Path,
    font: str,
    margin_l: int,
    margin_r: int,
    margin_v: int,
    karaoke: bool = False,
    karaoke_style: str = "pop",
    max_words: int = 3,
    rules: list[tuple[re.Pattern[str], str]] | None = None,
) -> int:
    primary = "&H0000FFFF" if karaoke else "&H00FFFFFF"
    secondary = "&H00FFFFFF" if karaoke else "&H0000FFFF"
    lines = [
        ASS_HEADER.format(
            font=font,
            primary_color=primary,
            secondary_color=secondary,
            margin_l=margin_l,
            margin_r=margin_r,
            margin_v=margin_v,
        ).rstrip()
    ]
    tag = "kf" if karaoke_style == "sweep" else "k"
    event_count = 0
    for seg in segments:
        if karaoke:
            words = _extract_words(seg, rules or [])
            for chunk in _chunk_words(words, max_words=max_words):
                st, en, text_line = _format_karaoke_line(chunk, tag)
                lines.append(f"Dialogue: 0,{fmt_ass_time(st)},{fmt_ass_time(en)},Default,,0,0,0,,{text_line}")
                event_count += 1
        else:
            st = float(seg["start"])
            en = max(st + 0.04, float(seg["end"]))
            wrapped = _ass_escape(wrap_caption(seg["text"], width=24, max_lines=2)).replace("\n", r"\N")
            lines.append(
                f"Dialogue: 0,{fmt_ass_time(st)},{fmt_ass_time(en)},Default,,0,0,0,,{wrapped}"
            )
            event_count += 1
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return event_count


def parse_timestamp_sec(ts: str) -> int:
    parts = [int(p) for p in ts.split(":")]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    raise ValueError(f"Gecersiz zaman damgasi: {ts}")


def validate_chapters(chapters_path: Path, total_duration: float | None) -> list[str]:
    errors: list[str] = []
    if not chapters_path.is_file():
        return [f"Dosya bulunamadi: {chapters_path}"]
    entries: list[tuple[int, str]] = []
    for lineno, raw in enumerate(chapters_path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        m = re.match(r"^(\d{1,2}:\d{2}(?::\d{2})?)\s+(.+)$", line)
        if not m:
            errors.append(f"Satir {lineno}: bicim hatasi -> {line!r}")
            continue
        entries.append((parse_timestamp_sec(m.group(1)), m.group(2).strip()))

    if len(entries) < 3:
        errors.append(f"En az 3 bolum gerekli, mevcut: {len(entries)}")
    if entries and entries[0][0] != 0:
        errors.append(f"Ilk bolum 00:00 ile baslamali, mevcut: {entries[0][0]}s")
    for i in range(1, len(entries)):
        prev_t, _ = entries[i - 1]
        cur_t, title = entries[i]
        if cur_t <= prev_t:
            errors.append(f"Bolum sirasi hatali ({title}): {cur_t}s <= {prev_t}s")
        elif cur_t - prev_t < 10:
            errors.append(f"Bolum suresi < 10s ({entries[i - 1][1]}): {cur_t - prev_t}s")
    if total_duration is not None and entries:
        last_dur = total_duration - entries[-1][0]
        if last_dur < 10:
            errors.append(f"Son bolum suresi < 10s ({entries[-1][1]}): {last_dur:.1f}s")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="ASR corrections, SRT/karaoke ASS export, and chapters validator")
    parser.add_argument("timed_json", nargs="?", type=Path, help="transcribe.py *_timed.json ciktisi")
    parser.add_argument("--corrections", type=Path, default=None, help="caption-corrections.json yolu")
    parser.add_argument("--srt", type=Path, default=None, help="16:9 YouTube .srt cikti yolu")
    parser.add_argument("--ass", type=Path, default=None, help="9:16 Shorts .ass cikti yolu")
    parser.add_argument("--font", default="Segoe UI", help="ASS font adi (Turkce glifli)")
    parser.add_argument("--platform", choices=["universal", "tiktok", "reels", "shorts"], default="universal")
    parser.add_argument("--margin-v", type=int, default=None, help="ASS alt guvenli alan boslugu override (px)")
    parser.add_argument("--karaoke", action="store_true", help="Kelime-aktif karaoke .ass uret")
    parser.add_argument("--karaoke-style", choices=["pop", "sweep"], default="pop", help="Karaoke etiketi (\\k vs \\kf)")
    parser.add_argument("--max-words", type=int, default=3, help="Karaoke olay basina maks kelime (default: 3)")
    parser.add_argument("--validate-chapters", type=Path, default=None, help="chapters.txt dogrula")
    parser.add_argument("--duration", type=float, default=None, help="Video toplam suresi (sn)")
    args = parser.parse_args()

    if args.timed_json is None and args.validate_chapters is None:
        parser.error("timed_json veya --validate-chapters verilmelidir.")

    if args.timed_json is not None:
        if not args.timed_json.is_file():
            print(f"HATA: Dosya bulunamadi: {args.timed_json}", file=sys.stderr)
            return 2
        data = json.loads(args.timed_json.read_text(encoding="utf-8-sig"))
        rules = load_replacements(args.corrections)
        segs = [
            {
                "start": float(s["start"]),
                "end": float(s["end"]),
                "text": apply_corrections(s["text"], rules),
                "words": s.get("words"),
            }
            for s in data.get("segments", [])
            if s.get("text", "").strip()
        ]
        if args.srt:
            write_srt(segs, args.srt)
            print(f"SRT yazildi ({len(segs)} satir): {args.srt}")
        if args.ass:
            ml, mr, mv = PLATFORM_MARGINS[args.platform]
            if args.margin_v is not None:
                mv = args.margin_v
            ev_count = write_ass(
                segs, args.ass, args.font, ml, mr, mv,
                karaoke=args.karaoke, karaoke_style=args.karaoke_style,
                max_words=max(1, args.max_words), rules=rules,
            )
            print(f"ASS yazildi ({ev_count} olay, platform={args.platform}, MarginV={mv}): {args.ass}")

    if args.validate_chapters is not None:
        errs = validate_chapters(args.validate_chapters, args.duration)
        if errs:
            print("BOLUM DOGRULAMA HATALARI:", file=sys.stderr)
            for err in errs:
                print(f"  - {err}", file=sys.stderr)
            return 1
        print(f"Bolumler gecerli: {args.validate_chapters}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
