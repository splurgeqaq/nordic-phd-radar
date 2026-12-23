#!/usr/bin/env python3
"""
Nordic PhD Radar — Multi-University Collector (Adapter Architecture)
Collects live PhD positions from 21 flagship Nordic STEM universities across
Sweden, Finland, Denmark, Norway, and Iceland using reusable ATS adapters:
  - Varbi adapter:        KTH, Uppsala, Lund, Umeå, Karolinska (KI), Oulu
  - ReachMee adapter:     Chalmers, Linköping (LiU), Luleå (LTU), Gothenburg (GU)
  - TalentAdore adapter:  University of Turku (UTU), LUT University
  - LAURA / TUNI adapter: Tampere University (TAU)
  - Jobbnorge adapter:    NTNU, University of Oslo (UiO)
  - Oracle API adapter:   DTU
  - SuccessFactors:       University of Helsinki
  - 50skills JSON API:    Reykjavik University (RU)
  - Drupal / Embedded:    Aalto University, Aarhus University, University of Iceland (HÍ)

Zero external dependencies (Python 3.10+ stdlib only).
Outputs structured JSON to docs/data/positions.json.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import re
import ssl
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from typing import Any

from config import COUNTRY_NAMES, NORDIC_SALARY_REFERENCE, TRACKS

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_PATH = ROOT_DIR / "docs" / "data" / "positions.json"

PHD_TITLE_RE = re.compile(
    r"\b(phd|ph\.d\.|doctoral|doktorand|stipendiat)\b", re.IGNORECASE
)
# Exclude non-PhD roles that merely mention "PhD" (e.g., "PhD retreat coordinator", "Post-doctoral fellow")
NON_PHD_ROLE_RE = re.compile(
    r"\b(coordinator|administrator|advisor|adviser|secretary|officer|assistant\s+professor|associate\s+professor|postdoc|post-doc|postdoctoral|post-doctoral)\b",
    re.IGNORECASE,
)

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def is_phd_title(title: str) -> bool:
    if not PHD_TITLE_RE.search(title):
        return False
    if NON_PHD_ROLE_RE.search(title) and not re.search(
        r"\b(phd\s+(?:student|candidate|fellow|position|scholarship)|doctoral\s+(?:student|researcher|candidate|fellow)|doktorand|stipendiat)\b",
        title,
        re.IGNORECASE,
    ):
        return False
    return True


def fetch_url(url: str, headers: dict[str, str] | None = None, timeout: int = 18) -> str:
    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if headers:
        req_headers.update(headers)
    ctx = ssl.create_default_context()
    last_err: Exception | None = None
    for _ in range(2):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return resp.read().decode("utf-8", errors="ignore")
        except Exception as exc:
            last_err = exc
    assert last_err is not None
    raise last_err


def strip_html(raw: str) -> str:
    if not raw:
        return ""
    cleaned = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize_date(raw: str | None) -> str | None:
    """Normalize common Nordic date formats into YYYY-MM-DD."""
    if not raw:
        return None
    s = raw.strip()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    months = {
        "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
        "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
        "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
        "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
    }
    m = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", s)
    if m and m.group(2).lower() in months:
        return f"{m.group(3)}-{months[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    m = re.search(r"([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})", s)
    if m and m.group(1).lower() in months:
        return f"{m.group(3)}-{months[m.group(1).lower()]:02d}-{int(m.group(2)):02d}"
    return None


def make_id(source: str, url: str) -> str:
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
    slug = re.sub(r"[^a-z0-9]+", "", source.lower())[:8]
    return f"{slug}-{digest}"


# ---------------------------------------------------------------------------
# Unified Structured Extraction & 4-Track Scoring
# ---------------------------------------------------------------------------


BOILERPLATE_CUT_RE = re.compile(
    r"\b(what we offer|our offer|about the department|about the university|about chalmers|"
    r"about kth|about aalto|about uppsala|about lund|about dtu|about ntnu|"
    r"working at|union representatives|trade union|application procedure|how to apply|"
    r"equal opportunities|benefits|salary and employment|contract terms)\b",
    re.IGNORECASE,
)


def extract_scoring_text(title: str, full_text: str) -> str:
    """Keep only the project/position description, stripping department/welfare boilerplate."""
    if not full_text:
        return title
    # Keep first ~2200 chars of body, and cut at boilerplate section headers if past char 350
    snippet = full_text[:2400]
    m = BOILERPLATE_CUT_RE.search(snippet, 350)
    if m:
        snippet = snippet[: m.start()]
    return f"{title} {snippet}".strip()


def score_track(track_cfg: dict[str, Any], title_lower: str, scoring_lower: str) -> dict[str, Any]:
    matched_high: list[str] = []
    matched_med: list[str] = []
    title_hits = 0
    score = 0

    for kw in track_cfg["high"]:
        k = kw.strip()
        pat = re.compile(rf"\b{re.escape(k)}\b", re.IGNORECASE)
        in_title = bool(pat.search(title_lower))
        if in_title or pat.search(scoring_lower):
            matched_high.append(k)
            if in_title:
                title_hits += 1
                score += 26
            else:
                score += 14

    for kw in track_cfg["medium"]:
        k = kw.strip()
        pat = re.compile(rf"\b{re.escape(k)}\b", re.IGNORECASE)
        in_title = bool(pat.search(title_lower))
        if in_title or pat.search(scoring_lower):
            matched_med.append(k)
            if in_title:
                title_hits += 1
                score += 14
            else:
                score += 7

    # Cross-discipline pair check (e.g. Track 2 requires BOTH medical AND AI/CS/robotics)
    pair_ok = True
    req_pair = track_cfg.get("require_pair")
    if req_pair:
        for group in req_pair:
            if not any(re.search(rf"\b{re.escape(term)}\b", scoring_lower, re.IGNORECASE) for term in group):
                pair_ok = False
                break

    if not pair_ok:
        score = min(score, 12)

    score = min(100, score)
    keywords = list(dict.fromkeys(matched_high + matched_med))[:8]

    # High-precision match bar:
    # - must satisfy pair constraint (if any)
    # - AND either hit in title (with >=1 high or score>=20) OR strong body signal (>=2 keywords & score>=24)
    matched = pair_ok and (
        (title_hits >= 1 and (len(matched_high) >= 1 or score >= 20))
        or (len(matched_high) >= 1 and len(keywords) >= 2 and score >= 21)
        or (len(keywords) >= 3 and score >= 28)
    )
    return {"score": score, "matched": matched, "keywords": keywords}


def analyze_position(pos: dict[str, Any], full_text: str) -> dict[str, Any]:
    """Extract structured Nordic PhD fields and compute 4-track match scores."""
    title = pos.get("title", "")
    dept = pos.get("department", "")
    combined_lower = f"{title} {dept} {full_text}".lower()
    title_lower = title.lower()
    scoring_lower = extract_scoring_text(title, full_text).lower()

    tracks_result: dict[str, dict[str, Any]] = {}
    for tid, tcfg in TRACKS.items():
        tracks_result[tid] = score_track(tcfg, title_lower, scoring_lower)

    matched_tracks = [
        tid for tid, res in sorted(tracks_result.items(), key=lambda kv: -kv[1]["score"]) if res["matched"]
    ]
    best_track = matched_tracks[0] if matched_tracks else None
    best_score = max((r["score"] for r in tracks_result.values()), default=0)

    # Combine top matched keywords across matched tracks (or best track)
    all_kws: list[str] = []
    for tid in matched_tracks or list(tracks_result.keys()):
        all_kws.extend(tracks_result[tid]["keywords"])
    matched_keywords = list(dict.fromkeys(all_kws))[:8]

    t1 = tracks_result["track1"]
    score = t1["score"]
    is_track1 = t1["matched"]

    country = pos["country_code"]
    contract_type = "salaried_employment"
    contract_note = "标准北欧雇员制博士岗位（带薪劳动合同）"
    if country == "DK":
        contract_note = "丹麦高校博士虽常称 PhD fellowship/scholarship，但属于 AC 工会正式带薪雇员合同（含养老金）"
    elif country == "FI":
        if re.search(r"\b(grant|stipend|apuraha|without salary|unpaid)\b", combined_lower) and not re.search(
            r"\b(salary|salaried|employment contract|employed)\b", combined_lower
        ):
            contract_type = "scholarship_or_grant"
            contract_note = "疑似奖学金/Grant 型岗位，可能为 B 签（需重点核实是否为雇员合同）"
        else:
            contract_note = "芬兰大学带薪雇员岗位（签约前仍建议确认属于 employment contract / A 签）"
    elif country == "SE":
        contract_note = "瑞典 Doktorand 正式雇员合同（计入永居与社保）"
    elif country == "NO":
        contract_note = "挪威 Stipendiat 正式雇员合同（计入永居与社保）"
    elif country == "IS":
        if re.search(r"\b(grant|stipend|without salary|unpaid)\b", combined_lower) and not re.search(
            r"\b(salary|salaried|employment contract|employed|funded|full[- ]time)\b", combined_lower
        ):
            contract_type = "scholarship_or_grant"
            contract_note = "疑似奖学金/Grant 型岗位，需核实是否属于雇员合同与专家工签资格"
        else:
            contract_note = "冰岛带薪博士岗位（确认受雇合同后可办专家工签，毕业满 3 年可转永居）"

    salary_match = re.search(
        r"((?:NOK|SEK|DKK|ISK|EUR|€)\s?\d[\d\s,.]{2,12}(?:\s?[-–]\s?(?:NOK|SEK|DKK|ISK|EUR|€)?\s?\d[\d\s,.]{2,12})?(?:\s*(?:per\s+(?:month|year)|/\s*(?:month|year)|gross|annually|monthly))?)",
        full_text,
        re.IGNORECASE,
    )
    if salary_match:
        salary_info = f"原文提及：{salary_match.group(1).strip()}（参考：{NORDIC_SALARY_REFERENCE[country]}）"
    else:
        salary_info = NORDIC_SALARY_REFERENCE[country]

    dur_match = re.search(
        r"(\b[345]\s*(?:-|\s)?years?\b(?:\s*\([^)]{0,45}\))?)",
        full_text,
        re.IGNORECASE,
    )
    if dur_match:
        duration = dur_match.group(1).strip()
    else:
        duration = {
            "SE": "通常 4–5 年（含至多 20% 教学）",
            "NO": "通常 3–4 年（4 年含 25% 教学）",
            "DK": "通常 3 年全职",
            "FI": "通常 4 年全职",
            "IS": "通常 3–4 年全职",
        }[country]

    ects_patterns = [
        r"(120\s*ects)",
        r"(240\s*ects)",
        r"(two[- ]year\s+master)",
        r"(2[- ]year\s+master)",
        r"(30\s*ects\s+(?:master|thesis|degree project))",
        r"(second[- ]cycle\s+(?:level|degree)[^.]{0,60})",
    ]
    ects_hits = []
    for pat in ects_patterns:
        m = re.search(pat, full_text, re.IGNORECASE)
        if m:
            ects_hits.append(m.group(1).strip())
    ects_warning = len(ects_hits) > 0
    if ects_warning:
        ects_note = f"原文提及 {', '.join(dict.fromkeys(ects_hits)[:2])} —— 1年制授课硕需核实学分/论文折算资格"
    elif country in ("NO", "DK", "SE", "IS"):
        ects_note = "原文未硬性写出 120 ECTS，但北欧高校普遍默认 2 年硕等效，建议发邮件确认 4+1（含硕士论文）是否合规"
    else:
        ects_note = "未见 120 ECTS 硬性限制；建议附上 CUHK 硕士论文英文证明"

    eng_match = re.search(
        r"((?:IELTS|TOEFL|English proficiency|command of English)[^.]{0,120}\.)",
        full_text,
        re.IGNORECASE,
    )
    if eng_match:
        english_req = eng_match.group(1).strip()
    else:
        english_req = "要求流利英文听说读写（未注明具体分数线，港中文全英授课可咨询是否豁免雅思）"

    proposal_required = bool(
        re.search(r"\b(research proposal|research plan|project description)\b", combined_lower)
    )

    summary = pos.get("summary") or ""
    if not summary and full_text:
        excerpt = full_text[:400].strip()
        if len(full_text) > 400:
            excerpt = excerpt.rsplit(" ", 1)[0] + "..."
        summary = excerpt

    pos.update(
        {
            "tracks": tracks_result,
            "matched_tracks": matched_tracks,
            "best_track": best_track,
            "best_score": best_score,
            "track1_score": score,
            "is_track1": is_track1,
            "matched_keywords": matched_keywords,
            "contract_type": contract_type,
            "contract_note": contract_note,
            "salary_info": salary_info,
            "duration": duration,
            "ects_warning": ects_warning,
            "ects_note": ects_note,
            "english_requirement": english_req,
            "proposal_required": proposal_required,
            "summary": summary,
        }
    )
    return pos


def enrich_detail_pages(
    candidates: list[dict[str, Any]],
    max_workers: int = 8,
    max_detail_fetch: int = 40,
) -> list[dict[str, Any]]:
    """Fetch detail HTML in parallel (capped to keep CI fast) and run analyze_position."""

    def worker(idx_item: tuple[int, dict[str, Any]]) -> dict[str, Any]:
        idx, item = idx_item
        base_text = f"{item.get('title', '')} {item.get('department', '')} {item.get('summary', '')}"
        if idx >= max_detail_fetch:
            return analyze_position(item, base_text)
        try:
            html = fetch_url(item["url"], timeout=12)
            main_m = re.search(r"<main[^>]*>(.*?)</main>", html, flags=re.S | re.I)
            text = strip_html(main_m.group(1) if main_m else html)
            if not item.get("deadline"):
                dl_m = re.search(
                    r"(?:Last application date|Application deadline|Deadline|Apply by|closes on|no later than)[^0-9A-Za-z]{0,25}(\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.\d{4}|\d{1,2}\s+[A-Za-z]+\s+\d{4}|[A-Za-z]+\s+\d{1,2},?\s+\d{4})",
                    text,
                    re.I,
                )
                if dl_m:
                    item["deadline"] = normalize_date(dl_m.group(1))
            if not item.get("summary"):
                jd_m = re.search(r"(?:Job description|Project description|About the position|Duties|Description)\s+(.{80,420})", text, re.I)
                if jd_m:
                    item["summary"] = jd_m.group(1).strip().rsplit(" ", 1)[0] + "..."
            return analyze_position(item, text)
        except Exception:
            return analyze_position(item, base_text)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        return list(ex.map(worker, enumerate(candidates)))


# ---------------------------------------------------------------------------
# Reusable Adapter 1: Varbi (Uppsala, Lund, Oulu) + KTH custom Varbi wrapper
# ---------------------------------------------------------------------------


def collect_varbi(
    uni_name: str,
    short_source: str,
    country_code: str,
    list_url: str,
    default_city: str,
) -> list[dict[str, Any]]:
    html = fetch_url(list_url)
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, flags=re.S | re.I)
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()

    for row in rows:
        m_link = re.search(r'<a[^>]+href="([^"]*jobID[:%]\d+[^"]*)"[^>]*>(.*?)</a>', row, re.S | re.I)
        if not m_link:
            continue
        job_url = unescape(m_link.group(1))
        if job_url.startswith("/"):
            origin = re.match(r"https?://[^/]+", list_url).group(0)
            job_url = origin + job_url
        title = strip_html(m_link.group(2))
        if not is_phd_title(title) or job_url in seen:
            continue
        seen.add(job_url)

        tds = [strip_html(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S | re.I)]
        city = tds[1] if len(tds) > 1 and tds[1] else default_city
        dept = tds[2] if len(tds) > 2 and tds[2] else uni_name
        deadline = normalize_date(tds[3]) if len(tds) > 3 else None

        candidates.append(
            {
                "id": make_id(short_source, job_url),
                "title": title,
                "university": uni_name,
                "country": COUNTRY_NAMES[country_code]["zh"],
                "country_code": country_code,
                "city": city,
                "department": dept,
                "deadline": deadline,
                "posted_date": None,
                "url": job_url,
                "source": f"{short_source} (Varbi)",
            }
        )
    return enrich_detail_pages(candidates)


def collect_kth() -> list[dict[str, Any]]:
    base = "https://www.kth.se"
    html = fetch_url(f"{base}/lediga-jobb?l=en")
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, flags=re.S | re.I)
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()

    for row in rows:
        m_link = re.search(r'<a[^>]+href="(/lediga-jobb/\d+\?l=en)"[^>]*>(.*?)</a>', row, re.S)
        if not m_link:
            continue
        href, raw_title = m_link.group(1), m_link.group(2)
        title = strip_html(raw_title)
        full_url = base + href
        if not is_phd_title(title) or full_url in seen:
            continue
        seen.add(full_url)

        tds = [strip_html(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S | re.I)]
        candidates.append(
            {
                "id": make_id("kth", full_url),
                "title": title,
                "university": "KTH Royal Institute of Technology",
                "country": COUNTRY_NAMES["SE"]["zh"],
                "country_code": "SE",
                "city": (tds[1] if len(tds) > 1 and tds[1] else "Stockholm"),
                "department": (tds[2] if len(tds) > 2 and tds[2] else "KTH"),
                "deadline": normalize_date(tds[3]) if len(tds) > 3 else None,
                "posted_date": None,
                "url": full_url,
                "source": "KTH (Varbi)",
            }
        )
    return enrich_detail_pages(candidates)


# ---------------------------------------------------------------------------
# Reusable Adapter 2: ReachMee (Chalmers, Linköping University)
# ---------------------------------------------------------------------------


def collect_reachmee(
    uni_name: str,
    short_source: str,
    country_code: str,
    list_url: str,
    default_city: str,
) -> list[dict[str, Any]]:
    html = fetch_url(list_url)
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, flags=re.S | re.I)
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()

    for row in rows:
        m_link = re.search(
            r"""<a[^>]+href=['"]([^'"]*job_id=\d+[^'"]*)['"][^>]*>(.*?)</a>""",
            row,
            flags=re.S | re.I,
        )
        if not m_link:
            continue
        job_url = unescape(m_link.group(1))
        title = strip_html(m_link.group(2))
        if not is_phd_title(title) or job_url in seen:
            continue
        seen.add(job_url)

        dl_m = re.search(r"(\d{4}-\d{2}-\d{2})", row)
        deadline = dl_m.group(1) if dl_m else None
        tds = [strip_html(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S | re.I)]
        dept = uni_name
        if len(tds) >= 3:
            # Often one column holds department/organization
            for cell in tds:
                if cell and cell != title and not re.search(r"\d{4}-\d{2}-\d{2}|deadline", cell, re.I) and len(cell) > 3:
                    dept = cell
                    break

        candidates.append(
            {
                "id": make_id(short_source, job_url),
                "title": title,
                "university": uni_name,
                "country": COUNTRY_NAMES[country_code]["zh"],
                "country_code": country_code,
                "city": default_city,
                "department": dept,
                "deadline": deadline,
                "posted_date": None,
                "url": job_url,
                "source": f"{short_source} (ReachMee)",
            }
        )
    return enrich_detail_pages(candidates)


