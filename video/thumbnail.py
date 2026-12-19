"""Make the YouTube thumbnail (1280x720) from the presenter photo.

    .venv\\Scripts\\python.exe video\\thumbnail.py
Uses video/raw/photo_shocked.jpg (kept out of git); writes video/thumbnail.png.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
PHOTO = HERE / "raw/photo_shocked.jpg"
OUT = HERE / "thumbnail.png"
W, H = 1280, 720
F = "C:/Windows/Fonts/"


def font(name, size):
    return ImageFont.truetype(F + name, size)


# ---- background: the photo, cropped to 16:9 around the face and hand
src = Image.open(PHOTO).convert("RGB")  # 1600x1200
bg = src.crop((0, 60, 1600, 960)).resize((W, H), Image.LANCZOS)
bg = ImageEnhance.Contrast(bg).enhance(1.12)
bg = ImageEnhance.Color(bg).enhance(1.12)
bg = ImageEnhance.Brightness(bg).enhance(1.05)
bg = bg.filter(ImageFilter.UnsharpMask(radius=2, percent=70))

# darken the left side (bed, wall) so the text and receipt pop
shade = Image.new("L", (W, H))
sd = ImageDraw.Draw(shade)
for x in range(W):
    sd.line([(x, 0), (x, H)], fill=int(max(0, min(170, (480 - x) * 0.45))))
bg.paste(Image.new("RGB", (W, H), (12, 10, 10)), (0, 0), shade)
canvas = bg

# ---- the receipt, bottom-left
rw, rh = 400, 300
rec = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
rd = ImageDraw.Draw(rec)
rd.rectangle([0, 0, rw, rh - 16], fill=(250, 248, 240, 255))
for x in range(0, rw, 16):  # torn bottom edge
    rd.polygon([(x, rh - 16), (x + 8, rh), (x + 16, rh - 16)], fill=(250, 248, 240, 255))
big = font("seguisb.ttf", 32)
small = font("segoeui.ttf", 22)
rd.text((rw / 2, 22), "RECEIPT", font=font("ariblk.ttf", 30), fill=(30, 30, 30), anchor="mt")
rd.line([(26, 70), (rw - 26, 70)], fill=(150, 150, 150), width=2)
rd.text((30, 88), "MAR 3", font=small, fill=(90, 90, 90))
rd.text((30, 114), "₹40 LAKH MRR", font=big, fill=(20, 20, 20))
rd.text((30, 176), "APR 8", font=small, fill=(90, 90, 90))
rd.text((30, 202), "₹4.2 CR ARR", font=big, fill=(20, 20, 20))
rd.ellipse([14, 190, 270, 256], outline=(220, 30, 30), width=6)
rec = rec.rotate(5, resample=Image.BICUBIC, expand=True)
shadow = Image.new("RGBA", rec.size, (0, 0, 0, 0))
shadow.paste((0, 0, 0, 160), (0, 0), rec.split()[3])
shadow = shadow.filter(ImageFilter.GaussianBlur(12))
canvas.paste(shadow, (52, 392), shadow)
canvas.paste(rec, (38, 378), rec)

# red "-12%" stamp, overlapping the receipt's corner
stamp = Image.new("RGBA", (270, 130), (0, 0, 0, 0))
st = ImageDraw.Draw(stamp)
st.rounded_rectangle([6, 6, 264, 124], radius=16, outline=(230, 25, 25, 255), width=9)
st.text((135, 65), "-12%", font=font("ariblk.ttf", 82), fill=(230, 25, 25, 255), anchor="mm")
stamp = stamp.rotate(-12, resample=Image.BICUBIC, expand=True)
canvas.paste(stamp, (300, 560), stamp)

# ---- headline, top-left
d = ImageDraw.Draw(canvas)
d.text((36, 22), "AI KEEPS", font=font("ariblk.ttf", 100), fill="white", stroke_width=10, stroke_fill="black")
d.text((36, 136), "RECEIPTS", font=font("ariblk.ttf", 100), fill=(255, 212, 43), stroke_width=10, stroke_fill="black")

canvas.save(OUT)
print("wrote", OUT)
