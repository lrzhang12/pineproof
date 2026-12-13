import json
import os
import traceback

from maix import app, camera, display, image, time, touchscreen

from core import CAPTURE_STEPS, ISSUES, fallback_analysis, write_text
from storage import EvidenceCase
from vision import analyze_with_model


APP_DIR = os.path.dirname(os.path.abspath(__file__))
USER_CONFIG = "/root/pineproof_config.json"
DEFAULT_CONFIG = os.path.join(APP_DIR, "config.example.json")
BUSY_FILE = "/maixapp/modelbest/run/busy"

COLORS = {
    "background": image.COLOR_BLACK,
    "text": image.COLOR_WHITE,
    "muted": image.COLOR_GRAY,
    "accent": image.COLOR_GREEN,
    "danger": image.COLOR_RED,
    "warning": image.COLOR_YELLOW,
}


def load_config():
    path = USER_CONFIG if os.path.exists(USER_CONFIG) else DEFAULT_CONFIG
    with open(path, "r", encoding="utf-8") as handle:
        config = json.load(handle)
    config["_path"] = path
    return config


def acquire_busy():
    try:
        os.makedirs(os.path.dirname(BUSY_FILE), exist_ok=True)
        with open(BUSY_FILE, "w", encoding="utf-8") as handle:
            handle.write(str(os.getpid()))
    except Exception:
        pass


def release_busy():
    try:
        if os.path.exists(BUSY_FILE):
            os.remove(BUSY_FILE)
    except Exception:
        pass


def clipped_text(value, limit):
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return text[:max(0, limit - 3)].rstrip() + "..."


def wrap_text(value, max_chars, max_lines):
    words = str(value or "").split()
    lines = []
    current = ""
    for word in words:
        candidate = (current + " " + word).strip()
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            lines.append(current)
        current = word
        if len(lines) >= max_lines:
            break
    if current and len(lines) < max_lines:
        lines.append(current)
    if len(lines) == max_lines and words:
        consumed = sum(len(line.split()) for line in lines)
        if consumed < len(words):
            lines[-1] = clipped_text(lines[-1] + " ...", max_chars)
    return lines[:max_lines]


