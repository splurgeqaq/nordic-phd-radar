#!/usr/bin/env python3
"""
Nordic PhD Radar — Gemini Semantic Classifier with Incremental Cache
Reads docs/data/positions.json and data/ai_cache.json, classifies ONLY newly
discovered/unclassified positions in batches of 25 via Gemini API, updates
data/ai_cache.json, and writes semantic classifications back into
docs/data/positions.json.

Environment variables:
  GEMINI_API_KEY  - Google AI Studio API key (if unset, applies existing cache only)
  GEMINI_MODEL    - Primary model (default: gemini-3.5-flash-lite)
  GEMINI_BATCH    - Positions per API call (default: 25)
"""

from __future__ import annotations

import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from config import TRACKS, USER_PROFILE

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT_DIR / "docs" / "data" / "positions.json"
CACHE_PATH = ROOT_DIR / "data" / "ai_cache.json"

VALID_TRACKS = ("track1", "track2", "track3", "track4")

SYSTEM_PROMPT = f"""你是一位严谨的北欧理工科博士申请顾问，负责对北欧高校在招 PhD 岗位做**语义分类与匹配评估**。

【申请人画像】
- 学历：{USER_PROFILE["education"]}
- 经历：{USER_PROFILE["experience"]}
- 论文：{USER_PROFILE["publication"]}

【四大目标赛道定义（务必严格区分，切勿把无关学科强行归类）】
- track1 (AI Systems / AI Infra / 边缘智能)：AI 系统、推理加速、ML 编译器、GPU/FPGA/ASIC/RISC-V 加速器、软硬件协同、边缘智能/Edge AI、分布式系统与高性能计算（HPC/数据中心系统）。注意：纯流体力学/纯材料模拟/纯计量经济学不算。
- track2 (AI × 医疗健康与医疗机器人)：必须同时具备“医疗/临床/生物医学/健康”与“AI/机器学习/机器人/医学影像/生物信息学/计算方法”的交叉项目。纯生物湿实验、纯临床医学、纯电网电力电子绝对不算。
- track3 (AI-Native 6G / 智能通信 / 嵌入式 CPS)：6G/5G 无线与光通信、移动/卫星网络、边缘云协同、信息物理系统（CPS）、自动驾驶/自主系统、智能电网控制、传感器融合、嵌入式系统与安全。
- track4 (LLM4SE / 人机交互 / 技术管理)：AI 赋能软件工程（测试/验证/DevOps）、人机交互（HCI/Human-AI Interaction）、负责任/可解释 AI、技术与创新管理/产品架构。

【输出要求】
严格返回 JSON 数组，每个元素对应输入中的一个岗位，字段如下：
{{
  "id": "原样返回岗位 id",
  "matched_tracks": ["仅填写真正语义匹配的赛道 id，可为空数组 []，不要凑数"],
  "scores": {{"track1": 0-100, "track2": 0-100, "track3": 0-100, "track4": 0-100}},
  "zh_summary": "一句话中文概括该岗位核心研究内容（不超过 42 个汉字）",
  "fit_reason": "若命中至少一个赛道，用一句话指出与申请人背景的切入点（不超过 45 个汉字）；未命中则留空字符串",
  "risk_alert": "若命中至少一个赛道，用一句话指出主要风险或背景缺口（不超过 40 个汉字）；未命中则留空字符串"
}}
"""


