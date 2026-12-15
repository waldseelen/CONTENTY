#!/usr/bin/env python3
"""yt_hookscore.py - score a YouTube hook before you waste a take on it (EN & TR).

Five properties, 0-100 each, and a verdict that is 60% the mean and 40% the weakest one.
    python scripts/yt_hookscore.py hooks.txt            # one hook per line, ranked
    python scripts/yt_hookscore.py --lang tr --hook "..." --json
"""
from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "hooks.json"), encoding="utf-8") as fh:
    FORMULAS = json.load(fh)["hooks"]

TR_CHARS = set("çğıöşüÇĞİÖŞÜ")
TR_HINT_RE = re.compile(r"\b(neden|nasıl|için|sen|senin|çünkü|yıl|gün|aslında|şimdi|değil|neler)\b", re.I)

FILLER_EN = {
    "basically", "actually", "literally", "just", "really", "very", "so", "kind", "sort", "like",
    "guys", "hey", "welcome", "today", "video", "subscribe", "channel",
}
FILLER_TR = {
    "yani", "şey", "aslında", "işte", "arkadaşlar", "merhaba", "selam", "bugün", "videoda",
    "abone", "kanal", "basitçe", "gerçekten", "resmen", "kesinlikle", "falan", "filan",
}
VAGUE_EN = {
    "amazing", "incredible", "insane", "crazy", "huge", "massive", "game", "changer", "secret",
    "powerful", "ultimate", "best", "revolutionary", "mind", "blowing", "unbelievable",
}
VAGUE_TR = {
    "inanılmaz", "muhteşem", "efsane", "çılgın", "devasa", "harika", "süper", "gizli", "sır",
    "güçlü", "en", "devrim", "şok", "akıl", "almaz", "kusursuz", "mükemmel",
}

CONCRETE_EN = re.compile(r"\b(\d[\d,.]*\s?(%|k|m|x|s|h)?|\$\d|\d+\s?(second|minute|hour|day|week|month|year)s?)\b", re.I)
CONCRETE_TR = re.compile(r"(?:(?<!\w)\d[\d,.]*\s?(?:%|k|m|x|sn|dk|saat|tl|₺|\$)?|(?<!\w)\d+\s?(?:saniye|dakika|saat|gün|hafta|ay|yıl|yılda|yilda)(?!\w))", re.I)

YOU_EN = re.compile(r"\b(you|your|you're|youre|yourself)\b", re.I)
# Turkish addresses the viewer through verb endings far more often than through the pronoun.
YOU_TR = re.compile(r"(?<!\w)(?:sen|seni|sana|senin|sende|senden|siz|sizi|size|sizin|kendin|kendini|\w{3,}(?:yorsan|[ıiuü]rs[ae]n|[ae]rs[ae]n|m[ae]zs[ae]n|d[ıiuü]ysan|d[ıiuü]ysen|s[ıiuü]n|s[ıiuü]n[ıiuü]z))(?!\w)", re.I)
NOT_YOU_TR = {"insan", "için", "olsun", "gelsin", "kalsın", "versin", "etsin", "dursun", "yasin", "hüsün"}

STAKE_EN = re.compile(r"\b(lose|lost|wasting|waste|quit|fail|broke|cost|risk|before|stop|never|die|dying|dead)\b", re.I)
STAKE_TR = re.compile(r"(?<!\w)(kaybet|kaybed|boşa|harc|bırak|başarısız|maliyet|bedel|risk|önce|dur|asla|öl|bat|çöp|çalacak|çalıyor|hata|tehlike|unut|boz|öde|sıfırdan|baştan|kork|yanlış|zarar|çök|silin|pahalı|geç kal)\w*", re.I)

CURIOSITY_EN = re.compile(r"\b(why|how|what|which|until|before|but|nobody|almost|except|reason|actually)\b", re.I)
CURIOSITY_TR = re.compile(r"(?<!\w)(neden|niye|nasıl|ne|hangi|kimse|hiç|ama|fakat|ancak|hariç|sebep|meğer|değil|farkında|oysa|halbuki|çoğu|tek|gerçek)\w*", re.I)

CLOSED_EN = re.compile(r"\b(because|so that|which means)\b", re.I)
CLOSED_TR = re.compile(r"(?<!\w)(çünkü|bu yüzden|demek oluyor ki)(?!\w)", re.I)