class PineProofUI:
    def __init__(self, config):
        self.config = config
        self.display = display.Display()
        self.width = self.display.width()
        self.height = self.display.height()
        self.touch = touchscreen.TouchScreen()
        self.scale = max(1, self.width // 320)
        self.small_scale = max(1, self.scale - 1)

    def blank(self):
        canvas = image.Image(
            self.width,
            self.height,
            format=image.Format.FMT_RGB888,
            bg=COLORS["background"],
        )
        return canvas

    def draw_text(self, canvas, x, y, text, color=None, scale=None):
        canvas.draw_string(
            x,
            y,
            str(text),
            color=color or COLORS["text"],
            scale=scale or self.scale,
        )

    def draw_button(self, canvas, x, y, w, h, label, filled=False):
        if filled:
            canvas.draw_rect(x, y, w, h, color=COLORS["accent"], thickness=-1)
            text_color = COLORS["background"]
        else:
            canvas.draw_rect(x, y, w, h, color=COLORS["accent"], thickness=2)
            text_color = COLORS["text"]
        label_scale = self.scale
        char_width = 6 * label_scale
        text_width = len(label) * char_width
        self.draw_text(
            canvas,
            x + max(8, (w - text_width) // 2),
            y + h // 2 - 5 * label_scale,
            label,
            color=text_color,
            scale=label_scale,
        )

    def wait_for_tap(self, ignore_first_frames=8):
        for _ in range(ignore_first_frames):
            self.touch.read()
            time.sleep_ms(20)
        was_pressed = False
        while not app.need_exit():
            x, y, pressed = self.touch.read()
            if pressed and not was_pressed:
                return x, y
            was_pressed = bool(pressed)
            time.sleep_ms(20)
        return None

    def wait_for_release(self):
        deadline = time.ticks_ms() + 1500
        while not app.need_exit() and time.ticks_ms() < deadline:
            _, _, pressed = self.touch.read()
            if not pressed:
                return
            time.sleep_ms(20)

    @staticmethod
    def inside(point, x, y, w, h):
        if not point:
            return False
        px, py = point
        return x <= px <= x + w and y <= py <= y + h

    def show_home(self):
        canvas = self.blank()
        margin = max(14, self.width // 24)
        self.draw_text(canvas, margin, margin, "PineProof", COLORS["accent"])
        self.draw_text(
            canvas,
            margin,
            margin + 24 * self.scale,
            "Turn return evidence into a clear case.",
            COLORS["muted"],
            self.small_scale,
        )
        self.draw_text(
            canvas,
            margin,
            margin + 52 * self.scale,
            "WHAT HAPPENED?",
            COLORS["text"],
            self.small_scale,
        )

        gap = max(5, min(12, self.height // 35))
        top = margin + 78 * self.scale
        available_height = self.height - top - margin - gap * 2
        button_height = max(32, min(64, available_height // 3))
        buttons = [
            ("damaged", "1  Damaged item"),
            ("wrong_item", "2  Wrong item"),
            ("missing_parts", "3  Missing parts"),
        ]
        for index, (code, label) in enumerate(buttons):
            y = top + index * (button_height + gap)
            self.draw_button(
                canvas,
                margin,
                y,
                self.width - margin * 2,
                button_height,
                label,
                filled=index == 0,
            )
        self.display.show(canvas)

        while not app.need_exit():
            point = self.wait_for_tap()
            for index, (code, _) in enumerate(buttons):
                y = top + index * (button_height + gap)
                if self.inside(
                    point,
                    margin,
                    y,
                    self.width - margin * 2,
                    button_height,
                ):
                    return code
        return None

    def show_preparing(self, issue_code):
        canvas = self.blank()
        margin = max(14, self.width // 20)
        self.draw_text(canvas, margin, margin, "PineProof", COLORS["accent"])
        self.draw_text(
            canvas,
            margin,
            margin + 34 * self.scale,
            ISSUES[issue_code]["title"],
        )
        self.draw_text(
            canvas,
            margin,
            margin + 66 * self.scale,
            "Opening camera...",
            COLORS["muted"],
            self.small_scale,
        )
        self.display.show(canvas)

    def capture_flows(self, cam_factory):
        captures = []
        camera_instance = None
        try:
            camera_instance = cam_factory(self.width, self.height)
            for index, step in enumerate(CAPTURE_STEPS):
                point = self.show_capture_step(camera_instance, index, step)
                if point is None:
                    return None
                frame = camera_instance.read()
                captures.append(frame.to_jpeg(90).to_bytes())
                self.show_captured(camera_instance, index)
            return captures
        finally:
            if camera_instance is not None:
                camera_instance.close()
                time.sleep_ms(500)

    def show_capture_step(self, cam, index, step):
        button_height = max(46, self.height // 7)
        margin = max(10, self.width // 32)
        while not app.need_exit():
            frame = cam.read()
            top_height = max(70, self.height // 4)
            frame.draw_rect(
                0,
                0,
                self.width,
                top_height,
                color=COLORS["background"],
                thickness=-1,
            )
            self.draw_text(
                frame,
                margin,
                margin,
                "STEP %d/%d  %s" % (index + 1, len(CAPTURE_STEPS), step["title"]),
                COLORS["accent"],
                self.small_scale,
            )
            hint_scale = max(1, self.small_scale - 1)
            hint_lines = wrap_text(step["hint"], max(32, self.width // (6 * hint_scale)), 2)
            for line_index, line in enumerate(hint_lines):
                self.draw_text(
                    frame,
                    margin,
                    margin + 24 * self.small_scale + line_index * 13 * hint_scale,
                    line,
                    COLORS["text"],
                    hint_scale,
                )

            button_x = margin * 2
            button_y = self.height - button_height - margin
            button_w = self.width - margin * 4
            self.draw_button(
                frame,
                button_x,
                button_y,
                button_w,
                button_height,
                "CAPTURE",
                filled=True,
            )
            self.display.show(frame)

            x, y, pressed = self.touch.read()
            if (
                pressed
                and button_x <= x <= button_x + button_w
                and button_y <= y <= button_y + button_height
            ):
                self.wait_for_release()
                return x, y
            time.sleep_ms(20)
        return None

    def show_captured(self, cam, index):
        deadline = time.ticks_ms() + 550
        while not app.need_exit() and time.ticks_ms() < deadline:
            frame = cam.read()
            frame.draw_rect(
                0,
                self.height // 2 - 24,
                self.width,
                48,
                color=COLORS["background"],
                thickness=-1,
            )
            message = "Captured %d/%d" % (index + 1, len(CAPTURE_STEPS))
            self.draw_text(
                frame,
                max(12, self.width // 4),
                self.height // 2 - 8,
                message,
                COLORS["accent"],
            )
            self.display.show(frame)
            time.sleep_ms(20)

    def show_analyzing(self, case):
        canvas = self.blank()
        margin = max(14, self.width // 16)
        self.draw_text(canvas, margin, margin, "Building evidence pack", COLORS["accent"])
        self.draw_text(
            canvas,
            margin,
            margin + 32 * self.scale,
            "Case " + case.case_id,
            COLORS["text"],
            self.small_scale,
        )
        self.draw_text(
            canvas,
            margin,
            margin + 54 * self.scale,
            "Checking photos with MiniCPM-V...",
            COLORS["muted"],
            self.small_scale,
        )
        self.draw_text(
            canvas,
            margin,
            self.height - margin - 16 * self.scale,
            "Keep the device connected.",
            COLORS["warning"],
            self.small_scale,
        )
        self.display.show(canvas)

    def show_result(self, finished):
        report = finished["report"]
        analysis = report["analysis"]
        quality = analysis["evidence_quality"]["score"]
        margin = max(14, self.width // 20)
        body_scale = max(1, self.small_scale)
        line_width = max(34, self.width // (6 * body_scale))
        button_height = max(30, 26 * self.scale)
        button_y = self.height - button_height - margin

        for page in range(4):
            canvas = self.blank()
            self.draw_text(
                canvas,
                margin,
                margin,
                "Evidence pack ready  %d/4" % (page + 1),
                COLORS["accent"],
            )

            if page == 0:
                self.draw_text(
                    canvas,
                    margin,
                    margin + 30 * self.scale,
                    "Quality %d/100" % quality,
                    COLORS["warning"] if quality < 80 else COLORS["accent"],
                )
                self.draw_text(
                    canvas,
                    margin,
                    margin + 58 * self.scale,
                    "Case " + report["case"]["id"],
                    COLORS["muted"],
                    self.small_scale,
                )
                label = analysis.get("label_read", {})
                label_text = " / ".join(
                    value
                    for value in (label.get("order_id"), label.get("sku"))
                    if value
                )
                y = margin + 86 * self.scale
                if label_text:
                    self.draw_text(
                        canvas,
                        margin,
                        margin + 76 * self.scale,
                        "Label: " + clipped_text(label_text, 28),
                        COLORS["accent"],
                        self.small_scale,
                    )
                    y += 5 * self.scale
                for line in wrap_text(analysis["case_summary"], line_width, 4):
                    self.draw_text(canvas, margin, y, line, COLORS["text"], body_scale)
                    y += 15 * body_scale
            elif page == 1:
                y = margin + 28 * self.scale
                self.draw_text(
                    canvas,
                    margin,
                    y,
                    "VISUAL FINDINGS",
                    COLORS["warning"],
                    self.small_scale,
                )
                y += 20 * self.small_scale
                for finding in analysis["visual_findings"][:3]:
                    for line_index, line in enumerate(
                        wrap_text(finding, line_width - 2, 2)
                    ):
                        prefix = "- " if line_index == 0 else "  "
                        self.draw_text(
                            canvas,
                            margin,
                            y,
                            prefix + line,
                            COLORS["text"],
                            body_scale,
                        )
                        y += 14 * body_scale
                    y += 4
                missing = analysis["evidence_quality"].get("missing", [])
                if missing:
                    y += 4
                    self.draw_text(
                        canvas,
                        margin,
                        y,
                        "TO IMPROVE: " + clipped_text(missing[0], line_width - 12),
                        COLORS["warning"],
                        body_scale,
                    )
            elif page == 2:
                y = margin + 28 * self.scale
                self.draw_text(
                    canvas,
                    margin,
                    y,
                    "PLATFORM REASON",
                    COLORS["warning"],
                    self.small_scale,
                )
                y += 20 * self.small_scale
                for line in wrap_text(analysis["platform_reason"], line_width, 3):
                    self.draw_text(canvas, margin, y, line, COLORS["text"], body_scale)
                    y += 15 * body_scale
                y += 8
                self.draw_text(
                    canvas,
                    margin,
                    y,
                    "ENGLISH CLAIM DRAFT",
                    COLORS["warning"],
                    self.small_scale,
                )
                y += 20 * self.small_scale
                for line in wrap_text(analysis["claim_message_en"], line_width, 4):
                    self.draw_text(canvas, margin, y, line, COLORS["muted"], body_scale)
                    y += 15 * body_scale
            else:
                y = margin + 30 * self.scale
                self.draw_text(
                    canvas,
                    margin,
                    y,
                    "Saved on this device",
                    COLORS["text"],
                )
                y += 28 * self.scale
                self.draw_text(
                    canvas,
                    margin,
                    y,
                    "report.md + report.json",
                    COLORS["accent"],
                    self.small_scale,
                )
                y += 18 * self.small_scale
                self.draw_text(
                    canvas,
                    margin,
                    y,
                    "%d original evidence photos" % len(report["captures"]),
                    COLORS["text"],
                    self.small_scale,
                )
                y += 18 * self.small_scale
                self.draw_text(
                    canvas,
                    margin,
                    y,
                    "Human review required before submission.",
                    COLORS["warning"],
                    self.small_scale,
                )
                y += 18 * self.small_scale
                self.draw_text(
                    canvas,
                    margin,
                    y,
                    clipped_text(finished["json_path"], line_width),
                    COLORS["muted"],
                    body_scale,
                )

            self.draw_button(
                canvas,
                margin,
                button_y,
                self.width - margin * 2,
                button_height,
                "NEW CASE" if page == 3 else "NEXT",
                filled=True,
            )
            self.display.show(canvas)
            self.wait_for_tap()

    def show_error(self, message):
        canvas = self.blank()
        margin = max(14, self.width // 20)
        self.draw_text(canvas, margin, margin, "PineProof error", COLORS["danger"])
        y = margin + 32 * self.scale
        for line in wrap_text(message, max(34, self.width // (6 * self.scale)), 7):
            self.draw_text(canvas, margin, y, line, COLORS["text"], self.small_scale)
            y += 15 * self.small_scale
        self.draw_text(
            canvas,
            margin,
            self.height - margin - 16 * self.scale,
            "Tap to return.",
            COLORS["muted"],
            self.small_scale,
        )
        self.display.show(canvas)
        self.wait_for_tap()


def camera_factory(width, height):
    return camera.Camera(width, height)


def main():
    try:
        config = load_config()
    except Exception as error:
        ui = PineProofUI({"api": {}, "case_defaults": {}, "storage": {}})
        ui.show_error("Could not load config: %s" % error)
        return

    ui = PineProofUI(config)
    while not app.need_exit():
        issue_code = ui.show_home()
        if not issue_code:
            break

        ui.show_preparing(issue_code)
        acquire_busy()
        try:
            defaults = config.get("case_defaults", {})
            root = config.get("storage", {}).get(
                "case_root",
                "/root/pineproof/cases",
            )
            case = EvidenceCase(root, issue_code, defaults).start()
            captures = ui.capture_flows(camera_factory)
            if captures is None:
                break
            for index, jpeg_bytes in enumerate(captures):
                case.add_capture(index, jpeg_bytes)

            ui.show_analyzing(case)
            model_error = None
            try:
                analysis = analyze_with_model(case.snapshot(), config)
            except Exception as error:
                model_error = str(error)
                analysis = fallback_analysis(
                    issue_code,
                    len(case.captures),
                    model_error,
                )
            finished = case.finish(analysis)
            if model_error:
                write_text(
                    os.path.join(case.case_dir, "analysis_error.txt"),
                    model_error + "\n",
                )
            ui.show_result(finished)
        except Exception:
            message = traceback.format_exc(limit=2)
            ui.show_error(clipped_text(message, 220))
        finally:
            release_busy()


if __name__ == "__main__":
    try:
        main()
    finally:
        release_busy()

