import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, APP_DIR)

from vision import analyze_with_model  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        assert self.path == "/chat/completions"
        assert self.headers.get("Authorization") == "Bearer test-key"
        content = payload["messages"][0]["content"]
        assert len([item for item in content if item["type"] == "image_url"]) == 4
        answer = {
            "case_summary": "The package and close-up evidence were captured.",
            "visual_findings": ["A visible defect appears on the product edge."],
            "evidence_quality": {"score": 88, "missing": []},
            "platform_reason": "Item arrived damaged.",
            "claim_message_en": "Please review the attached evidence.",
            "seller_note_zh": "请人工复核商品边缘的可见缺陷。",
            "label_read": {
                "order_id": "ORDER-1",
                "sku": "SKU-1",
                "confidence": "medium",
            },
        }
        body = json.dumps({
            "choices": [{
                "message": {
                    "content": "```json\n%s\n```"
                    % json.dumps(answer, ensure_ascii=False)
                }
            }]
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


def main():
    with tempfile.TemporaryDirectory() as root:
        evidence = os.path.join(root, "evidence")
        os.makedirs(evidence)
        captures = []
        paths = []
        for index in range(4):
            path = os.path.join(evidence, "%02d.jpg" % index)
            with open(path, "wb") as handle:
                handle.write(b"\xff\xd8\xff\xd9")
            paths.append(path)
            captures.append({
                "step": "step-%d" % index,
                "title": "Step %d" % index,
                "file": "evidence/%02d.jpg" % index,
                "bytes": 4,
                "sha256": "0" * 64,
            })

        case = {
            "case_id": "PP-TEST",
            "issue_code": "damaged",
            "metadata": {
                "platform": "Amazon",
                "market": "US",
                "order_id": "ORDER-1",
                "sku": "SKU-1",
                "product_name": "Demo",
                "output_language": "English",
            },
            "captures": captures,
            "image_paths": paths,
        }

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = analyze_with_model(case, {
                "api": {
                    "base_url": "http://127.0.0.1:%d" % server.server_port,
                    "api_key": "test-key",
                    "model": "MiniCPM-V-4.7-1B",
                    "timeout_seconds": 5,
                }
            })
        finally:
            server.shutdown()
            thread.join()

        assert result["evidence_quality"]["score"] == 88
        assert result["seller_note_zh"].startswith("请人工")
        assert result["label_read"]["sku"] == "SKU-1"
        print("PineProof vision adapter test passed")


if __name__ == "__main__":
    main()

