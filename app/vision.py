import base64
import json
import os
import urllib.error
import urllib.request

from core import ISSUES, extract_json_object, normalize_analysis


ANALYSIS_PROMPT = """You are PineProof, a cautious cross-border e-commerce evidence assistant.

Analyze the supplied evidence photos. Use only what is visibly supported. Do not invent
damage, missing items, order numbers, or buyer behavior. A human will review your output
before any dispute is filed.

Order context:
{context}

Return one JSON object with exactly this structure:
{{
  "case_summary": "one factual English sentence",
  "visual_findings": ["2-5 concise findings in English"],
  "evidence_quality": {{
    "score": 0,
    "missing": ["clear retake instructions, or an empty list"]
  }},
  "platform_reason": "a short platform-style dispute reason in English",
  "claim_message_en": "a factual English message that a seller could review and send",
  "seller_note_zh": "一句简短、客观的中文说明",
  "label_read": {{
    "order_id": "only legible order ID text, or an empty string",
    "sku": "only legible SKU text, or an empty string",
    "confidence": "high, medium, or low"
  }}
}}

If an image is blurry, cropped, or insufficient, lower the evidence score and say what
must be retaken. Never state that a buyer caused the condition. Never guess characters
on the shipping label; use an empty string when the text is not legible.
"""


def _mime_data(path):
    with open(path, "rb") as handle:
        payload = handle.read()
    return "data:image/jpeg;base64," + base64.b64encode(payload).decode("ascii")


def _message_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks = []
        for item in content:
            if isinstance(item, str):
                chunks.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                chunks.append(str(item.get("text", "")))
        return "\n".join(chunk for chunk in chunks if chunk)
    return str(content or "")


def analyze_with_model(case, config):
    api = config.get("api", {})
    api_key = str(api.get("api_key") or os.environ.get("MAP_API_KEY", "")).strip()
    if not api_key:
        raise RuntimeError("MAP API key is not configured")

    base_url = str(api.get("base_url") or "https://api.modelbest.cn/v1").rstrip("/")
    model = str(api.get("model") or "MiniCPM-V-4.7-1B")
    timeout = int(api.get("timeout_seconds") or 90)
    metadata = case["metadata"]
    issue = ISSUES[case["issue_code"]]
    context = {
        "platform": metadata.get("platform", ""),
        "market": metadata.get("market", ""),
        "order_id": metadata.get("order_id", ""),
        "sku": metadata.get("sku", ""),
        "product_name": metadata.get("product_name", ""),
        "reported_issue": issue["statement_en"],
        "output_language": metadata.get("output_language", "English"),
        "capture_order": [item["title"] for item in case["captures"]],
    }
    content = [{
        "type": "text",
        "text": ANALYSIS_PROMPT.format(
            context=json.dumps(context, ensure_ascii=False, indent=2)
        ),
    }]
    for path in case["image_paths"]:
        content.append({
            "type": "image_url",
            "image_url": {"url": _mime_data(path)},
        })

    body = json.dumps({
        "model": model,
        "temperature": 0.1,
        "max_tokens": 1200,
        "messages": [{
            "role": "user",
            "content": content,
        }],
    }).encode("utf-8")
    request = urllib.request.Request(
        base_url + "/chat/completions",
        data=body,
        method="POST",
        headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")[:800]
        raise RuntimeError("MAP API HTTP %d: %s" % (error.code, details))
    except urllib.error.URLError as error:
        raise RuntimeError("MAP API connection failed: %s" % error.reason)

    try:
        content_value = payload["choices"][0]["message"]["content"]
    except Exception:
        raise RuntimeError("Unexpected MAP API response")
    parsed = extract_json_object(_message_text(content_value))
    return normalize_analysis(parsed, case["issue_code"], len(case["captures"]))