# ---------------------------------------------------------------------------
# Reusable Adapter 3: Jobbnorge University Pages (NTNU, University of Oslo)
# ---------------------------------------------------------------------------


def collect_jobbnorge_page(
    uni_name: str,
    short_source: str,
    country_code: str,
    list_url: str,
    default_city: str,
) -> list[dict[str, Any]]:
    html = fetch_url(list_url, timeout=18)
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, flags=re.S | re.I)
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()

    # Try structured table rows first (NTNU uses <tr>), fallback to raw links (UiO uses <li>/<a>)
    for row in rows:
        m_link = re.search(
            r'<a[^>]+href="(https://www\.jobbnorge\.no/en/available-jobs/job/\d+/[^"]+)"[^>]*>(.*?)</a>',
            row,
            flags=re.S | re.I,
        )
        if not m_link:
            continue
        job_url = unescape(m_link.group(1))
        title = re.sub(r"\s*\(jobbnorge\.no\)\s*$", "", strip_html(m_link.group(2)), flags=re.I).strip()
        if not is_phd_title(title) or job_url in seen:
            continue
        seen.add(job_url)

        tds = [strip_html(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S | re.I)]
        dept = uni_name
        if tds:
            rest = tds[0].replace(title, "").replace("(jobbnorge.no)", "").strip(" |-–")
            if rest:
                dept = rest
        city = tds[3] if len(tds) > 3 and tds[3] else default_city
        deadline = normalize_date(tds[4]) if len(tds) > 4 else None

        candidates.append(
            {
                "id": make_id(short_source, job_url),
                "title": title,
                "university": uni_name,
                "country": COUNTRY_NAMES[country_code]["zh"],
                "country_code": country_code,
                "city": city,
                "department": dept,
                "deadline": deadline,
                "posted_date": None,
                "url": job_url,
                "source": f"{short_source} (Jobbnorge)",
            }
        )

    if not candidates:
        for job_url, raw_title in re.findall(
            r'<a[^>]+href="(https://www\.jobbnorge\.no/en/available-jobs/job/\d+/[^"]+)"[^>]*>(.*?)</a>',
            html,
            flags=re.S | re.I,
        ):
            job_url = unescape(job_url)
            title = re.sub(r"\s*\(jobbnorge\.no\)\s*$", "", strip_html(raw_title), flags=re.I).strip()
            if not is_phd_title(title) or job_url in seen:
                continue
            seen.add(job_url)
            candidates.append(
                {
                    "id": make_id(short_source, job_url),
                    "title": title,
                    "university": uni_name,
                    "country": COUNTRY_NAMES[country_code]["zh"],
                    "country_code": country_code,
                    "city": default_city,
                    "department": uni_name,
                    "deadline": None,
                    "posted_date": None,
                    "url": job_url,
                    "source": f"{short_source} (Jobbnorge)",
                }
            )

    def enrich_jobbnorge(item: dict[str, Any]) -> dict[str, Any]:
        meta_text = f"{item['title']} {item['department']}"
        try:
            detail_html = fetch_url(item["url"], timeout=10)
            m_desc = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]+)"', detail_html, re.I)
            if m_desc:
                desc = unescape(m_desc.group(1)).strip()
                item["summary"] = desc
                meta_text = f"{meta_text} {desc}"
        except Exception:
            pass
        if not item.get("summary"):
            item["summary"] = f"{item['university']}（{item['department']}）博士岗位，工作地点：{item['city']}。点击前往 Jobbnorge 查看完整职位要求与导师联系方式。"
        return analyze_position(item, meta_text)

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        return list(ex.map(enrich_jobbnorge, candidates))


