import hashlib
import json
import os
import re
from datetime import datetime, timezone


ISSUES = {
    "damaged": {
        "title": "Damaged item",
        "statement_en": "The item arrived with visible damage or a defect.",
        "reason_code": "ITEM_DAMAGED",
    },
    "wrong_item": {
        "title": "Wrong item",
        "statement_en": "The item received does not match the ordered product.",
        "reason_code": "WRONG_ITEM",
    },
    "missing_parts": {
        "title": "Missing parts",
        "statement_en": "The shipment is missing one or more included accessories.",
        "reason_code": "MISSING_PARTS",
    },
}


CAPTURE_STEPS = [
    {
        "key": "shipping_label",
        "title": "Shipping label",
        "hint": "Keep the order ID, SKU, and package edge visible.",
    },
    {
        "key": "product_front",
        "title": "Product overview",
        "hint": "Show the full product and its packaging.",
    },
    {
        "key": "issue_closeup",
        "title": "Issue close-up",
        "hint": "Fill the frame with the damage, mismatch, or empty slot.",
    },
    {
        "key": "accessories",
        "title": "Accessories",
        "hint": "Lay out every received accessory for comparison.",
    },
]


REPORT_SCHEMA = {
    "case_summary": "One concise factual sentence in English.",
    "visual_findings": [
        "Only findings supported by visible evidence."
    ],
    "evidence_quality": {
        "score": 0,
        "missing": [
            "Missing or unreadable evidence."
        ]
    },
    "platform_reason": "A short platform-style dispute reason in English.",
    "claim_message_en": "A factual buyer/seller support message in English.",
    "seller_note_zh": "A concise Chinese note for the seller.",
    "label_read": {
        "order_id": "Legible order ID, or an empty string.",
        "sku": "Legible SKU, or an empty string.",
        "confidence": "high, medium, or low",
    },
}


def utc_now():
    return datetime.now(timezone.utc)


def iso_timestamp(value=None):
    return (value or utc_now()).isoformat(timespec="seconds").replace("+00:00", "Z")


def make_case_id(value=None):
    return "PP-" + (value or utc_now()).strftime("%Y%m%d-%H%M%S")


def safe_component(value, fallback="unknown"):
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value or "")).strip("-")
    return cleaned[:80] or fallback


def sha256_bytes(payload):
    return hashlib.sha256(payload).hexdigest()


def normalize_issue(value):
    issue = str(value or "").strip().lower()
    if issue not in ISSUES:
        raise ValueError("Unsupported issue type: %s" % issue)
    return issue


