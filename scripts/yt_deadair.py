#!/usr/bin/env python3
"""yt_deadair.py - an edit decision list from a timestamped transcript (EN & TR).

    python scripts/yt_deadair.py transcript.srt
    python scripts/yt_deadair.py transcript.srt --lang tr --floor 0.35 --json
"""
from __future__ import annotations

import json
import os
import re
import sys

TR_CHARS = set("çğıöşüÇĞİÖŞÜ")
FILLER_ONLY_EN = re.compile(
    r"^[\s,.-]*((um+|uh+|er+|ah+|so|okay|ok|right|yeah|like|anyway|basically|"
    r"actually|you know|i mean|let me see|hold on)[\s,.-]*)+$",
    re.I,
)
FILLER_ONLY_TR = re.compile(
    r"^[\s,.-]*((e+|ı+|ee+|ıı+|şey|yani|işte|aslında|tamam|evet|hımm?|aynen|bakalım)[\s,.-]*)+$",
    re.I,
)


def parse_ts(s: str) -> float:
    s = s.strip().replace(",", ".")
    p = s.split(":")
    return int(p[0]) * 3600 + int(p[1]) * 60 + float(p[2]) if len(p) == 3 else int(p[0]) * 60 + float(p[1])


def load(path: str) -> list[tuple[float, float, str]]:
    with open(path, encoding="utf-8", errors="replace") as fh:
        raw = fh.read()
    if path.endswith(".json"):
        d = json.loads(raw)
        segs = d.get("segments", d if isinstance(d, list) else [])
        return [(float(s["start"]), float(s["end"]), (s.get("text") or "").strip()) for s in segs]
    cues, cur = [], None
    for line in raw.splitlines():
        m = re.match(r"\s*(\d[\d:.,]+)\s*-->\s*(\d[\d:.,]+)", line)
        if m:
            cur = [parse_ts(m.group(1)), parse_ts(m.group(2)), []]
            cues.append(cur)
        elif cur is not None and line.strip() and not line.strip().isdigit():
            cur[2].append(line.strip())
    return [(a, b, " ".join(t)) for a, b, t in cues if t]


def detect_lang(cues: list[tuple[float, float, str]], requested: str) -> str:
    if requested in ("tr", "en"):
        return requested
    sample = " ".join(c[2] for c in cues[:20])
    return "tr" if any(ch in TR_CHARS for ch in sample) else "en"


def lower_lang(text: str, lang: str) -> str:
    if lang == "tr":
        return text.replace("İ", "i").replace("I", "ı").lower()
    return text.lower()


def norm(t: str, lang: str = "en") -> list[str]:
    return re.findall(r"[^\W_]+", lower_lang(t, lang), re.UNICODE)


def is_filler(t: str, lang: str) -> bool:
    return bool(FILLER_ONLY_EN.match(t) or (lang == "tr" and FILLER_ONLY_TR.match(t)))


def main() -> None:
    a = sys.argv[1:]
    if "-h" in a or "--help" in a:
        print(__doc__)
        sys.exit(0)
    as_json = "--json" in a
    a = [x for x in a if x != "--json"]
    lang_arg = "auto"
    if "--lang" in a:
        idx = a.index("--lang")
        lang_arg = a[idx + 1]
        a = a[:idx] + a[idx + 2:]
    floor = 0.45
    if "--floor" in a:
        idx = a.index("--floor")
        floor = float(a[idx + 1])
        a = a[:idx] + a[idx + 2:]

    if not a or not os.path.exists(a[0]):
        print(__doc__)
        sys.exit(1)
    cues = load(a[0])
    if not cues:
        print("no cues found - is this an srt, vtt or whisper json?")
        sys.exit(1)

    lang = detect_lang(cues, lang_arg)
    dur = cues[-1][1]
    cuts = []
    for i, (s, e, t) in enumerate(cues):
        if is_filler(t, lang):
            cuts.append({"kind": "FILLER", "start": s, "end": e, "why": t.strip()[:48]})
        if i:
            gap = s - cues[i - 1][1]
            if gap > floor:
                keep = floor / 2
                cuts.append({
                    "kind": "DEAD",
                    "start": round(cues[i - 1][1] + keep, 3),
                    "end": round(s - keep, 3),
                    "why": f"{gap:.2f}s gap",
                })
        if t.strip() and not is_filler(t, lang):
            j = i - 1
            while j >= 0 and (is_filler(cues[j][2], lang) or not cues[j][2].strip()):
                j -= 1
            if j >= 0:
                a1, b1 = norm(cues[j][2], lang)[:5], norm(t, lang)[:5]
                if len(a1) >= 3 and a1 == b1:
                    cuts.append({
                        "kind": "REPEAT",
                        "start": cues[j][0],
                        "end": cues[j][1],
                        "why": f'restart of "{" ".join(a1)}"',
                    })

    cuts = [c for c in cuts if c["end"] > c["start"]]
    cuts.sort(key=lambda c: c["start"])
    removed = sum(c["end"] - c["start"] for c in cuts)
    if as_json:
        print(json.dumps({
            "source": a[0],
            "lang": lang,
            "duration": dur,
            "cuts": cuts,
            "removed": round(removed, 3),
            "out": round(dur - removed, 3),
        }, ensure_ascii=False, indent=1))
        return
    print(f"\n  {a[0]} [{lang}]   {dur:.2f}s in, {len(cues)} cues, dead-air floor {floor}s\n")
    for c in cuts:
        print(f"    {c['kind']:<7} {c['start']:8.2f} -> {c['end']:8.2f}   {c['end']-c['start']:5.2f}s   {c['why']}")
    print(f"\n  {len(cuts)} cuts, {removed:.2f}s removed, {dur - removed:.2f}s out "
          f"({removed / dur * 100:.1f}% shorter)\n")


if __name__ == "__main__":
    main()