# ---------------------------------------------------------------------------
# Adapter 4: Aalto University (Finland — Drupal pagination)
# ---------------------------------------------------------------------------


def collect_aalto() -> list[dict[str, Any]]:
    base = "https://www.aalto.fi"
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()

    for page in range(5):
        try:
            html = fetch_url(f"{base}/en/open-positions?page={page}", timeout=14)
        except Exception:
            break
        links = re.findall(
            r'<a[^>]+href="(/en/open-positions/[^"?#]+)"[^>]*>(.*?)</a>', html, flags=re.S | re.I
        )
        found_new = 0
        for href, raw_title in links:
            full_url = base + href
            title = strip_html(raw_title)
            if full_url in seen or not title:
                continue
            seen.add(full_url)
            found_new += 1
            if not is_phd_title(title):
                continue
            candidates.append(
                {
                    "id": make_id("aalto", full_url),
                    "title": title,
                    "university": "Aalto University",
                    "country": COUNTRY_NAMES["FI"]["zh"],
                    "country_code": "FI",
                    "city": "Espoo / Helsinki",
                    "department": "Aalto University",
                    "deadline": None,
                    "posted_date": None,
                    "url": full_url,
                    "source": "Aalto 官网",
                }
            )
        if found_new == 0:
            break

    return enrich_detail_pages(candidates)


