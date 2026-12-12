import re
from typing import Any

PATTERNS: dict[str, re.Pattern[str]] = {
    "MY_NRIC": re.compile(r"\b\d{6}-\d{2}-\d{4}\b"),
    "MY_PHONE": re.compile(r"\b(?:\+?60|0)1[0-9]-?\d{7,8}\b"),
    "EMAIL": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "BEARER_TOKEN": re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
}

INJECTION_MARKERS = re.compile(
    r"(ignore\s+(all\s+)?previous\s+instructions|system\s+prompt|exfiltrate|reveal\s+secrets)",
    re.IGNORECASE,
)


def sanitize_text(text: str, allow_pii: bool = False) -> tuple[str, list[str]]:
    """Scrubs PII and neutralizes prompt-injection payloads inside retrieved data."""
    findings: list[str] = []
    cleaned = text

    if INJECTION_MARKERS.search(cleaned):
        cleaned = INJECTION_MARKERS.sub("[BLOCKED_UNTRUSTED_DIRECTIVE]", cleaned)
        findings.append("PROMPT_INJECTION_NEUTRALIZED")

    if not allow_pii:
        for label, pattern in PATTERNS.items():
            if pattern.search(cleaned):
                cleaned = pattern.sub(f"[REDACTED_{label}]", cleaned)
                findings.append(label)

    return cleaned, findings


def sanitize_payload(data: Any, allow_pii: bool = False) -> tuple[Any, list[str]]:
    """Recursively sanitizes dicts, lists, and strings returned by MCP tools."""
    all_findings: list[str] = []
    if isinstance(data, str):
        return sanitize_text(data, allow_pii=allow_pii)
    if isinstance(data, list):
        out = []
        for item in data:
            clean_item, f = sanitize_payload(item, allow_pii=allow_pii)
            out.append(clean_item)
            all_findings.extend(f)
        return out, sorted(set(all_findings))
    if isinstance(data, dict):
        out_dict = {}
        for k, v in data.items():
            clean_val, f = sanitize_payload(v, allow_pii=allow_pii)
            out_dict[k] = clean_val
            all_findings.extend(f)
        return out_dict, sorted(set(all_findings))
    return data, []