FIX_EN = {
    "SPECIFICITY": "swap one adjective for a number, a name or a date",
    "ADDRESS": "say 'you' in the first six words",
    "STAKES": "name what it costs them to keep doing it the current way",
    "CURIOSITY": "cut the half of the sentence that answers itself",
    "BREVITY": "9 to 24 words. Read it out loud and stop where you run out of breath",
}
FIX_TR = {
    "SPECIFICITY": "sıfat yerine somut bir sayı, özel isim veya tarih koy",
    "ADDRESS": "ilk altı kelimede doğrudan 'sen/senin' hitabı kullan",
    "STAKES": "izleyicinin mevcut yolla ne kaybedeceğini veya bedelini açıkça söyle",
    "CURIOSITY": "kendi cevabını veren açıklama yarısını kes, merak boşluğu bırak",
    "BREVITY": "9-24 kelime bandında tut; nefesin yettiği yerde kes",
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


def words(text: str, lang: str = "en") -> list[str]:
    return re.findall(r"[^\W_]+(?:['’][^\W_]+)?", lower_lang(text, lang), re.UNICODE)


def specificity(t: str, lang: str) -> int:
    w = words(t, lang)
    if not w:
        return 0
    conc_re = CONCRETE_TR if lang == "tr" else CONCRETE_EN
    vague_set = VAGUE_TR if lang == "tr" else VAGUE_EN
    filler_set = FILLER_TR if lang == "tr" else FILLER_EN
    nums = len(conc_re.findall(t))
    vague = sum(1 for x in w if x in vague_set)
    filler = sum(1 for x in w if x in filler_set)
    s = 34 + nums * 22 - vague * 16 - filler * 5
    s += min(18, 6 * sum(1 for x in t.split()[1:] if x[:1].isupper()))
    return max(0, min(100, s))


def address(t: str, lang: str) -> int:
    you_re = YOU_TR if lang == "tr" else YOU_EN
    skip = NOT_YOU_TR if lang == "tr" else set()
    hits = [m for m in you_re.finditer(lower_lang(t, lang)) if m.group(0) not in skip]
    n = len(hits)
    opening = len(" ".join(t.split()[:6]))
    first = 30 if any(m.start() < opening for m in hits) else 0
    return max(0, min(100, 26 + n * 20 + first))


def stakes(t: str, lang: str) -> int:
    stake_re = STAKE_TR if lang == "tr" else STAKE_EN
    conc_re = CONCRETE_TR if lang == "tr" else CONCRETE_EN
    n = len(stake_re.findall(lower_lang(t, lang)))
    return max(0, min(100, 22 + n * 26 + (14 if conc_re.search(t) else 0)))


def curiosity(t: str, lang: str) -> int:
    cur_re = CURIOSITY_TR if lang == "tr" else CURIOSITY_EN
    closed_re = CLOSED_TR if lang == "tr" else CLOSED_EN
    n = len(cur_re.findall(lower_lang(t, lang)))
    q = 18 if t.strip().endswith("?") else 0
    closed = -18 if closed_re.search(lower_lang(t, lang)) else 0
    return max(0, min(100, 24 + n * 17 + q + closed))


def brevity(t: str, lang: str) -> int:
    n = len(words(t, lang))
    if n == 0:
        return 0
    if 9 <= n <= 24:
        return 100
    if n < 9:
        return max(30, 100 - (9 - n) * 11)
    return max(10, 100 - (n - 24) * 7)


PROPS = [
    ("SPECIFICITY", specificity),
    ("ADDRESS", address),
    ("STAKES", stakes),
    ("CURIOSITY", curiosity),
    ("BREVITY", brevity),
]


def classify(t: str) -> tuple[str, int]:
    best, hits = None, 0
    for f in FORMULAS:
        n = sum(1 for p in f["match"] if re.search(p, t, re.I))
        if n > hits:
            best, hits = f, n
    return (best["name"] if best else "Unclassified"), hits


def score(t: str, lang_arg: str = "auto") -> tuple[dict[str, int], int, str, int, str]:
    lang = detect_lang(t, lang_arg)
    parts = {n: fn(t, lang) for n, fn in PROPS}
    vals = list(parts.values())
    verdict = round(0.6 * (sum(vals) / len(vals)) + 0.4 * min(vals))
    name, hits = classify(t)
    return parts, verdict, name, hits, lang


def band(v: int) -> str:
    return "STRONG" if v >= 72 else "WORKABLE" if v >= 55 else "WEAK"


def report(t: str, parts: dict[str, int], verdict: int, name: str, hits: int, lang: str) -> None:
    fixes = FIX_TR if lang == "tr" else FIX_EN
    print(f"\n  [{lang}] {t.strip()}")
    print(f"  {'-' * min(72, max(20, len(t.strip())))}")
    for k, v in parts.items():
        print(f"    {k:<12} {v:3d}  {'#' * (v // 5)}")
    print(f"    {'VERDICT':<12} {verdict:3d}  {band(verdict)}")
    print(f"    formula      {name}" + (f"  ({hits} pattern matched)" if hits else "  (no EN formula matched)"))
    low = min(parts, key=parts.get)
    print(f"    weakest      {low} - {fixes[low]}")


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

    if "--hook" in a:
        idx = a.index("--hook")
        lines = [a[idx + 1]]
    elif a and os.path.exists(a[0]):
        with open(a[0], encoding="utf-8") as fh:
            lines = [l for l in fh.read().splitlines() if l.strip()]
    else:
        print(__doc__)
        sys.exit(1 if not a else 0)

    out = []
    for t in lines:
        parts, verdict, name, hits, lang = score(t, lang_arg)
        out.append({
            "hook": t.strip(),
            "lang": lang,
            "properties": parts,
            "verdict": verdict,
            "band": band(verdict),
            "formula": name,
            "matched": hits,
        })
    out.sort(key=lambda r: -r["verdict"])
    if as_json:
        print(json.dumps([{k: v for k, v in r.items() if k != "matched"} for r in out], ensure_ascii=False, indent=1))
        return
    for r in out:
        report(r["hook"], r["properties"], r["verdict"], r["formula"], r["matched"], r["lang"])
    if len(out) > 1:
        print(f"\n  winner: {out[0]['hook'].strip()}  ({out[0]['verdict']}, {out[0]['band']})\n")


if __name__ == "__main__":
    main()