# ---------------------------------------------------------------------------
# Adapter 5: University of Helsinki (Finland — SuccessFactors)
# ---------------------------------------------------------------------------


def collect_helsinki() -> list[dict[str, Any]]:
    base = "https://jobs.helsinki.fi"
    html = fetch_url(f"{base}/search/?q=doctoral&locale=en_US", timeout=15)
    rows = re.findall(r'<tr[^>]*class="data-row"[^>]*>(.*?)</tr>', html, flags=re.S | re.I)
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()

    for row in rows:
        m_link = re.search(r'<a[^>]+href="(/job/[^"]+)"[^>]*>(.*?)</a>', row, re.S)
        if not m_link:
            continue
        job_url = base + unescape(m_link.group(1))
        title = strip_html(m_link.group(2))
        if not is_phd_title(title) or job_url in seen:
            continue
        seen.add(job_url)

        row_text = strip_html(row)
        dl_m = re.search(r"(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|\d{1,2}\.\d{1,2}\.\d{4}|\d{4}-\d{2}-\d{2})", row_text)
        candidates.append(
            {
                "id": make_id("helsinki", job_url),
                "title": title,
                "university": "University of Helsinki",
                "country": COUNTRY_NAMES["FI"]["zh"],
                "country_code": "FI",
                "city": "Helsinki",
                "department": "University of Helsinki",
                "deadline": normalize_date(dl_m.group(1)) if dl_m else None,
                "posted_date": None,
                "url": job_url,
                "source": "Helsinki (SuccessFactors)",
            }
        )
    return enrich_detail_pages(candidates)


