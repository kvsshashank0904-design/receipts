"""Make the YouTube thumbnail (1280x720) from a frame of the intro clip.

    .venv\\Scripts\\python.exe video\\thumbnail.py
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
FRAME = HERE / "work/thumb/c8.png"
OUT = HERE / "thumbnail.png"
W, H = 1280, 720
F = "C:/Windows/Fonts/"


def font(name, size):
    return ImageFont.truetype(F + name, size)


def outlined(d, xy, text, fnt, fill, stroke=8, stroke_fill="black", anchor="la"):
    d.text(xy, text, font=fnt, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill, anchor=anchor)


# ---- background: the face, cropped close and warmed up
src = Image.open(FRAME).convert("RGB")  # 1024x576
face = src.crop((180, 0, 1024, 475)).resize((W, H), Image.LANCZOS)  # whole face, wall on the right
face = ImageEnhance.Contrast(face).enhance(1.15)
face = ImageEnhance.Color(face).enhance(1.1)
face = face.filter(ImageFilter.UnsharpMask(radius=2, percent=80))
canvas = face.copy()

# darken the right side so the receipt and text pop
shade = Image.new("L", (W, H))
sd = ImageDraw.Draw(shade)
for x in range(W):
    sd.line([(x, 0), (x, H)], fill=int(max(0, min(210, (x - 620) * 0.5))))
canvas.paste(Image.new("RGB", (W, H), (10, 10, 14)), (0, 0), shade)

# ---- the receipt
rw, rh = 440, 340
rec = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
rd = ImageDraw.Draw(rec)
rd.rectangle([0, 0, rw, rh - 18], fill=(250, 248, 240, 255))
for x in range(0, rw, 18):  # torn bottom edge
    rd.polygon([(x, rh - 18), (x + 9, rh), (x + 18, rh - 18)], fill=(250, 248, 240, 255))
mono_b = font("seguisb.ttf", 34)
small = font("segoeui.ttf", 24)
rd.text((rw / 2, 28), "RECEIPT", font=font("ariblk.ttf", 34), fill=(30, 30, 30), anchor="mt")
rd.line([(30, 80), (rw - 30, 80)], fill=(150, 150, 150), width=2)
rd.text((34, 105), "MAR 3", font=small, fill=(90, 90, 90))
rd.text((34, 135), "₹40 LAKH MRR", font=mono_b, fill=(20, 20, 20))
rd.text((34, 205), "APR 8", font=small, fill=(90, 90, 90))
rd.text((34, 235), "₹4.2 CR ARR", font=mono_b, fill=(20, 20, 20))
rd.ellipse([18, 222, 300, 292], outline=(220, 30, 30), width=6)  # red marker circle
rec = rec.rotate(-6, resample=Image.BICUBIC, expand=True)
shadow = Image.new("RGBA", rec.size, (0, 0, 0, 0))
shadow.paste((0, 0, 0, 150), (0, 0), rec.split()[3])
shadow = shadow.filter(ImageFilter.GaussianBlur(12))
canvas.paste(shadow, (805, 255), shadow)
canvas.paste(rec, (790, 240), rec)

# red "-12%" stamp
stamp = Image.new("RGBA", (300, 150), (0, 0, 0, 0))
st = ImageDraw.Draw(stamp)
st.rounded_rectangle([6, 6, 294, 144], radius=18, outline=(225, 25, 25, 255), width=10)
st.text((150, 75), "-12%", font=font("ariblk.ttf", 92), fill=(225, 25, 25, 255), anchor="mm")
stamp = stamp.rotate(14, resample=Image.BICUBIC, expand=True)
canvas.paste(stamp, (960, 520), stamp)

# ---- headline
d = ImageDraw.Draw(canvas)
outlined(d, (40, 26), "AI KEEPS", font("ariblk.ttf", 108), "white", stroke=10)
outlined(d, (40, 150), "RECEIPTS", font("ariblk.ttf", 108), (255, 212, 43), stroke=10)

canvas.save(OUT, quality=95)
print("wrote", OUT)
