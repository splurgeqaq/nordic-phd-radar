"""Configuration for Nordic PhD Radar (Phase 1: AI Systems / AI Infra / Edge AI)."""

from __future__ import annotations

USER_PROFILE = {
    "education": "CUHK-Shenzhen 4-year BSc + CUHK 1-year Taught MSc (CS/EE, with thesis)",
    "experience": "Huawei 1.5y Embedded Linux Driver (OLT) + Overseas Product Manager",
    "publication": "1 conference paper (LLM + Medical Robotics)",
    "constraints": {
        "require_salaried_employment": True,
        "one_year_masters_alert": True,
        "english_taught_masters": True,
    },
}

# Phase 1 Primary Track: AI Systems / AI Infra / Edge AI / Hardware-Software Co-design
# Extensible structure: Phase 2 can enable Tracks 2-4 cleanly.
TRACK_1_KEYWORDS = {
    # High-signal core keywords (weight 18)
    "high": [
        "ai infra",
        "ai infrastructure",
        "ai systems",
        "edge ai",
        "edge intelligence",
        "tinyml",
        "embedded ai",
        "embedded ml",
        "embedded machine learning",
        "hardware-software co-design",
        "hardware/software co-design",
        "neural network accelerator",
        "ai accelerator",
        "ml compiler",
        "compiler",
        "mlir",
        "tvm",
        "cuda",
        "gpu",
        "fpga",
        "asic",
        "risc-v",
        "soc ",
        "system-on-chip",
        "quantization",
        "model compression",
        "inference",
        "datacenter",
        "data center",
        "high-performance computing",
        "high performance computing",
        "hpc",
        "heterogeneous computing",
        "distributed systems",
        "real-time ai",
        "real-time systems",
    ],
    # Medium-signal adjacent keywords (weight 10)
    "medium": [
        "embedded systems",
        "embedded",
        "edge computing",
        "edge-cloud",
        "linux",
        "kernel",
        "firmware",
        "microelectronics",
        "integrated circuits",
        "computer architecture",
        "parallel computing",
        "cyber-physical",
        "autonomous systems",
        "robotics",
        "machine learning",
        "deep learning",
        "artificial intelligence",
        "neural network",
        "digital twin",
        "grid intelligence",
        "power electronics",
        "6g",
        "5g",
        "mobile networks",
        "wireless",
        "optical",
        "multi-sensor",
        "sensor",
        "iot",
        "internet of things",
        "trustworthy ai",
        "cyber-resilient",
        "security",
    ],
}

# Standard Nordic PhD salary & contract reference notes (used when JD omits exact figures)
NORDIC_SALARY_REFERENCE = {
    "SE": "瑞典 Doktorand 集体协议薪资（通常约 SEK 32,000–38,000/月，税前，含社保与养老金）",
    "FI": "芬兰大学博士雇员薪资（通常约 €2,400–3,300/月，税前，需确认是雇员合同而非 grant）",
    "DK": "丹麦 AC 工会博士标准薪资（通常约 DKK 30,000–36,000/月 + 约 17% 养老金，税前）",
    "NO": "挪威 Stipendiat 国家标准起薪（通常约 NOK 532,200+/年，税前，挪威最高）",
}

COUNTRY_NAMES = {
    "SE": {"zh": "瑞典", "en": "Sweden", "flag": "🇸🇪"},
    "FI": {"zh": "芬兰", "en": "Finland", "flag": "🇫🇮"},
    "DK": {"zh": "丹麦", "en": "Denmark", "flag": "🇩🇰"},
    "NO": {"zh": "挪威", "en": "Norway", "flag": "🇳🇴"},
}
