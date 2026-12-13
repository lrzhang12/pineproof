import json
import os
import sys
import tempfile


APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, APP_DIR)

from core import (  # noqa: E402
    CAPTURE_STEPS,
    extract_json_object,
    fallback_analysis,
    normalize_analysis,
)
from storage import EvidenceCase  # noqa: E402


def test_extract_json():
    value = extract_json_object(
        'Model output:\n```json\n{"ok": true, "items": ["a"]}\n```'
    )
    assert value["ok"] is True
    assert value["items"] == ["a"]


def test_fallback_analysis():
    result = fallback_analysis("damaged", 4, "offline")
    assert result["evidence_quality"]["score"] == 80
    assert result["seller_note_zh"]
    assert "human" in result["evidence_quality"]["missing"][0].lower()
    assert result["label_read"]["confidence"] == "low"


def test_case_report_roundtrip():
    with tempfile.TemporaryDirectory() as root:
        case = EvidenceCase(
            root,
            "missing_parts",
            {
                "platform": "Amazon",
                "market": "US",
                "order_id": "ORDER-1",
                "sku": "SKU-1",
                "product_name": "Demo product",
                "output_language": "English",
            },
        ).start()
        for index in range(len(CAPTURE_STEPS)):
            case.add_capture(index, ("jpeg-%d" % index).encode("ascii"))
        analysis = normalize_analysis(
            {
                "case_summary": "Four photos show the received package.",
                "visual_findings": ["The accessory tray is visible."],
                "evidence_quality": {"score": 85, "missing": []},
                "platform_reason": "Missing accessories.",
                "claim_message_en": "Please review the attached evidence.",
                "seller_note_zh": "请复核。",
                "label_read": {
                    "order_id": "ORDER-1",
                    "sku": "SKU-1",
                    "confidence": "high",
                },
            },
            "missing_parts",
            4,
        )
        finished = case.finish(analysis)
        assert os.path.exists(finished["json_path"])
        assert os.path.exists(finished["markdown_path"])
        with open(finished["json_path"], "r", encoding="utf-8") as handle:
            report = json.load(handle)
        assert report["review_required"] is True
        assert len(report["captures"]) == 4
        assert all(len(item["sha256"]) == 64 for item in report["captures"])
        assert report["analysis"]["label_read"]["order_id"] == "ORDER-1"


def test_normalization_clamps_score():
    result = normalize_analysis(
        {"evidence_quality": {"score": 500}},
        "wrong_item",
        4,
    )
    assert result["evidence_quality"]["score"] == 100
    assert result["platform_reason"]


if __name__ == "__main__":
    test_extract_json()
    test_fallback_analysis()
    test_case_report_roundtrip()
    test_normalization_clamps_score()
    print("PineProof core tests passed")

