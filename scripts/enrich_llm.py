#!/usr/bin/env python3
"""
Optional AI Agent Enrichment Script (OpenAI-compatible API).
Reads docs/data/positions.json and uses an LLM to generate concise Chinese
analysis, supervisor clues, and personalized eligibility advice for top Track 1
positions. Safe no-op if LLM_API_KEY is not set.

Environment variables:
  LLM_API_KEY   - API key (required to run enrichment)
  LLM_BASE_URL  - Base URL (default: https://api.openai.com/v1)
  LLM_MODEL     - Model name (default: gpt-4o-mini)
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any

from config import USER_PROFILE

DATA_PATH = Path(__file__).resolve().parent.parent / "docs" / "data" / "positions.json"


def call_llm(prompt: str, api_key: str, base_url: str, model: str) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are an expert Nordic STEM PhD admissions advisor. "
                    "Return strict JSON with keys: zh_summary (string, <=80 Chinese chars), "
                    "fit_reason (string, <=60 Chinese chars), "
                    "risk_alert (string, <=50 Chinese chars), "
                    "ai_score (integer 0-100)."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = data["choices"][0]["message"]["content"]
    return json.loads(content)


def main() -> int:
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        print("[enrich_llm] LLM_API_KEY not set — skipping AI enrichment (rule-based fields remain intact).")
        return 0

    base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
    model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    max_items = int(os.environ.get("LLM_MAX_ITEMS", "15"))

    if not DATA_PATH.exists():
        print(f"[enrich_llm] {DATA_PATH} not found. Run scripts/collect.py first.", file=sys.stderr)
        return 1

    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    positions = data.get("positions", [])
    targets = [p for p in positions if (p.get("matched_tracks") or p.get("is_track1")) and not p.get("ai_analysis")][:max_items]

    print(f"[enrich_llm] Enriching {len(targets)} matched positions with {model}...")
    enriched = 0
    for p in targets:
        prompt = (
            f"Applicant profile: {json.dumps(USER_PROFILE, ensure_ascii=False)}\n"
            f"Position: {p['title']} @ {p['university']} ({p['country']})\n"
            f"Department: {p['department']}\n"
            f"Salary/Contract: {p['salary_info']} | {p['contract_note']}\n"
            f"ECTS note: {p['ects_note']}\n"
            f"Summary: {p['summary']}"
        )
        try:
            p["ai_analysis"] = call_llm(prompt, api_key, base_url, model)
            enriched += 1
        except Exception as exc:
            print(f"  -> failed for {p['id']}: {exc}", file=sys.stderr)

    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[enrich_llm] Enriched {enriched} positions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
