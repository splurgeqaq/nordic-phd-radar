#!/usr/bin/env python3
"""
Nordic PhD Radar — Phase 1 Collector
Collects live PhD positions from 4 flagship Nordic STEM universities:
  1. KTH Royal Institute of Technology (Sweden)
  2. Aalto University (Finland)
  3. Technical University of Denmark - DTU (Denmark)
  4. NTNU (Norway)

Zero external dependencies (Python 3.10+ stdlib only).
Outputs structured JSON to docs/data/positions.json for the web app & GitHub Pages.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from typing import Any

from config import COUNTRY_NAMES, NORDIC_SALARY_REFERENCE, TRACK_1_KEYWORDS

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_PATH = ROOT_DIR / "docs" / "data" / "positions.json"

PHD_TITLE_RE = re.compile(
    r"\b(phd|ph\.d\.|doctoral|doktorand|stipendiat)\b", re.IGNORECASE
)

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def fetch_url(url: str, headers: dict[str, str] | None = None, timeout: int = 18) -> str:
    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return resp.read().decode("utf-8", errors="ignore")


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
    # YYYY-MM-DD (or ISO timestamp)
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    # DD.MM.YYYY (Finland/Norway)
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    # DD Month YYYY or Month DD, YYYY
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
    return f"{source.lower()}-{digest}"


# ---------------------------------------------------------------------------
# Rule-based Structured Extraction & Track 1 Scoring
# ---------------------------------------------------------------------------


def analyze_position(pos: dict[str, Any], full_text: str) -> dict[str, Any]:
    """Extract structured Nordic PhD fields and compute Track 1 match score."""
    title = pos.get("title", "")
    dept = pos.get("department", "")
    combined_lower = f"{title} {dept} {full_text}".lower()
    title_lower = title.lower()

    # 1. Track 1 (AI Systems / AI Infra / Edge AI) keyword scoring
    matched_high: list[str] = []
    matched_med: list[str] = []
    score = 0

    for kw in TRACK_1_KEYWORDS["high"]:
        k = kw.strip()
        pat = re.compile(rf"\b{re.escape(k)}\b", re.IGNORECASE)
        if pat.search(combined_lower):
            matched_high.append(k)
            score += 24 if pat.search(title_lower) else 14

    for kw in TRACK_1_KEYWORDS["medium"]:
        k = kw.strip()
        pat = re.compile(rf"\b{re.escape(k)}\b", re.IGNORECASE)
        if pat.search(combined_lower):
            matched_med.append(k)
            score += 14 if pat.search(title_lower) else 7

    # Cap at 100
    score = min(100, score)
    matched_keywords = list(dict.fromkeys(matched_high + matched_med))[:8]
    is_track1 = score >= 20 or len(matched_high) >= 1

    # 2. Contract type (Salaried Employment vs Scholarship/Grant)
    # Note: DTU calls salaried PhD positions "PhD scholarship" in title, though legally employed under AC union!
    country = pos["country_code"]
    contract_type = "salaried_employment"
    contract_note = "标准北欧雇员制博士岗位（带薪劳动合同）"
    if country == "DK":
        contract_type = "salaried_employment"
        contract_note = "丹麦高校博士虽常称 PhD scholarship，但属于 AC 工会正式带薪雇员合同（含养老金）"
    elif country == "FI":
        if re.search(r"\b(grant|stipend|apuraha|without salary|unpaid)\b", combined_lower) and not re.search(
            r"\b(salary|salaried|employment contract|employed)\b", combined_lower
        ):
            contract_type = "scholarship_or_grant"
            contract_note = "疑似奖学金/Grant 型岗位，可能为 B 签（需重点核实是否为雇员合同）"
        else:
            contract_type = "salaried_employment"
            contract_note = "芬兰大学带薪雇员岗位（签约前仍建议确认属于 employment contract / A 签）"
    elif country == "SE":
        contract_note = "瑞典 Doktorand 正式雇员合同（计入永居与社保）"
    elif country == "NO":
        contract_note = "挪威 Stipendiat 正式雇员合同（计入永居与社保）"

    # 3. Salary extraction
    salary_match = re.search(
        r"((?:NOK|SEK|DKK|EUR|€)\s?\d[\d\s,.]{2,12}(?:\s?[-–]\s?(?:NOK|SEK|DKK|EUR|€)?\s?\d[\d\s,.]{2,12})?(?:\s*(?:per\s+(?:month|year)|/\s*(?:month|year)|gross|annually|monthly))?)",
        full_text,
        re.IGNORECASE,
    )
    if salary_match:
        salary_info = f"原文提及：{salary_match.group(1).strip()}（参考：{NORDIC_SALARY_REFERENCE[country]}）"
    else:
        salary_info = NORDIC_SALARY_REFERENCE[country]

    # 4. Duration extraction
    dur_match = re.search(
        r"(\b[345]\s*(?:-|\s)?years?\b(?:\s*\([^)]{0,45}\))?)",
        full_text,
        re.IGNORECASE,
    )
    if dur_match:
        duration = dur_match.group(1).strip()
    else:
        duration = {"SE": "通常 4–5 年（含至多 20% 教学）", "NO": "通常 3–4 年（4 年含 25% 教学）", "DK": "通常 3 年全职", "FI": "通常 4 年全职"}[country]

    # 5. 1-year Master's / 120 ECTS warning (tailored to user's CUHK 1-year MSc)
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
    elif country in ("NO", "DK", "SE"):
        ects_note = "原文未硬性写出 120 ECTS，但北欧高校普遍默认 2 年硕等效，建议发邮件确认 4+1（含硕士论文）是否合规"
    else:
        ects_note = "未见 120 ECTS 硬性限制；建议附上 CUHK 硕士论文英文证明"

    # 6. English requirement extraction
    eng_match = re.search(
        r"((?:IELTS|TOEFL|English proficiency|command of English)[^.]{0,120}\.)",
        full_text,
        re.IGNORECASE,
    )
    if eng_match:
        english_req = eng_match.group(1).strip()
    else:
        english_req = "要求流利英文听说读写（未注明具体分数线，港中文全英授课可咨询是否豁免雅思）"

    # 7. Research proposal check
    proposal_required = bool(
        re.search(r"\b(research proposal|research plan|project description)\b", combined_lower)
    )

    # 8. Clean summary excerpt
    summary = pos.get("summary") or ""
    if not summary and full_text:
        # Try to skip boilerplate header
        excerpt = full_text[:420].strip()
        if len(full_text) > 420:
            excerpt = excerpt.rsplit(" ", 1)[0] + "..."
        summary = excerpt

    pos.update(
        {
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


# ---------------------------------------------------------------------------
# Source 1: KTH Royal Institute of Technology (Sweden)
# ---------------------------------------------------------------------------


def collect_kth() -> list[dict[str, Any]]:
    base = "https://www.kth.se"
    list_url = f"{base}/lediga-jobb?l=en"
    html = fetch_url(list_url)
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, flags=re.S | re.I)

    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        m_link = re.search(r'<a[^>]+href="(/lediga-jobb/\d+\?l=en)"[^>]*>(.*?)</a>', row, re.S)
        if not m_link:
            continue
        href, raw_title = m_link.group(1), m_link.group(2)
        title = strip_html(raw_title)
        if not PHD_TITLE_RE.search(title):
            continue
        full_url = base + href
        if full_url in seen:
            continue
        seen.add(full_url)

        tds = [strip_html(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S | re.I)]
        city = tds[1] if len(tds) > 1 else "Stockholm"
        dept = tds[2] if len(tds) > 2 else "KTH"
        deadline = normalize_date(tds[3]) if len(tds) > 3 else None

        candidates.append(
            {
                "id": make_id("kth", full_url),
                "title": title,
                "university": "KTH Royal Institute of Technology",
                "country": COUNTRY_NAMES["SE"]["zh"],
                "country_code": "SE",
                "city": city or "Stockholm",
                "department": dept or "KTH",
                "deadline": deadline,
                "posted_date": None,
                "url": full_url,
                "source": "KTH 官网",
            }
        )

    def enrich_kth(item: dict[str, Any]) -> dict[str, Any]:
        try:
            detail_html = fetch_url(item["url"], timeout=14)
            # Extract main content area if possible
            main_m = re.search(r"<main[^>]*>(.*?)</main>", detail_html, flags=re.S | re.I)
            text = strip_html(main_m.group(1) if main_m else detail_html)
            if not item.get("deadline"):
                dl_m = re.search(r"(?:Last application date|Application deadline)[^0-9]{0,25}(\d{4}-\d{2}-\d{2}|\d{1,2}\s+\w+\s+\d{4})", text, re.I)
                if dl_m:
                    item["deadline"] = normalize_date(dl_m.group(1))
            # Extract concise job description after "Job description" if present
            jd_m = re.search(r"Job description\s+(.{80,450})", text, re.I)
            if jd_m:
                item["summary"] = jd_m.group(1).strip().rsplit(" ", 1)[0] + "..."
            return analyze_position(item, text)
        except Exception:
            return analyze_position(item, item["title"] + " " + item["department"])

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(enrich_kth, candidates))
    return results


# ---------------------------------------------------------------------------
# Source 2: Aalto University (Finland)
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
            if not PHD_TITLE_RE.search(title):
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

    def enrich_aalto(item: dict[str, Any]) -> dict[str, Any]:
        try:
            detail_html = fetch_url(item["url"], timeout=14)
            main_m = re.search(r"<main[^>]*>(.*?)</main>", detail_html, flags=re.S | re.I)
            text = strip_html(main_m.group(1) if main_m else detail_html)
            dl_m = re.search(
                r"(?:Application period|Deadline|Apply by|closes on|no later than|until)[^0-9A-Za-z]{0,20}(\d{1,2}\.\d{1,2}\.\d{4}|\d{1,2}\s+[A-Za-z]+\s+\d{4}|[A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2})",
                text,
                re.I,
            )
            if dl_m:
                item["deadline"] = normalize_date(dl_m.group(1))
            dept_m = re.search(r"(School of [A-Za-z &]+|Department of [A-Za-z &]+)", text)
            if dept_m:
                item["department"] = dept_m.group(1).strip()
            return analyze_position(item, text)
        except Exception:
            return analyze_position(item, item["title"])

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        results = list(ex.map(enrich_aalto, candidates))
    return results


# ---------------------------------------------------------------------------
# Source 3: Technical University of Denmark - DTU (Denmark)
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
        if not PHD_TITLE_RE.search(title):
            continue
        req_id = str(r.get("Id", ""))
        job_url = f"https://efzu.fa.em2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/{req_id}"
        # Extract DTU department suffix if in title (e.g. "... - DTU Compute")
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
                "source": "DTU 官网 API",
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
        results = list(ex.map(enrich_dtu, candidates))
    return results


# ---------------------------------------------------------------------------
# Source 4: NTNU (Norway — via Jobbnorge listings)
# ---------------------------------------------------------------------------


def collect_ntnu() -> list[dict[str, Any]]:
    list_url = "https://www.ntnu.edu/vacancies"
    html = fetch_url(list_url, timeout=18)
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, flags=re.S | re.I)

    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        m_link = re.search(
            r'<a[^>]+href="(https://www\.jobbnorge\.no/en/available-jobs/job/\d+/[^"]+)"[^>]*>(.*?)</a>',
            row,
            flags=re.S | re.I,
        )
        if not m_link:
            continue
        job_url, raw_title = m_link.group(1), m_link.group(2)
        title = re.sub(r"\s*\(jobbnorge\.no\)\s*$", "", strip_html(raw_title), flags=re.I).strip()
        if not PHD_TITLE_RE.search(title):
            continue
        if job_url in seen:
            continue
        seen.add(job_url)

        tds = [strip_html(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S | re.I)]
        # NTNU table columns: Position (+dept) | Scope | Duration | Workplace | Deadline
        dept = "NTNU"
        if tds:
            # First cell often has title + department
            rest = tds[0].replace(title, "").replace("(jobbnorge.no)", "").strip(" |-–")
            if rest:
                dept = rest
        city = tds[3] if len(tds) > 3 and tds[3] else "Trondheim"
        deadline = normalize_date(tds[4]) if len(tds) > 4 else None

        candidates.append(
            {
                "id": make_id("ntnu", job_url),
                "title": title,
                "university": "NTNU (Norwegian Univ. of Science & Tech.)",
                "country": COUNTRY_NAMES["NO"]["zh"],
                "country_code": "NO",
                "city": city,
                "department": dept,
                "deadline": deadline,
                "posted_date": None,
                "url": job_url,
                "source": "NTNU / Jobbnorge",
            }
        )

    def enrich_ntnu(item: dict[str, Any]) -> dict[str, Any]:
        # Jobbnorge pages are SPA-rendered or lightweight; combine title + dept + meta description if available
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
            item["summary"] = f"NTNU（{item['department']}）博士岗位，工作地点：{item['city']}。点击下方按钮前往 Jobbnorge 查看完整职位要求与导师联系方式。"
        return analyze_position(item, meta_text)

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(enrich_ntnu, candidates))
    return results


# ---------------------------------------------------------------------------
# Main Runner
# ---------------------------------------------------------------------------


def main() -> int:
    sources_spec = [
        ("KTH", "Sweden", collect_kth),
        ("Aalto", "Finland", collect_aalto),
        ("DTU", "Denmark", collect_dtu),
        ("NTNU", "Norway", collect_ntnu),
    ]

    all_positions: list[dict[str, Any]] = []
    source_stats: list[dict[str, Any]] = []

    for name, country_en, fn in sources_spec:
        print(f"[collect] Fetching {name} ({country_en})...", flush=True)
        try:
            items = fn()
            t1_count = sum(1 for x in items if x.get("is_track1"))
            print(f"  -> OK: {len(items)} PhD positions ({t1_count} Track 1 matches)", flush=True)
            all_positions.extend(items)
            source_stats.append(
                {
                    "name": name,
                    "country": country_en,
                    "status": "ok",
                    "total_phd": len(items),
                    "track1_matches": t1_count,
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
                    "track1_matches": 0,
                }
            )

    # Deduplicate by URL
    deduped: dict[str, dict[str, Any]] = {}
    for p in all_positions:
        deduped[p["url"]] = p
    positions = list(deduped.values())

    # Sort by Track 1 score desc, then soonest deadline asc
    positions.sort(
        key=lambda x: (
            -x.get("track1_score", 0),
            x.get("deadline") or "9999-12-31",
            x.get("university", ""),
        )
    )

    payload = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "phase": "Phase 1 MVP",
        "primary_track": {
            "id": "track1",
            "name": "方向一：AI Systems / AI Infra / 边缘智能与软硬件协同",
            "description": "优先匹配系统、边缘推理、加速器、软硬件协同、嵌入式智能、通信与实时系统等方向。",
        },
        "sources": source_stats,
        "total_count": len(positions),
        "track1_count": sum(1 for p in positions if p.get("is_track1")),
        "positions": positions,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[collect] Wrote {len(positions)} positions ({payload['track1_count']} Track 1) to {OUTPUT_PATH}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
