"""Two more thumbnail options: A = thinking photo, C = no face (the app's red card)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent / "work"
OUT = HERE / "thumbs"
W, H = 1280, 720
F = "C:/Windows/Fonts/"


def font(n, s):
    return ImageFont.truetype(F + n, s)


def receipt(w=400, h=300):
    rec = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rec)
    rd.rectangle([0, 0, w, h - 16], fill=(250, 248, 240, 255))
    for x in range(0, w, 16):
        rd.polygon([(x, h - 16), (x + 8, h), (x + 16, h - 16)], fill=(250, 248, 240, 255))
    rd.text((w / 2, 22), "RECEIPT", font=font("ariblk.ttf", 30), fill=(30, 30, 30), anchor="mt")
    rd.line([(26, 70), (w - 26, 70)], fill=(150, 150, 150), width=2)
    rd.text((30, 88), "MAR 3", font=font("segoeui.ttf", 22), fill=(90, 90, 90))
    rd.text((30, 114), "₹40 LAKH MRR", font=font("seguisb.ttf", 32), fill=(20, 20, 20))
    rd.text((30, 176), "APR 8", font=font("segoeui.ttf", 22), fill=(90, 90, 90))
    rd.text((30, 202), "₹4.2 CR ARR", font=font("seguisb.ttf", 32), fill=(20, 20, 20))
    rd.ellipse([14, 190, 270, 256], outline=(220, 30, 30), width=6)
    return rec


def stamp(text="-12%", size=82):
    s = Image.new("RGBA", (270, 130), (0, 0, 0, 0))
    d = ImageDraw.Draw(s)
    d.rounded_rectangle([6, 6, 264, 124], radius=16, outline=(230, 25, 25, 255), width=9)
    d.text((135, 65), text, font=font("ariblk.ttf", size), fill=(230, 25, 25, 255), anchor="mm")
    return s


def paste_shadowed(canvas, img, xy, blur=12):
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sh.paste((0, 0, 0, 160), (0, 0), img.split()[3])
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    canvas.paste(sh, (xy[0] + 14, xy[1] + 14), sh)
    canvas.paste(img, xy, img)


# ---------- A: thinking pose, text on the right
src = Image.open(HERE.parent / "raw/photo_thinking.jpg").convert("RGB")  # 1600x1200
bg = src.crop((0, 120, 1600, 1020)).resize((W, H), Image.LANCZOS)
bg = ImageEnhance.Contrast(bg).enhance(1.12)
bg = ImageEnhance.Color(bg).enhance(1.1)
shade = Image.new("L", (W, H))
sd = ImageDraw.Draw(shade)
for x in range(W):
    sd.line([(x, 0), (x, H)], fill=int(max(0, min(185, (x - 700) * 0.5))))
bg.paste(Image.new("RGB", (W, H), (12, 10, 10)), (0, 0), shade)
d = ImageDraw.Draw(bg)
for i, (t, c) in enumerate([("DID THE", "white"), ("FOUNDER", "white"), ("LIE?", (255, 212, 43))]):
    d.text((W - 40, 30 + i * 108), t, font=font("ariblk.ttf", 100), fill=c, anchor="ra", stroke_width=10, stroke_fill="black")
paste_shadowed(bg, receipt().rotate(-5, resample=Image.BICUBIC, expand=True), (790, 380))
st = stamp().rotate(10, resample=Image.BICUBIC, expand=True)
bg.paste(st, (1010, 560), st)
bg.save(OUT / "option_A_thinking.png")

# ---------- C: no face, the app's real red card
frame = Image.open(HERE / "frame45.png").convert("RGB")  # 1920x1080 screen-demo frame
card = frame.crop((1088, 395, 1822, 690))
card = card.resize((int(card.width * 1.45), int(card.height * 1.45)), Image.LANCZOS)
canvas = Image.new("RGB", (W, H), (14, 14, 18))
cd = ImageDraw.Draw(canvas)
for r in range(520, 0, -8):  # soft red glow behind the card
    a = int(40 * (1 - r / 520))
    cd.ellipse([W / 2 - r * 1.6, 470 - r, W / 2 + r * 1.6, 470 + r], fill=(14 + a * 2, 14, 18))
cardr = card.convert("RGBA").rotate(-3, resample=Image.BICUBIC, expand=True)
paste_shadowed(canvas, cardr, ((W - cardr.width) // 2, 250), blur=18)
cd.text((W / 2, 30), "MY AI CAUGHT IT", font=font("ariblk.ttf", 104), fill="white", anchor="ma", stroke_width=10, stroke_fill="black")
cd.text((W / 2, 150), "₹40 LAKH → ₹35 LAKH", font=font("seguisb.ttf", 64), fill=(255, 212, 43), anchor="ma", stroke_width=6, stroke_fill="black")
st = stamp().rotate(-12, resample=Image.BICUBIC, expand=True)
canvas.paste(st, (W - 330, H - 230), st)
canvas.save(OUT / "option_C_card.png")
print("ok")
