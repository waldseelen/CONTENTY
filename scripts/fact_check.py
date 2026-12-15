#!/usr/bin/env python3
"""fact_check.py — Multi-model API claim verifier replacing manual 5-tab browser checks.

Reads questions/claims JSON or script text, anchors against locked channel.official_sources,
and queries configured providers (GEMINI_API_KEY, PERPLEXITY_API_KEY, OPENROUTER_API_KEY).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ENV_KEYS = {
    "gemini": "GEMINI_API_KEY",
    "perplexity": "PERPLEXITY_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_claims(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8-sig").strip()
    if not raw:
        raise ValueError("Input file is empty.")
    claims: list[dict] = []
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
        if isinstance(data, dict) and isinstance(data.get("questions"), list):
            for idx, q in enumerate(data["questions"], start=1):
                if isinstance(q, dict):
                    prompt = str(q.get("prompt") or q.get("question") or "").strip()
                    ans = str(q["answer"]).strip() if q.get("answer") is not None else ""
                    opts = q.get("options") or []
                    if isinstance(opts, list) and len(opts) > 1:
                        norm_opts = [str(o).strip().lower() for o in opts]
                        if len(set(norm_opts)) != len(norm_opts):
                            raise ValueError(f"Duplicate answer options in {q.get('id') or f'Q{idx}'}")
                    cid = str(q.get("id") or f"Q{idx}")
                    claims.append({"id": cid, "claim": f"{prompt} | Options: {opts} | Answer: {ans}".strip()})
        elif isinstance(data, dict) and isinstance(data.get("segments"), list):
            for idx, seg in enumerate(data["segments"], start=1):
                txt = str(seg.get("text") if isinstance(seg, dict) else seg).strip()
                if txt:
                    claims.append({"id": str(seg.get("id") if isinstance(seg, dict) else f"S{idx}"), "claim": txt})
        elif isinstance(data, list):
            for idx, item in enumerate(data, start=1):
                txt = str(item.get("prompt") or item.get("text") if isinstance(item, dict) else item).strip()
                if txt:
                    claims.append({"id": f"C{idx}", "claim": txt})
    else:
        for idx, sent in enumerate(re.split(r"(?<=[.!?])\s+|\n+", raw), start=1):
            s = sent.strip()
            if len(s) >= 12:
                claims.append({"id": f"L{idx}", "claim": s})
    if not claims:
        raise ValueError("Zero verifiable claims extracted from input.")
    return claims


def _post_json(url: str, headers: dict[str, str], body: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:240]
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"Request failed ({url}): {exc}") from exc


def _build_prompt(claims: list[dict], sources: list[dict]) -> str:
    src_lines = "\n".join(f"- {s.get('name')} ({s.get('edition_date')}): {s.get('url')}" for s in sources) or "- None"
    claim_lines = "\n".join(f"[{c['id']}] {c['claim']}" for c in claims)
    return (
        "Verify each factual claim below strictly against the official sources.\n"
        "Return ONLY valid JSON: {\"results\": [{\"id\": \"...\", \"verdict\": \"Supported|Contradicted|Unverifiable\", \"reason\": \"...\"}]}.\n"
        f"Official Sources:\n{src_lines}\n\nClaims:\n{claim_lines}"
    )


def _parse_verdicts(raw_text: str) -> list[dict]:
    cleaned = re.sub(r"```(?:json)?\s*|\s*```", "", raw_text).strip()
    start = cleaned.find("{")
    if start < 0:
        raise RuntimeError("Model response did not contain JSON verdicts.")
    data, _ = json.JSONDecoder().raw_decode(cleaned, start)
    return [r for r in (data.get("results") or []) if isinstance(r, dict)]


def _query_provider(provider: str, api_key: str, prompt: str) -> list[dict]:
    if provider == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        resp = _post_json(url, {"Content-Type": "application/json"}, {"contents": [{"parts": [{"text": prompt}]}]})
        txt = resp["candidates"][0]["content"]["parts"][0]["text"]
        return _parse_verdicts(txt)
    if provider == "perplexity":
        url = "https://api.perplexity.ai/chat/completions"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
        resp = _post_json(url, headers, {"model": "sonar", "messages": [{"role": "user", "content": prompt}]})
        return _parse_verdicts(resp["choices"][0]["message"]["content"])
    if provider == "openrouter":
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
        resp = _post_json(url, headers, {"model": "openai/gpt-4o-mini", "messages": [{"role": "user", "content": prompt}]})
        return _parse_verdicts(resp["choices"][0]["message"]["content"])
    raise RuntimeError(f"Unsupported provider: {provider}")


def main() -> int:
    parser = argparse.ArgumentParser(description="CONTENTY Multi-Model API Fact-Check Gate")
    parser.add_argument("--input", type=Path, required=True, help="Questions JSON or script text")
    parser.add_argument("--channel", type=Path, default=None, help="Locked channel.json with official_sources")
    parser.add_argument("--providers", default="gemini,perplexity,openrouter", help="Comma-separated providers")
    parser.add_argument("--allow-single-provider", action="store_true", help="Allow running with 1 configured provider")
    parser.add_argument("--out-report", type=Path, default=None, help="Write JSON report to path")
    parser.add_argument("--dry-run", action="store_true", help="Validate claims/sources without API calls")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args()

    in_path = args.input.resolve()
    if not in_path.is_file():
        print(f"ERROR [INPUT_NOT_FOUND]: {in_path}", file=sys.stderr)
        return 2

    sources: list[dict] = []
    if args.channel is not None:
        ch_path = args.channel.resolve()
        if not ch_path.is_file():
            print(f"ERROR [CHANNEL_NOT_FOUND]: {ch_path}", file=sys.stderr)
            return 2
        ch_data = json.loads(ch_path.read_text(encoding="utf-8-sig"))
        sources = list(ch_data.get("official_sources") or [])

    try:
        claims = extract_claims(in_path)
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR [CLAIM_EXTRACT_FAILED]: {exc}", file=sys.stderr)
        return 2

    requested = [p.strip().lower() for p in args.providers.split(",") if p.strip()]
    unknown = [p for p in requested if p not in ENV_KEYS]
    if unknown:
        print(f"ERROR [UNKNOWN_PROVIDER]: Unsupported provider(s): {', '.join(unknown)}", file=sys.stderr)
        return 2
    configured = [p for p in requested if os.environ.get(ENV_KEYS[p], "").strip()]
    input_sha = _sha256_file(in_path)

    if args.dry_run:
        payload = {
            "verdict": "DRY_RUN",
            "passed": True,
            "input": str(in_path),
            "input_sha256": input_sha,
            "claim_count": len(claims),
            "official_sources": sources,
            "requested_providers": requested,
            "configured_providers": configured,
            "claims_preview": claims[:5],
        }
        if args.out_report is not None:
            args.out_report.parent.mkdir(parents=True, exist_ok=True)
            args.out_report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else f"[FACT CHECK DRY_RUN] {len(claims)} claims, sources={len(sources)}")
        return 0

    if not configured:
        print("ERROR [NO_API_KEYS_CONFIGURED]: Set GEMINI_API_KEY, PERPLEXITY_API_KEY, or OPENROUTER_API_KEY.", file=sys.stderr)
        return 2
    if len(configured) < 2 and not args.allow_single_provider:
        print("ERROR [INSUFFICIENT_PROVIDERS]: Need >=2 configured providers for cross-check (or pass --allow-single-provider).", file=sys.stderr)
        return 2
    if args.channel is not None and not sources:
        print("ERROR [MISSING_OFFICIAL_SOURCES]: channel.official_sources is empty.", file=sys.stderr)
        return 2

    prompt = _build_prompt(claims, sources)
    provider_reports: dict[str, list[dict]] = {}
    claim_verdicts: dict[str, dict[str, str]] = {c["id"]: {} for c in claims}
    failures: list[str] = []

    try:
        for prov in configured:
            rows = _query_provider(prov, os.environ[ENV_KEYS[prov]].strip(), prompt)
            provider_reports[prov] = rows
            for r in rows:
                cid = str(r.get("id") or "").strip()
                verd = str(r.get("verdict") or "unverifiable").strip().lower()
                if cid in claim_verdicts:
                    claim_verdicts[cid][prov] = verd
                if verd != "supported":
                    failures.append(f"[CLAIM_NOT_SUPPORTED] {prov} -> {cid} ({verd}): {r.get('reason', '')}")
    except (RuntimeError, KeyError, json.JSONDecodeError) as exc:
        print(f"ERROR [FACT_CHECK_API_ERROR]: {exc}", file=sys.stderr)
        return 2

    for cid, prov_map in claim_verdicts.items():
        missing_provs = [p for p in configured if p not in prov_map]
        if missing_provs:
            failures.append(f"[CLAIM_UNVERIFIED] {cid}: missing verdict from {', '.join(missing_provs)}")

    passed = len(failures) == 0
    payload = {
        "verdict": "PASS" if passed else "FAIL",
        "passed": passed,
        "input": str(in_path),
        "input_sha256": input_sha,
        "claim_count": len(claims),
        "official_sources": sources,
        "configured_providers": configured,
        "provider_reports": provider_reports,
        "failures": failures,
    }
    if args.out_report is not None:
        args.out_report.parent.mkdir(parents=True, exist_ok=True)
        args.out_report.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"[FACT CHECK {payload['verdict']}] {len(claims)} claims via {', '.join(configured)}")
        for err in failures:
            print(f"  FAIL: {err}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
