"""
Generate multiping_icon.png — 1024×1024 macOS app icon
Style: Light / Day theme — เขียว + ขาว เข้ากับ MultiPing v6 UI
"""
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SIZE   = 1024
OUT    = Path(__file__).parent / "multiping_icon.png"

# ── Palette (Day theme) ───────────────────────────────────────────
BG_TOP    = (245, 250, 246)   # ขาวอมเขียวอ่อนมาก
BG_BOT    = (230, 242, 232)   # เขียวอ่อนมากด้านล่าง
GREEN     = (22,  163,  74)   # #16a34a — accent หลัก
GREEN_D   = (21,  128,  61)   # #15803d — เข้มกว่า
GREEN_L   = (187, 247, 208)   # #bbf7d0 — อ่อนมาก
WHITE     = (255, 255, 255)
DARK      = (17,  17,  17)    # text
SHADOW    = (0, 0, 0)

cx = cy = SIZE // 2
CORNER   = int(SIZE * 0.225)   # macOS rounded corner

def lerp(a, b, t):
    return tuple(int(a[i] + (b[i]-a[i])*t) for i in range(3))

def find_font(size):
    for p in [
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNSDisplay.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()

# ── Canvas ────────────────────────────────────────────────────────
img  = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

# 1 ── Rounded-rect background — gradient ขาว→เขียวอ่อน ─────────
bg = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
bd = ImageDraw.Draw(bg, "RGBA")

# Gradient: วาดแถบแนวนอน interpolate BG_TOP→BG_BOT
for y in range(SIZE):
    t   = y / SIZE
    col = lerp(BG_TOP, BG_BOT, t)
    bd.line([(0, y), (SIZE, y)], fill=(*col, 255))

# Clip ให้เป็น rounded rect
mask_bg = Image.new("L", (SIZE, SIZE), 0)
ImageDraw.Draw(mask_bg).rounded_rectangle(
    [0, 0, SIZE-1, SIZE-1], radius=CORNER, fill=255)
bg.putalpha(mask_bg)
img.alpha_composite(bg)

draw = ImageDraw.Draw(img, "RGBA")

# 2 ── Soft card shadow (เหมือน KPI card ใน UI) ───────────────────
card_m  = 120
card_r  = 80
card = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
cd   = ImageDraw.Draw(card, "RGBA")
cd.rounded_rectangle(
    [card_m, card_m+30, SIZE-card_m, SIZE-card_m+30],
    radius=card_r,
    fill=(0, 0, 0, 40))
card = card.filter(ImageFilter.GaussianBlur(radius=28))
img.alpha_composite(card)

# 3 ── White card ─────────────────────────────────────────────────
draw = ImageDraw.Draw(img, "RGBA")
draw.rounded_rectangle(
    [card_m, card_m, SIZE-card_m, SIZE-card_m],
    radius=card_r,
    fill=(*WHITE, 255),
)
# Card border เขียวบาง
draw.rounded_rectangle(
    [card_m, card_m, SIZE-card_m, SIZE-card_m],
    radius=card_r,
    outline=(*GREEN_L, 255),
    width=4,
)

# 4 ── Green header stripe ─────────────────────────────────────────
stripe_h = 200
draw.rounded_rectangle(
    [card_m, card_m, SIZE-card_m, card_m+stripe_h],
    radius=card_r,
    fill=(*GREEN, 255),
)
# ทับด้านล่างของ stripe ให้ตรง
draw.rectangle(
    [card_m, card_m+card_r, SIZE-card_m, card_m+stripe_h],
    fill=(*GREEN, 255))

# 5 ── Ping arcs (สัญลักษณ์ ping/network) ────────────────────────
# วางบนพื้นขาวใน card กลาง-ล่าง
arc_cx = cx
arc_cy = cy + 100

# วงกลมจุดกลาง
dot_r = 32
draw.ellipse(
    [arc_cx-dot_r, arc_cy-dot_r, arc_cx+dot_r, arc_cy+dot_r],
    fill=(*GREEN, 255))

# arcs 3 วง — เขียว gradient อ่อนลง
arc_data = [
    (110, 8, 255),
    (185, 6, 170),
    (260, 5, 90),
]
for rad, lw, alpha in arc_data:
    for w in range(lw):
        r = rad - lw//2 + w
        a = max(20, alpha - w*20)
        draw.arc(
            [arc_cx-r, arc_cy-r, arc_cx+r, arc_cy+r],
            start=210, end=330,
            fill=(*GREEN, a), width=1)

# เส้นตรง 3 เส้น (แทน IP rows ใน table)
line_x1 = card_m + 60
line_x2 = SIZE - card_m - 60
line_y_start = card_m + stripe_h + 70
line_gap = 72

for i in range(3):
    y = line_y_start + i * line_gap
    # เส้น separator
    draw.line([(line_x1, y+line_gap-2), (line_x2, y+line_gap-2)],
               fill=(*GREEN_L, 200), width=2)
    # dot สถานะ
    dot_x = line_x1 + 24
    dot_c = GREEN if i < 2 else (220, 38, 38)   # row 3 = offline (แดง)
    draw.ellipse([dot_x-12, y+14, dot_x+12, y+38],
                  fill=(*dot_c, 255))
    # bar latency
    bar_w = [280, 210, 0][i]
    if bar_w > 0:
        draw.rounded_rectangle(
            [dot_x+36, y+16, dot_x+36+bar_w, y+36],
            radius=8,
            fill=(*lerp(GREEN, (134, 239, 172), 0.4), 180))

# 6 ── "MP" text บน header stripe ────────────────────────────────
font_big = find_font(180)
font_sub = find_font(44)

label = "MP"
bb    = ImageDraw.Draw(img).textbbox((0,0), label, font=font_big)
tw, th = bb[2]-bb[0], bb[3]-bb[1]
tx = cx - tw//2 - bb[0]
ty = card_m + (stripe_h - th)//2 - bb[1] - 10

# Shadow
sh_layer = Image.new("RGBA", (SIZE, SIZE), (0,0,0,0))
ImageDraw.Draw(sh_layer).text((tx+3,ty+5), label, font=font_big,
                               fill=(0,0,0,60))
sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(4))
img.alpha_composite(sh_layer)

draw = ImageDraw.Draw(img, "RGBA")
draw.text((tx, ty), label, font=font_big, fill=(*WHITE, 255))

# Subtitle
sub = "MULTIPING"
bb2 = draw.textbbox((0,0), sub, font=font_sub)
sw  = bb2[2]-bb2[0]
draw.text((cx - sw//2 - bb2[0],
           card_m + stripe_h - 52),
          sub, font=font_sub, fill=(*GREEN_L, 230))

# 7 ── Clip ทั้งหมดเป็น rounded rect ─────────────────────────────
final_mask = Image.new("L", (SIZE, SIZE), 0)
ImageDraw.Draw(final_mask).rounded_rectangle(
    [0, 0, SIZE-1, SIZE-1], radius=CORNER, fill=255)
img.putalpha(final_mask)

img.save(OUT, "PNG")
print(f"✅ Saved → {OUT}  ({SIZE}×{SIZE})")