# ---------------------------------------------------------------------------
# Adapter 6: DTU (Denmark — Oracle Recruiting Cloud REST API)
# ---------------------------------------------------------------------------


def collect_dtu() -> list[dict[str, Any]]:
    api_url = (
        "https://efzu.fa.em2.oraclecloud.com/hcmRestApi/resources/latest/"
        "recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations"
        "&finder=findReqs;siteNumber=CX_1,limit=50,keyword=%22PhD%22,sortBy=POSTING_DATES_DESC"
    )
    raw = fetch_url(api_url, headers={"Accept": "application/json"}, timeout=18)
    data = json.loads(raw)
    reqs = data.get("items", [{}])[0].get("requisitionList", [])

    candidates: list[dict[str, Any]] = []
    for r in reqs:
        title = (r.get("Title") or "").strip()
        if not is_phd_title(title):
            continue
        req_id = str(r.get("Id", ""))
        job_url = f"https://efzu.fa.em2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/{req_id}"
        dept = "DTU"
        if " - DTU" in title:
            dept = "DTU" + title.split(" - DTU", 1)[1].strip()
        candidates.append(
            {
                "id": make_id("dtu", job_url),
                "req_id": req_id,
                "title": title,
                "university": "Technical University of Denmark (DTU)",
                "country": COUNTRY_NAMES["DK"]["zh"],
                "country_code": "DK",
                "city": r.get("PrimaryLocation") or "Kgs. Lyngby",
                "department": dept,
                "deadline": normalize_date(r.get("PostingEndDate")),
                "posted_date": normalize_date(r.get("PostedDate")),
                "summary": strip_html(r.get("ShortDescriptionStr") or ""),
                "url": job_url,
                "source": "DTU (Oracle API)",
            }
        )

    def enrich_dtu(item: dict[str, Any]) -> dict[str, Any]:
        req_id = item.pop("req_id", "")
        try:
            detail_api = (
                "https://efzu.fa.em2.oraclecloud.com/hcmRestApi/resources/latest/"
                f"recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder=ById;Id=%22{req_id}%22,siteNumber=CX_1"
            )
            detail_data = json.loads(fetch_url(detail_api, headers={"Accept": "application/json"}, timeout=14))
            d_item = detail_data.get("items", [{}])[0]
            if d_item.get("ExternalPostedEndDate"):
                item["deadline"] = normalize_date(d_item["ExternalPostedEndDate"])
            desc = strip_html(d_item.get("ExternalDescriptionStr") or "")
            qual = strip_html(d_item.get("ExternalQualificationsStr") or "")
            full_text = f"{desc} {qual}".strip()
            if not item.get("deadline"):
                dl_m = re.search(
                    r"(?:deadline|submit your online application no later than|apply by)[^0-9A-Za-z]{0,25}(\d{1,2}\s+[A-Za-z]+\s+\d{4}|[A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2})",
                    full_text,
                    re.I,
                )
                if dl_m:
                    item["deadline"] = normalize_date(dl_m.group(1))
            return analyze_position(item, full_text or item.get("summary", ""))
        except Exception:
            return analyze_position(item, item.get("summary", "") or item["title"])

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        return list(ex.map(enrich_dtu, candidates))


# ---------------------------------------------------------------------------
# Adapter 7: Aarhus University (Denmark — Embedded JSON)
# ---------------------------------------------------------------------------


