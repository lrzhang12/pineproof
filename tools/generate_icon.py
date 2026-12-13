from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "app" / "icon.png"


def main():
    size = 512
    image = Image.new("RGBA", (size, size), (7, 17, 24, 255))
    draw = ImageDraw.Draw(image)

    for radius in range(360, 0, -8):
        alpha = int(4 + (360 - radius) * 0.035)
        draw.ellipse(
            (256 - radius, 256 - radius, 256 + radius, 256 + radius),
            fill=(34, 215, 138, alpha),
        )

    shield = [
        (256, 72),
        (406, 132),
        (388, 310),
        (332, 394),
        (256, 442),
        (180, 394),
        (124, 310),
        (106, 132),
    ]
    draw.polygon(shield, fill=(28, 48, 60, 255), outline=(82, 236, 170, 255))
    draw.line(shield + [shield[0]], fill=(82, 236, 170, 255), width=14, joint="curve")

    draw.line(
        [(174, 250), (230, 306), (346, 186)],
        fill=(110, 255, 190, 255),
        width=34,
        joint="curve",
    )
    for x, y in [(174, 250), (230, 306), (346, 186)]:
        draw.ellipse((x - 17, y - 17, x + 17, y + 17), fill=(110, 255, 190, 255))

    image.save(OUTPUT, format="PNG")
    print(OUTPUT)


if __name__ == "__main__":
    main()

