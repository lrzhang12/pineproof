import importlib
import os
import sys
import types


APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app"))
sys.path.insert(0, APP_DIR)


class FakeImage:
    def __init__(self, width, height, format=None, bg=None):
        self.width = width
        self.height = height
        self.draw_rects = []
        self.draw_strings = []

    def draw_rect(self, x, y, w, h, color=None, thickness=1):
        self.draw_rects.append((x, y, w, h, color, thickness))

    def draw_string(self, x, y, text, color=None, scale=1):
        self.draw_strings.append((x, y, text, color, scale))

    def to_jpeg(self, quality=90):
        return self

    def to_bytes(self):
        return b"jpeg"


class FakeFormat:
    FMT_RGB888 = "rgb888"


def install_maix_stubs():
    maix = types.ModuleType("maix")
    app = types.ModuleType("maix.app")
    app.need_exit = lambda: True
    camera = types.ModuleType("maix.camera")
    camera.Camera = lambda width, height: None
    display_module = types.ModuleType("maix.display")
    display_module.Display = lambda: types.SimpleNamespace(
        width=lambda: 640,
        height=lambda: 480,
        show=lambda frame: None,
    )
    image_module = types.ModuleType("maix.image")
    image_module.Image = FakeImage
    image_module.Format = FakeFormat
    image_module.COLOR_BLACK = (0, 0, 0)
    image_module.COLOR_WHITE = (255, 255, 255)
    image_module.COLOR_GRAY = (127, 127, 127)
    image_module.COLOR_GREEN = (0, 255, 0)
    image_module.COLOR_RED = (255, 0, 0)
    image_module.COLOR_YELLOW = (255, 255, 0)
    time_module = types.ModuleType("maix.time")
    time_module.sleep_ms = lambda ms: None
    time_module.ticks_ms = lambda: 1000
    touchscreen = types.ModuleType("maix.touchscreen")
    touchscreen.TouchScreen = lambda: types.SimpleNamespace(
        read=lambda: (10, 10, False)
    )

    maix.app = app
    maix.camera = camera
    maix.display = display_module
    maix.image = image_module
    maix.time = time_module
    maix.touchscreen = touchscreen
    sys.modules.update({
        "maix": maix,
        "maix.app": app,
        "maix.camera": camera,
        "maix.display": display_module,
        "maix.image": image_module,
        "maix.time": time_module,
        "maix.touchscreen": touchscreen,
    })


def main():
    install_maix_stubs()
    ui_module = importlib.import_module("main")
    ui = ui_module.PineProofUI({
        "api": {},
        "case_defaults": {},
        "storage": {},
    })
    assert ui.show_home() is None
    assert ui.display.width() == 640

    ui.show_result({
        "report": {
            "case": {"id": "PP-CONTRACT"},
            "analysis": {
                "evidence_quality": {"score": 85, "missing": []},
                "case_summary": "Four evidence photos were captured.",
                "visual_findings": ["A visible issue is documented."],
                "platform_reason": "The item arrived damaged.",
                "claim_message_en": "Please review the attached evidence.",
                "label_read": {
                    "order_id": "ORDER-1",
                    "sku": "SKU-1",
                    "confidence": "high",
                },
            },
            "captures": [{}, {}, {}, {}],
        },
        "json_path": "/root/pineproof/cases/PP-CONTRACT/report.json",
    })
    print("PineProof UI contract test passed")


if __name__ == "__main__":
    main()

