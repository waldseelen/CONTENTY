#!/usr/bin/env python3
"""yt_title_lint.py - lint a YouTube title and thumbnail pairing before publishing (EN & TR).

    python scripts/yt_title_lint.py --title "..." --thumb "AI RAN IT"
    python scripts/yt_title_lint.py --lang tr --title "..." --thumb "KARAR SENIN MI" --json
"""
from __future__ import annotations

import json
import os
import re
import sys

DESKTOP, MOBILE, HARD = 60, 40, 100
TR_CHARS = set("çğıöşüÇĞİÖŞÜ")
TR_HINT_RE = re.compile(r"\b(neden|nasıl|için|sen|senin|yıl|gün|ve|ile|bir)\b", re.I)

VAGUE_EN = {
    "amazing", "incredible", "insane", "crazy", "huge", "massive", "ultimate", "best", "powerful",
    "secret", "revolutionary", "mindblowing", "epic", "perfect", "complete", "everything",
}
VAGUE_TR = {
    "inanılmaz", "muhteşem", "efsane", "çılgın", "devasa", "harika", "süper", "gizli", "sır",
    "devrim", "kusursuz", "mükemmel", "her", "şeyi", "en",
}
STOP_EN = {
    "the", "a", "an", "of", "for", "to", "in", "on", "and", "or", "is", "are", "with", "your",
    "you", "my", "i", "this", "that", "it", "how", "what", "why",
}
STOP_TR = {
    "ve", "veya", "ile", "için", "bir", "bu", "şu", "o", "da", "de", "mi", "mı", "mu", "mü",
    "ne", "neden", "nasıl", "sen", "senin", "ben", "benim", "gibi", "kadar", "olan",
}


def detect_lang(text: str, requested: str) -> str:
    if requested in ("tr", "en"):
        return requested
    if any(ch in TR_CHARS for ch in text) or TR_HINT_RE.search(text):
        return "tr"
    return "en"


def lower_lang(text: str, lang: str) -> str:
    if lang == "tr":
        return text.replace("İ", "i").replace("I", "ı").lower()
    return text.lower()


def words(t: str, lang: str = "en") -> list[str]:
    return re.findall(r"[^\W_]+(?:['’][^\W_]+)?", lower_lang(t, lang), re.UNICODE)


def check(title: str, thumb: str | None = None, lang_arg: str = "auto") -> dict:
    t = title.strip()
    lang = detect_lang(f"{t} {thumb or ''}", lang_arg)
    vague_set = VAGUE_TR if lang == "tr" else VAGUE_EN
    stop_set = STOP_TR if lang == "tr" else STOP_EN

    n = len(t)
    issues, good = [], []
    if n > HARD:
        issues.append(("length", f"{n} characters - YouTube's hard limit is {HARD}"))
    elif n > DESKTOP:
        issues.append(("length", f"{n} characters - desktop search cuts near {DESKTOP}"))
    else:
        good.append(f"{n} characters, inside the {DESKTOP}-character desktop cut")

    if n > MOBILE:
        head = t[:MOBILE].rsplit(" ", 1)[0]
        issues.append(("mobile", f'a mobile feed shows about "{head}..." - check the subject survives'))

    caps = [w for w in t.split() if len(w) > 2 and w.isupper()]
    if len(caps) > 2:
        issues.append(("shouting", f"{len(caps)} all-caps words - two is the ceiling before it reads as spam"))
    elif caps:
        good.append(f"{len(caps)} all-caps word for emphasis")

    wlist = words(t, lang)
    v = [w for w in wlist if w in vague_set]
    if v:
        issues.append(("vague", f"{', '.join(sorted(set(v)))} - swap for a number, a name or a date"))

    nums = re.findall(r"\d[\d,.]*%?", t)
    if nums:
        good.append(f"carries a concrete figure ({', '.join(nums[:3])})")
    else:
        issues.append(("no-number", "no number, date or name - the most reliable single fix"))

    if t.endswith("?"):
        good.append("open question in the title")

    front = [w for w in wlist[:3] if w not in stop_set]
    if not front:
        issues.append(("front-load", "the first three words are all filler - move the subject forward"))

    if thumb:
        tw = set(wlist) - stop_set
        hw = set(words(thumb, lang)) - stop_set
        shared = tw & hw
        if shared:
            issues.append(("duplicate", f"thumbnail repeats the title on {', '.join(sorted(shared))} - thumbnail should complement title"))
        else:
            good.append("thumbnail and title carry different words")
        if len(words(thumb, lang)) > 4:
            issues.append(("thumb-length", f"{len(words(thumb, lang))} words on thumbnail - 3 to 4 is the ceiling at feed size"))

    sc = max(0, min(100, 100 - 14 * len(issues) + 4 * len(good)))
    return {"title": t, "lang": lang, "chars": n, "score": sc, "issues": issues, "good": good}


def show(r: dict) -> None:
    print(f'\n  [{r["lang"]}] "{r["title"]}"')
    print(f"  {r['chars']} chars   score {r['score']}/100")
    for k, m in r["issues"]:
        print(f"    x  {k:<12} {m}")
    for m in r["good"]:
        print(f"    ok              {m}")


def main() -> None:
    a = sys.argv[1:]
    if "-h" in a or "--help" in a:
        print(__doc__)
        sys.exit(0)
    as_json = "--json" in a
    a = [x for x in a if x != "--json"]
    strict = "--strict" in a
    a = [x for x in a if x != "--strict"]
    min_score = 60
    if "--min-score" in a:
        idx = a.index("--min-score")
        min_score = int(a[idx + 1])
        a = a[:idx] + a[idx + 2:]
    lang_arg = "auto"
    if "--lang" in a:
        idx = a.index("--lang")
        lang_arg = a[idx + 1]
        a = a[:idx] + a[idx + 2:]
    thumb = None
    if "--thumb" in a:
        idx = a.index("--thumb")
        thumb = a[idx + 1]
        a = a[:idx] + a[idx + 2:]

    if "--title" in a:
        idx = a.index("--title")
        rows = [check(a[idx + 1], thumb, lang_arg)]
    elif a and os.path.exists(a[0]):
        with open(a[0], encoding="utf-8") as fh:
            rows = [check(l, thumb, lang_arg) for l in fh.read().splitlines() if l.strip()]
    else:
        print(__doc__)
        sys.exit(1)

    rows.sort(key=lambda r: -r["score"])
    strict_failed = False
    if strict:
        for r in rows:
            issue_keys = {k for k, _ in r["issues"]}
            if "duplicate" in issue_keys or r["chars"] > HARD or r["score"] < min_score:
                r["strict_pass"] = False
                strict_failed = True
            else:
                r["strict_pass"] = True

    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        sys.exit(1 if strict_failed else 0)
    for r in rows:
        show(r)
    print()
    sys.exit(1 if strict_failed else 0)


if __name__ == "__main__":
    main()