def collect_aarhus() -> list[dict[str, Any]]:
    base = "https://international.au.dk"
    html = fetch_url(f"{base}/about/profile/vacant-positions", timeout=16)
    # Extract embedded JSON objects containing "deadline_date" and "link"
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()

    # Locate the JSON array assigned in script
    m_arr = re.search(r"(\[\{\"title\":.*?\}\])", html, re.S)
    items: list[dict[str, Any]] = []
    if m_arr:
        try:
            items = json.loads(m_arr.group(1))
        except Exception:
            items = []

    for it in items:
        title = (it.get("title") or "").strip()
        link = (it.get("link") or "").strip()
        if not is_phd_title(title) or not link:
            continue
        job_url = link if link.startswith("http") else base + link
        if job_url in seen:
            continue
        seen.add(job_url)

        loc = it.get("location") or {}
        city = loc.get("name") if isinstance(loc, dict) else "Aarhus"
        dept = it.get("faculty") or "Aarhus University"
        raw_unit = it.get("3rd_unit") or ""
        if ":" in raw_unit:
            dept = raw_unit.split(":", 1)[1].strip()

        candidates.append(
            {
                "id": make_id("aarhus", job_url),
                "title": title,
                "university": "Aarhus University (AU)",
                "country": COUNTRY_NAMES["DK"]["zh"],
                "country_code": "DK",
                "city": city or "Aarhus",
                "department": dept,
                "deadline": normalize_date(it.get("deadline_date")),
                "posted_date": normalize_date(it.get("registered_date")),
                "summary": strip_html(it.get("teaser") or ""),
                "url": job_url,
                "source": "Aarhus 官网",
            }
        )

    return enrich_detail_pages(candidates)


# ---------------------------------------------------------------------------
# Adapter 7: Tampere University (tuni.fi + LAURA rekrytointi)
# ---------------------------------------------------------------------------


def collect_tampere() -> list[dict[str, Any]]:
    list_url = "https://www.tuni.fi/en/tau/work-with-us/open-positions"
    html = fetch_url(list_url, timeout=18)
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()

    cards = re.findall(
        r"<h3[^>]*>\s*<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>\s*</h3>.*?Application period ends:\s*([0-9-]+)",
        html,
        flags=re.S | re.I,
    )
    for raw_url, raw_title, raw_ddl in cards:
        title = strip_html(raw_title)
        if not is_phd_title(title):
            continue
        job_url = unescape(raw_url).strip()
        if job_url.startswith("/"):
            job_url = "https://www.tuni.fi" + job_url
        if "rekrytointi.com" in job_url and "lang=" not in job_url:
            sep = "&" if "?" in job_url else "?"
            job_url = f"{job_url}{sep}lang=en"
        if job_url in seen:
            continue
        seen.add(job_url)

        candidates.append(
            {
                "id": make_id("tampere", job_url),
                "title": title,
                "university": "Tampere University",
                "country": COUNTRY_NAMES["FI"]["zh"],
                "country_code": "FI",
                "city": "Tampere",
                "department": "Tampere University",
                "deadline": normalize_date(raw_ddl),
                "posted_date": None,
                "summary": "",
                "url": job_url,
                "source": "Tampere (LAURA)",
            }
        )

    return enrich_detail_pages(candidates)


# ---------------------------------------------------------------------------
# Reusable Adapter 8: TalentAdore JSON v4 (University of Turku, LUT)
# ---------------------------------------------------------------------------


def collect_talentadore(
    uni_name: str,
    short_source: str,
    country_code: str,
    api_url: str,
    default_city: str,
    include_junior_researcher: bool = False,
) -> list[dict[str, Any]]:
    raw = fetch_url(api_url, headers={"Accept": "application/json"}, timeout=18)
    payload = json.loads(raw)
    jobs = payload.get("jobs", []) if isinstance(payload, dict) else payload
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    for it in jobs:
        if not isinstance(it, dict):
            continue
        title = (it.get("name") or "").strip()
        is_phd = is_phd_title(title) or (
            include_junior_researcher and bool(re.search(r"\bjunior\s+researcher\b", title, re.I))
        )
        if not is_phd:
            continue
        job_url = (it.get("link") or "").strip()
        if not job_url or job_url in seen:
            continue
        seen.add(job_url)

        full_text = (it.get("description_text") or "").strip()
        if not full_text:
            full_text = strip_html(it.get("description_html") or "")
        summary = ""
        if full_text:
            summary = full_text[:360].rsplit(" ", 1)[0] + ("..." if len(full_text) > 360 else "")

        pos = {
            "id": make_id(short_source, job_url),
            "title": title,
            "university": uni_name,
            "country": COUNTRY_NAMES[country_code]["zh"],
            "country_code": country_code,
            "city": (it.get("city") or "").strip() or default_city,
            "department": (it.get("business_unit_name") or "").strip() or uni_name,
            "deadline": normalize_date(it.get("due_date")),
            "posted_date": normalize_date(it.get("start_date")),
            "summary": summary,
            "url": job_url,
            "source": f"{short_source} (TalentAdore)",
        }
        results.append(analyze_position(pos, full_text or title))

    return results


# ---------------------------------------------------------------------------
# Adapter 9: University of Iceland (HÍ — Drupal Vacancies + Accordion)
# ---------------------------------------------------------------------------


