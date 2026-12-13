"""Generate the extension icons (rounded indigo square with 'తె') using Pillow + Nirmala UI."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "public" / "icons"
FONT = "C:/Windows/Fonts/Nirmala.ttc"   # has Telugu glyphs; Windows only (icons are committed)
BG, FG = (67, 56, 202, 255), (255, 255, 255, 255)

def icon(size: int) -> Image.Image:
    scale = 8  # draw large, downsample for smooth edges
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * 0.22), fill=BG)
    font = ImageFont.truetype(FONT, int(s * 0.62), index=1)  # Nirmala UI Bold
    d.text((s / 2, s / 2), "తె", font=font, fill=FG, anchor="mm")
    return img.resize((size, size), Image.LANCZOS)

OUT.mkdir(parents=True, exist_ok=True)
for size in (16, 32, 48, 128):
    icon(size).save(OUT / f"icon{size}.png")
print("icons written to", OUT)
