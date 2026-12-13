"""Build assets/icon.ico (same design as the Chrome extension icon), drawn at each size."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "teluguconnect_desktop" / "assets" / "icon.ico"
FONT = "C:/Windows/Fonts/Nirmala.ttc"
BG, FG = (67, 56, 202, 255), (255, 255, 255, 255)


def icon(size: int) -> Image.Image:
    s = size * 8
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * 0.22), fill=BG)
    d.text((s / 2, s / 2), "తె", font=ImageFont.truetype(FONT, int(s * 0.62), index=1), fill=FG, anchor="mm")
    return img.resize((size, size), Image.LANCZOS)


sizes = [16, 24, 32, 48, 64, 128, 256]
OUT.parent.mkdir(parents=True, exist_ok=True)
icon(256).save(OUT, sizes=[(s, s) for s in sizes], append_images=[icon(s) for s in sizes[:-1]])
print("wrote", OUT)