def collect_university_of_iceland() -> list[dict[str, Any]]:
    list_url = "https://english.hi.is/about-ui/working-ui/vacancies"
    html = fetch_url(list_url, timeout=18)
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    # Narrow to the vacancies section when present
    sec_m = re.search(r'paragraph--vacancies[^>]*>(.*?)(?:block-socialsharingblock|$)', html, flags=re.S | re.I)
    scope = sec_m.group(1) if sec_m else html

    # Each vacancy is wrapped in <div id="..."> <div class="text"><div class="starf ...">...<qz-accordion>...</qz-accordion></div>
    blocks = re.findall(
        r'<div\s+id="([^"]+)"[^>]*>\s*<div\s+class="text">\s*<div\s+class="starf[^"]*">(.*?)</qz-accordion>',
        scope,
        flags=re.S | re.I,
    )
    for anchor_id, block in blocks:
        m_h2 = re.search(r"<h2[^>]*>\s*(?:<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>)?(.*?)(?:</a>)?\s*</h2>", block, flags=re.S | re.I)
        if not m_h2:
            continue
        title = strip_html(m_h2.group(2))
        if not is_phd_title(title):
            continue

        # Link directly to the English job card anchor on english.hi.is (contains full English description + Apply link)
        job_url = f"{list_url}#{anchor_id}"
        if job_url in seen:
            continue
        seen.add(job_url)

        m_lead = re.search(r"</h2>\s*(.*?)</div>\s*</div>", block, flags=re.S | re.I)
        lead_summary = strip_html(m_lead.group(1)) if m_lead else ""
        full_text = strip_html(block)

        dl_m = re.search(
            r"Application\s+deadline\s+is\s+(\d{1,2}\.\d{1,2}\.\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]+\s+\d{4})",
            full_text,
            flags=re.I,
        )
        deadline = normalize_date(dl_m.group(1)) if dl_m else None

        dept = "University of Iceland"
        dept_m = re.search(
            r"\b((?:Faculty|Department|School|Institute)\s+of\s+[A-Z][A-Za-z&,\s-]{2,60}?)(?:\s+at\s+the\s+University|[.,;])",
            full_text,
        )
        if dept_m:
            dept = dept_m.group(1).strip()

        summary = lead_summary
        if summary and len(summary) > 380:
            summary = summary[:380].rsplit(" ", 1)[0] + "..."

        pos = {
            "id": make_id("hi", job_url),
            "title": title,
            "university": "University of Iceland (HÍ)",
            "country": COUNTRY_NAMES["IS"]["zh"],
            "country_code": "IS",
            "city": "Reykjavík",
            "department": dept,
            "deadline": deadline,
            "posted_date": None,
            "summary": summary,
            "url": job_url,
            "source": "University of Iceland 官网",
        }
        results.append(analyze_position(pos, full_text or title))

    return results


# ---------------------------------------------------------------------------
# Reusable Adapter 10: 50skills Static Jobs JSON API (Reykjavik University)
# ---------------------------------------------------------------------------


def collect_50skills(
    uni_name: str,
    short_source: str,
    country_code: str,
    company_slug: str,
    default_city: str,
) -> list[dict[str, Any]]:
    api_url = f"https://static-jobs-api.50skills.app/public/{company_slug.lower()}/jobs.json"
    raw = fetch_url(api_url, headers={"Accept": "application/json"}, timeout=18)
    jobs = json.loads(raw)
    if not isinstance(jobs, list):
        return []

    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    for it in jobs:
        if not isinstance(it, dict):
            continue
        langs = it.get("languages") or []
        lang_obj = next((x for x in langs if isinstance(x, dict) and x.get("language") == "en"), None)
        if not lang_obj and langs and isinstance(langs[0], dict):
            lang_obj = langs[0]
        if not lang_obj:
            continue

        title = (lang_obj.get("title") or "").strip()
        if not is_phd_title(title):
            continue

        job_url = (it.get("url") or "").strip()
        if not job_url and it.get("id"):
            job_url = f"https://jobs.50skills.com/{company_slug.lower()}/{it['id']}"
        if not job_url or job_url in seen:
            continue
        seen.add(job_url)

        short_desc = strip_html(lang_obj.get("shortDescription") or "")
        full_text = strip_html(lang_obj.get("description") or "") or short_desc
        summary = short_desc
        if not summary and full_text:
            summary = full_text[:360].rsplit(" ", 1)[0] + ("..." if len(full_text) > 360 else "")

        deadline = normalize_date(it.get("deadline"))
        if not deadline and full_text:
            dl_m = re.search(
                r"(?:application\s+deadline|deadline\s+is|apply\s+(?:no\s+later\s+than|by|before))[^0-9A-Za-z]{0,25}(\d{1,2}\s+[A-Za-z]+\s+\d{4}|[A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}\.\d{1,2}\.\d{4}|\d{4}-\d{2}-\d{2})",
                full_text,
                flags=re.I,
            )
            if dl_m:
                deadline = normalize_date(dl_m.group(1))

        pos = {
            "id": make_id(short_source, job_url),
            "title": title,
            "university": uni_name,
            "country": COUNTRY_NAMES[country_code]["zh"],
            "country_code": country_code,
            "city": default_city,
            "department": (it.get("category") or "").strip() or uni_name,
            "deadline": deadline,
            "posted_date": None,
            "summary": summary,
            "url": job_url,
            "source": f"{short_source} (50skills)",
        }
        results.append(analyze_position(pos, full_text or title))

    return results


# ---------------------------------------------------------------------------
# Registry of 21 Nordic STEM Universities
# ---------------------------------------------------------------------------


