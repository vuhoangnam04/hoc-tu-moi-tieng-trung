"""Generate crisp seal-crimson app icons (PNG 192/512 + ICO) for PWA and Windows desktop."""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

APP_DIR = Path(__file__).resolve().parent
ICON_DIR = APP_DIR / "static" / "icons"

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
    r"C:\Windows\Fonts\arialbd.ttf",
]


def _load_font(size: int):
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def make_icon(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded square seal-crimson background
    radius = int(size * 0.22)
    draw.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=(140, 29, 36, 255))

    # Subtle inner gold border
    pad = max(4, int(size * 0.06))
    draw.rounded_rectangle(
        [pad, pad, size - 1 - pad, size - 1 - pad],
        radius=max(6, radius - pad),
        outline=(224, 166, 66, 210),
        width=max(2, int(size * 0.025)),
    )

    # Centered character "汉"
    font = _load_font(int(size * 0.56))
    text = "汉"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (size - tw) / 2 - bbox[0]
    ty = (size - th) / 2 - bbox[1] - size * 0.02
    draw.text((tx, ty), text, font=font, fill=(255, 250, 240, 255))
    return img


def main():
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    for sz in (192, 512):
        icon = make_icon(sz)
        icon.save(ICON_DIR / f"icon-{sz}.png")
    ico = make_icon(256)
    ico.save(ICON_DIR / "app.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"Generated icons in {ICON_DIR}")


if __name__ == "__main__":
    main()