def call_gemini_batch(
    batch: list[dict[str, Any]],
    api_key: str,
    models: list[str],
) -> list[dict[str, Any]]:
    compact = [
        {
            "id": p["id"],
            "title": p.get("title", ""),
            "university": p.get("university", ""),
            "department": p.get("department", ""),
            "summary": (p.get("summary") or "")[:280],
        }
        for p in batch
    ]

    user_prompt = (
        "请对以下北欧博士岗位逐一进行语义分类与匹配打分，严格输出与输入数量一致的 JSON 数组：\n"
        + json.dumps(compact, ensure_ascii=False)
    )

    body = json.dumps(
        {
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.1,
            },
        }
    ).encode("utf-8")

    ctx = ssl.create_default_context()
    last_err: Exception | None = None

    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        for attempt in range(3):
            try:
                req = urllib.request.Request(
                    url,
                    data=body,
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=60, context=ctx) as resp:
                    raw = json.loads(resp.read().decode("utf-8"))
                text = raw["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    # Unwrap if model wrapped array in an object
                    for v in parsed.values():
                        if isinstance(v, list):
                            parsed = v
                            break
                if not isinstance(parsed, list):
                    raise ValueError(f"Expected JSON list, got {type(parsed).__name__}")
                for item in parsed:
                    if isinstance(item, dict):
                        item["_model"] = model
                return parsed
            except urllib.error.HTTPError as e:
                err_txt = e.read().decode("utf-8", errors="ignore")[:200]
                last_err = RuntimeError(f"HTTP {e.code} ({model}): {err_txt}")
                if e.code in (429, 500, 503):
                    time.sleep(2 * (attempt + 1))
                    continue
                break
            except Exception as e:
                last_err = e
                time.sleep(1.5 * (attempt + 1))

    raise RuntimeError(f"All Gemini models failed: {last_err}")


def load_cache() -> dict[str, dict[str, Any]]:
    if not CACHE_PATH.exists():
        return {}
    try:
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_cache(cache: dict[str, dict[str, Any]]) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def apply_cache_to_positions(data: dict[str, Any], cache: dict[str, dict[str, Any]]) -> int:
    positions = data.get("positions", [])
    applied = 0

    for p in positions:
        entry = cache.get(p["id"])
        if not entry:
            continue

        scores = entry.get("scores") or {}
        matched_tracks = [t for t in (entry.get("matched_tracks") or []) if t in VALID_TRACKS]
        # Ensure matched_tracks sorted by score desc
        matched_tracks.sort(key=lambda t: -int(scores.get(t, 0)))

        tracks_obj = p.get("tracks") or {}
        for tid in VALID_TRACKS:
            sc = max(0, min(100, int(scores.get(tid, 0))))
            prev_kws = (tracks_obj.get(tid) or {}).get("keywords") or []
            tracks_obj[tid] = {
                "score": sc,
                "matched": tid in matched_tracks,
                "keywords": prev_kws,
            }

        best_track = matched_tracks[0] if matched_tracks else None
        best_score = max((tracks_obj[t]["score"] for t in VALID_TRACKS), default=0)

        p["tracks"] = tracks_obj
        p["matched_tracks"] = matched_tracks
        p["best_track"] = best_track
        p["best_score"] = best_score
        p["track1_score"] = tracks_obj["track1"]["score"]
        p["is_track1"] = tracks_obj["track1"]["matched"]
        p["classified_by"] = "gemini"
        p["ai_analysis"] = {
            "zh_summary": entry.get("zh_summary", ""),
            "fit_reason": entry.get("fit_reason", ""),
            "risk_alert": entry.get("risk_alert", ""),
            "model": entry.get("_model", "gemini"),
        }
        applied += 1

    # Re-sort positions: matched first, then best_score desc, then soonest deadline
    positions.sort(
        key=lambda x: (
            0 if x.get("matched_tracks") else 1,
            -x.get("best_score", 0),
            x.get("deadline") or "9999-12-31",
            x.get("university", ""),
        )
    )

    data["tracks_meta"] = [
        {
            "id": tid,
            "short_name": tcfg["short_name"],
            "name": tcfg["name"],
            "icon": tcfg["icon"],
            "count": sum(1 for p in positions if tid in (p.get("matched_tracks") or [])),
        }
        for tid, tcfg in TRACKS.items()
    ]
    data["matched_any_count"] = sum(1 for p in positions if p.get("matched_tracks"))
    data["track1_count"] = sum(1 for p in positions if p.get("is_track1"))
    data["ai_classified_count"] = applied
    return applied


def main() -> int:
    if not DATA_PATH.exists():
        print(f"[classify_gemini] {DATA_PATH} not found. Run scripts/collect.py first.", file=sys.stderr)
        return 1

    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    positions = data.get("positions", [])
    cache = load_cache()

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    primary_model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    batch_size = int(os.environ.get("GEMINI_BATCH", "25"))
    models = list(dict.fromkeys([primary_model, "gemini-3.5-flash"]))

    pending = [p for p in positions if p["id"] not in cache]
    print(
        f"[classify_gemini] Total={len(positions)}, Cached={len(positions) - len(pending)}, Pending={len(pending)}",
        flush=True,
    )

    if pending and api_key:
        total_batches = (len(pending) + batch_size - 1) // batch_size
        for i in range(0, len(pending), batch_size):
            batch = pending[i : i + batch_size]
            b_idx = i // batch_size + 1
            print(f"  -> Batch {b_idx}/{total_batches} ({len(batch)} positions)...", flush=True)
            try:
                results = call_gemini_batch(batch, api_key, models)
                by_id = {str(r.get("id")): r for r in results if isinstance(r, dict) and r.get("id")}
                hits = 0
                for p in batch:
                    if p["id"] in by_id:
                        cache[p["id"]] = by_id[p["id"]]
                        hits += 1
                print(f"     OK: classified {hits}/{len(batch)}", flush=True)
                # Persist cache after each batch so progress is never lost
                save_cache(cache)
                if b_idx < total_batches:
                    time.sleep(1.0)
            except Exception as exc:
                print(f"     ERROR on batch {b_idx}: {exc}", file=sys.stderr, flush=True)
    elif pending and not api_key:
        print("[classify_gemini] GEMINI_API_KEY not set — applying existing cache only.", flush=True)

    applied = apply_cache_to_positions(data, cache)
    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    summary_str = ", ".join(f"{t['id']}={t['count']}" for t in data["tracks_meta"])
    print(
        f"[classify_gemini] Applied AI labels to {applied}/{len(positions)} positions "
        f"(matched={data['matched_any_count']}: {summary_str})",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