def build_registry() -> list[tuple[str, str, Any]]:
    return [
        # Sweden (9)
        ("KTH", "Sweden", collect_kth),
        (
            "Chalmers",
            "Sweden",
            lambda: collect_reachmee(
                "Chalmers University of Technology",
                "Chalmers",
                "SE",
                "https://web103.reachmee.com/ext/I003/304/main?site=5&validator=a72aeedd63ec10de71e46f8d91d0d57c&lang=UK",
                "Gothenburg",
            ),
        ),
        (
            "Uppsala",
            "Sweden",
            lambda: collect_varbi(
                "Uppsala University",
                "Uppsala",
                "SE",
                "https://uu.varbi.com/en/",
                "Uppsala",
            ),
        ),
        (
            "Lund",
            "Sweden",
            lambda: collect_varbi(
                "Lund University",
                "Lund",
                "SE",
                "https://lu.varbi.com/en/",
                "Lund",
            ),
        ),
        (
            "Linköping (LiU)",
            "Sweden",
            lambda: collect_reachmee(
                "Linköping University (LiU)",
                "LiU",
                "SE",
                "https://web103.reachmee.com/ext/I011/853/main?site=7&validator=d7a66c13be778ef950c393a904293789&lang=UK",
                "Linköping",
            ),
        ),
        (
            "Umeå",
            "Sweden",
            lambda: collect_varbi(
                "Umeå University",
                "Umeå",
                "SE",
                "https://umu.varbi.com/en/",
                "Umeå",
            ),
        ),
        (
            "Luleå (LTU)",
            "Sweden",
            lambda: collect_reachmee(
                "Luleå University of Technology (LTU)",
                "LTU",
                "SE",
                "https://web103.reachmee.com/ext/I003/583/main?site=6&lang=UK&validator=e4575239eb8c0828707e2b716f86c5f8",
                "Luleå",
            ),
        ),
        (
            "Karolinska (KI)",
            "Sweden",
            lambda: collect_varbi(
                "Karolinska Institutet (KI)",
                "KI",
                "SE",
                "https://ki.varbi.com/en/",
                "Stockholm",
            ),
        ),
        (
            "Gothenburg (GU)",
            "Sweden",
            lambda: collect_reachmee(
                "University of Gothenburg (GU)",
                "GU",
                "SE",
                "https://web103.reachmee.com/ext/I005/1035/main?site=7&validator=9b89bead79bb7258ad55c8d75228e5b7&lang=UK",
                "Gothenburg",
            ),
        ),
        # Finland (6)
        ("Aalto", "Finland", collect_aalto),
        ("Helsinki", "Finland", collect_helsinki),
        (
            "Oulu",
            "Finland",
            lambda: collect_varbi(
                "University of Oulu",
                "Oulu",
                "FI",
                "https://oulunyliopisto.varbi.com/en/",
                "Oulu",
            ),
        ),
        ("Tampere (TAU)", "Finland", collect_tampere),
        (
            "Turku (UTU)",
            "Finland",
            lambda: collect_talentadore(
                "University of Turku (UTU)",
                "UTU",
                "FI",
                "https://ats.talentadore.com/positions/3VMfJS4/json?v=4&language=en&tags=&notTags=&businessUnits=&notBusinessUnits=&display_description=job_ad&categories=tags_and_extras",
                "Turku",
            ),
        ),
        (
            "LUT",
            "Finland",
            lambda: collect_talentadore(
                "LUT University",
                "LUT",
                "FI",
                "https://ats.talentadore.com/positions/ky3C8S2/json?v=4&language=en&tags=&notTags=&businessUnits=&notBusinessUnits=&display_description=job_ad&categories=tags_and_extras",
                "Lappeenranta",
                include_junior_researcher=True,
            ),
        ),
        # Denmark (2)
        ("DTU", "Denmark", collect_dtu),
        ("Aarhus (AU)", "Denmark", collect_aarhus),
        # Norway (2)
        (
            "NTNU",
            "Norway",
            lambda: collect_jobbnorge_page(
                "NTNU (Norwegian Univ. of Science & Tech.)",
                "NTNU",
                "NO",
                "https://www.ntnu.edu/vacancies",
                "Trondheim",
            ),
        ),
        (
            "Oslo (UiO)",
            "Norway",
            lambda: collect_jobbnorge_page(
                "University of Oslo (UiO)",
                "UiO",
                "NO",
                "https://www.uio.no/english/about/vacancies/academic/",
                "Oslo",
            ),
        ),
        # Iceland (2)
        ("Iceland (HÍ)", "Iceland", collect_university_of_iceland),
        (
            "Reykjavik (RU)",
            "Iceland",
            lambda: collect_50skills(
                "Reykjavik University (RU)",
                "RU",
                "IS",
                "ru",
                "Reykjavík",
            ),
        ),
    ]


def main() -> int:
    sources_spec = build_registry()
    all_positions: list[dict[str, Any]] = []
    source_stats: list[dict[str, Any]] = []

    for name, country_en, fn in sources_spec:
        print(f"[collect] Fetching {name} ({country_en})...", flush=True)
        try:
            items = fn()
            matched_any = sum(1 for x in items if x.get("matched_tracks"))
            print(f"  -> OK: {len(items)} PhD positions ({matched_any} matched 5 tracks)", flush=True)
            all_positions.extend(items)
            source_stats.append(
                {
                    "name": name,
                    "country": country_en,
                    "status": "ok",
                    "total_phd": len(items),
                    "matched_any": matched_any,
                }
            )
        except Exception as exc:
            print(f"  -> ERROR: {exc}", file=sys.stderr, flush=True)
            source_stats.append(
                {
                    "name": name,
                    "country": country_en,
                    "status": "error",
                    "error": str(exc),
                    "total_phd": 0,
                    "matched_any": 0,
                }
            )

    # Load existing first_seen dates so newly discovered jobs can be flagged as NEW
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    prev_first_seen: dict[str, str] = {}
    if OUTPUT_PATH.exists():
        try:
            prev_data = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
            fallback_date = (prev_data.get("updated_at") or today_str)[:10]
            for old_p in prev_data.get("positions", []):
                old_url = old_p.get("url")
                if old_url:
                    prev_first_seen[old_url] = old_p.get("first_seen") or fallback_date
        except Exception:
            pass

    deduped: dict[str, dict[str, Any]] = {}
    for p in all_positions:
        url = p["url"]
        p["first_seen"] = prev_first_seen.get(url) or p.get("posted_date") or today_str
        deduped[url] = p
    positions = list(deduped.values())

    positions.sort(
        key=lambda x: (
            -x.get("best_score", 0),
            x.get("deadline") or "9999-12-31",
            x.get("university", ""),
        )
    )

    tracks_meta = [
        {
            "id": tid,
            "short_name": tcfg["short_name"],
            "name": tcfg["name"],
            "icon": tcfg["icon"],
            "count": sum(1 for p in positions if tid in (p.get("matched_tracks") or [])),
        }
        for tid, tcfg in TRACKS.items()
    ]

    matched_any_count = sum(1 for p in positions if p.get("matched_tracks"))

    payload = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "phase": "Phase 3 (21 Nordic Universities · 5 Tracks)",
        "tracks_meta": tracks_meta,
        "sources": source_stats,
        "total_count": len(positions),
        "matched_any_count": matched_any_count,
        "track1_count": sum(1 for p in positions if p.get("is_track1")),
        "positions": positions,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    summary_str = ", ".join(f"{t['id']}={t['count']}" for t in tracks_meta)
    print(
        f"[collect] Wrote {len(positions)} positions ({matched_any_count} matched: {summary_str}) to {OUTPUT_PATH}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