def extract_json_object(text):
    """Extract the first JSON object from a model response."""
    if isinstance(text, dict):
        return text
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("Empty model response")

    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        value = json.loads(raw)
        if isinstance(value, dict):
            return value
    except Exception:
        pass

    start = raw.find("{")
    if start < 0:
        raise ValueError("No JSON object found")

    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(raw)):
        char = raw[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return json.loads(raw[start:index + 1])
    raise ValueError("Incomplete JSON object")


def _list_of_strings(value, limit=8):
    if not isinstance(value, list):
        return []
    result = []
    for item in value:
        text = str(item or "").strip()
        if text:
            result.append(text)
        if len(result) >= limit:
            break
    return result


def _normalize_label_read(value):
    label = value if isinstance(value, dict) else {}
    confidence = str(label.get("confidence") or "low").strip().lower()
    if confidence not in ("high", "medium", "low"):
        confidence = "low"
    return {
        "order_id": str(label.get("order_id") or "").strip()[:120],
        "sku": str(label.get("sku") or "").strip()[:120],
        "confidence": confidence,
    }


def normalize_analysis(value, issue_code, captured_count):
    result = value if isinstance(value, dict) else {}
    issue = ISSUES[normalize_issue(issue_code)]
    quality = result.get("evidence_quality")
    if not isinstance(quality, dict):
        quality = {}
    try:
        score = int(quality.get("score", captured_count * 20))
    except Exception:
        score = captured_count * 20
    score = max(0, min(100, score))

    findings = _list_of_strings(result.get("visual_findings"))
    missing = _list_of_strings(quality.get("missing"))
    if not findings:
        findings = ["No reliable visual finding was returned by the model."]
    if not missing and score < 100:
        missing = ["Retake any blurred or partially framed images."]

    return {
        "case_summary": str(
            result.get("case_summary")
            or "%s: a four-angle evidence package was captured for manual review."
            % issue["title"]
        ).strip(),
        "visual_findings": findings,
        "evidence_quality": {
            "score": score,
            "missing": missing,
        },
        "platform_reason": str(
            result.get("platform_reason")
            or issue["statement_en"]
        ).strip(),
        "claim_message_en": str(
            result.get("claim_message_en")
            or (
                "Evidence has been collected for this order. "
                "Please review the attached photos against the reported issue."
            )
        ).strip(),
        "seller_note_zh": str(
            result.get("seller_note_zh")
            or "已保存证据包，请人工确认后提交平台。"
        ).strip(),
        "label_read": _normalize_label_read(result.get("label_read")),
    }


def fallback_analysis(issue_code, captured_count, error=None):
    issue = ISSUES[normalize_issue(issue_code)]
    missing = []
    if captured_count < len(CAPTURE_STEPS):
        missing.append("Complete all four evidence angles.")
    if error:
        missing.append("Visual model unavailable; human review required.")
    result = {
        "case_summary": (
            "%s: a four-angle evidence package was captured for manual review."
            % issue["title"]
        ),
        "visual_findings": [
            "%d of %d evidence photos were saved locally."
            % (captured_count, len(CAPTURE_STEPS)),
            "Seller-reported issue: " + issue["statement_en"],
        ],
        "evidence_quality": {
            "score": min(80, captured_count * 20),
            "missing": missing,
        },
        "platform_reason": issue["statement_en"],
        "claim_message_en": (
            "I have attached timestamped photos documenting the reported "
            "condition of the item. Please review this evidence with my case."
        ),
        "seller_note_zh": "证据照片已保存，请在人工确认问题后再提交申诉。",
        "label_read": {
            "order_id": "",
            "sku": "",
            "confidence": "low",
        },
    }
    return normalize_analysis(result, issue_code, captured_count)


def build_report_payload(case, analysis):
    issue = ISSUES[case["issue_code"]]
    captures = []
    for item in case["captures"]:
        captures.append({
            "step": item["step"],
            "title": item["title"],
            "file": item["file"],
            "bytes": item["bytes"],
            "sha256": item["sha256"],
        })
    return {
        "schema_version": "1.0",
        "generated_at": iso_timestamp(),
        "case": {
            "id": case["case_id"],
            "created_at": case["created_at"],
            "issue_code": case["issue_code"],
            "issue_title": issue["title"],
            "platform": case["metadata"].get("platform", ""),
            "market": case["metadata"].get("market", ""),
            "order_id": case["metadata"].get("order_id", ""),
            "sku": case["metadata"].get("sku", ""),
            "product_name": case["metadata"].get("product_name", ""),
            "output_language": case["metadata"].get("output_language", "English"),
        },
        "analysis": analysis,
        "captures": captures,
        "review_required": True,
        "notice": (
            "AI-assisted evidence organization only. A human must verify every "
            "fact before submitting a dispute."
        ),
    }


def render_markdown(report):
    case = report["case"]
    analysis = report["analysis"]
    quality = analysis["evidence_quality"]
    lines = [
        "# PineProof Evidence Report",
        "",
        "- **Case:** `%s`" % case["id"],
        "- **Created:** %s" % case["created_at"],
        "- **Issue:** %s" % case["issue_title"],
        "- **Platform / market:** %s / %s" % (case["platform"], case["market"]),
        "- **Order ID:** `%s`" % case["order_id"],
        "- **SKU:** `%s`" % case["sku"],
        "- **Product:** %s" % case["product_name"],
        "- **Evidence quality:** %d/100" % quality["score"],
        "",
        "## Case summary",
        "",
        analysis["case_summary"],
        "",
        "## Shipping label",
        "",
        "- **Detected order ID:** %s"
        % (analysis.get("label_read", {}).get("order_id") or "Not legible"),
        "- **Detected SKU:** %s"
        % (analysis.get("label_read", {}).get("sku") or "Not legible"),
        "- **Read confidence:** %s"
        % (analysis.get("label_read", {}).get("confidence") or "low"),
        "",
        "## Visual findings",
        "",
    ]
    lines.extend("- %s" % item for item in analysis["visual_findings"])
    lines.extend([
        "",
        "## Missing or weak evidence",
        "",
    ])
    if quality["missing"]:
        lines.extend("- %s" % item for item in quality["missing"])
    else:
        lines.append("- None recorded.")
    lines.extend([
        "",
        "## Platform reason",
        "",
        analysis["platform_reason"],
        "",
        "## English claim message",
        "",
        analysis["claim_message_en"],
        "",
        "## Seller note",
        "",
        analysis["seller_note_zh"],
        "",
        "## Evidence files",
        "",
        "| Step | File | SHA-256 |",
        "|---|---|---|",
    ])
    for capture in report["captures"]:
        lines.append(
            "| %s | `%s` | `%s` |"
            % (capture["title"], capture["file"], capture["sha256"])
        )
    lines.extend([
        "",
        "> Human review required. PineProof organizes evidence and drafts text; "
        "it does not determine liability or invent product defects.",
        "",
    ])
    return "\n".join(lines)


def write_text(path, text):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)

