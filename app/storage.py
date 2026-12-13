import json
import os
from datetime import datetime

from core import (
    CAPTURE_STEPS,
    ISSUES,
    build_report_payload,
    iso_timestamp,
    make_case_id,
    render_markdown,
    safe_component,
    sha256_bytes,
    write_text,
)


class EvidenceCase:
    def __init__(self, root, issue_code, metadata):
        self.issue_code = issue_code
        self.metadata = dict(metadata)
        self.case_id = make_case_id()
        self.created_at = iso_timestamp()
        self.case_dir = os.path.join(root, self.case_id)
        self.evidence_dir = os.path.join(self.case_dir, "evidence")
        self.captures = []

    def start(self):
        if os.path.exists(self.case_dir):
            suffix = datetime.now().strftime("%f")
            self.case_id = "%s-%s" % (self.case_id, suffix[:3])
            self.case_dir = os.path.join(
                os.path.dirname(self.case_dir), self.case_id
            )
            self.evidence_dir = os.path.join(self.case_dir, "evidence")
        os.makedirs(self.evidence_dir, exist_ok=True)
        self.save_manifest()
        return self

    def add_capture(self, step_index, jpeg_bytes):
        if step_index < 0 or step_index >= len(CAPTURE_STEPS):
            raise ValueError("Invalid capture step")
        step = CAPTURE_STEPS[step_index]
        filename = "%02d-%s.jpg" % (
            step_index + 1,
            safe_component(step["key"]),
        )
        path = os.path.join(self.evidence_dir, filename)
        with open(path, "wb") as handle:
            handle.write(jpeg_bytes)
        self.captures.append({
            "step": step["key"],
            "title": step["title"],
            "file": "evidence/" + filename,
            "bytes": len(jpeg_bytes),
            "sha256": sha256_bytes(jpeg_bytes),
        })
        self.save_manifest()
        return path

    def snapshot(self):
        return {
            "case_id": self.case_id,
            "created_at": self.created_at,
            "issue_code": self.issue_code,
            "metadata": self.metadata,
            "captures": list(self.captures),
        }

    def save_manifest(self):
        write_text(
            os.path.join(self.case_dir, "case.json"),
            json.dumps(self.snapshot(), ensure_ascii=False, indent=2),
        )

    def finish(self, analysis):
        report = build_report_payload(self.snapshot(), analysis)
        json_path = os.path.join(self.case_dir, "report.json")
        md_path = os.path.join(self.case_dir, "report.md")
        write_text(json_path, json.dumps(report, ensure_ascii=False, indent=2))
        write_text(md_path, render_markdown(report))
        return {
            "report": report,
            "json_path": json_path,
            "markdown_path": md_path,
        }

    def image_paths(self):
        return [
            os.path.join(self.case_dir, item["file"])
            for item in self.captures
        ]


def issue_title(issue_code):
    return ISSUES[issue_code]["title"]

