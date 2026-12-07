#!/usr/bin/env python3
"""ASTRA, THE STARWOVEN TRAVELLER - Episode One: The Sky Is a Cassette.

Generates a 60s vertical (1080x1920) 80s New Age space-magic fantasy pilot:
8 shots, 12 fps, synth pad audio synthesized from code. Everything is drawn
with PIL + numpy; nothing borrowed, no real people, all original.

Premise (novelty-checked): the night sky is a chrome cassette tape and the
stars are the songs on it. Tonight the tape jammed. Astra, a hooded
traveller, rewinds the sky with a pencil.
"""
import math
import os
import random
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
FPS = 12
DUR = 60
NFRAMES = FPS * DUR
SEG = 5  # seconds per render segment
HERE = os.path.dirname(os.path.abspath(__file__))
SEGDIR = os.path.join(HERE, ".segments")
OUT = os.path.join(HERE, "video.mp4")
AUDIO = os.path.join(HERE, "audio.wav")

rng = random.Random(1986)

# ---------- palette ----------
INK = (10, 4, 26)
VIOLET = (46, 16, 86)
MAGENTA = (255, 46, 136)
PINK = (255, 110, 199)
TEAL = (25, 227, 214)
CYAN = (90, 220, 255)
GOLD = (255, 215, 106)
CHROME = (214, 224, 238)
CREAM = (255, 240, 214)

FONT_BIG = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def font(size, bold=True):
    return ImageFont.truetype(FONT_BIG if bold else FONT, size)


# ---------- helpers ----------
def vgrad(top, mid, bot):
    """Vertical gradient, numpy -> PIL image."""
    t = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    top = np.array(top, dtype=np.float32)
    mid = np.array(mid, dtype=np.float32)
    bot = np.array(bot, dtype=np.float32)
    upper = top[None, None, :] * (1 - t * 2) + mid[None, None, :] * (t * 2)
    upper = np.where(t < 0.5, upper, 0)
    lower = mid[None, None, :] * (2 - t * 2) + bot[None, None, :] * (t * 2 - 1)
    lower = np.where(t >= 0.5, lower, 0)
    arr = np.repeat(np.where(t < 0.5, upper, lower), W, axis=1)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def nebula(base, blobs):
    """Soft coloured blobs blurred into the sky."""
    layer = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(layer)
    for (x, y, r, col) in blobs:
        d.ellipse([x - r, y - r * 0.62, x + r, y + r * 0.62], fill=col)
    layer = layer.filter(ImageFilter.GaussianBlur(90))
    arr = np.clip(np.asarray(base, dtype=np.float32) +
                  np.asarray(layer, dtype=np.float32) * 0.55, 0, 255)
    return Image.fromarray(arr.astype(np.uint8))


def make_stars(n, y0=0, y1=1250, bright=1.0):
    out = []
    for _ in range(n):
        out.append((rng.uniform(0, W), rng.uniform(y0, y1),
                    rng.uniform(0.7, 2.6), rng.uniform(0, 6.28),
                    rng.choice([(255, 255, 255), (255, 220, 240),
                                (190, 240, 255), (255, 215, 106)]),
                    rng.uniform(0.5, 1.0) * bright))
    return out


def draw_stars(d, stars, t, tw=0.6):
    for (x, y, r, ph, col, b) in stars:
        a = b * (0.55 + 0.45 * math.sin(t * 1.7 + ph))
        rr = r * (0.7 + 0.3 * math.sin(t * 1.7 + ph))
        d.ellipse([x - rr, y - rr, x + rr, y + rr],
                  fill=col + (int(255 * a),))
        if r > 2.0:
            d.line([x - rr * 3, y, x + rr * 3, y], fill=col + (int(90 * a),), width=1)
            d.line([x, y - rr * 3, x, y + rr * 3], fill=col + (int(90 * a),), width=1)


def glow_sprite(size, color, power=1.0):
    """Radial glow, RGBA. Analytic falloff: alpha is 0 at the corners,
    so the glow reads as a round halo, never a flat rectangle."""
    yy, xx = np.mgrid[0:size, 0:size]
    r = np.sqrt((xx - size / 2.0) ** 2 + (yy - size / 2.0) ** 2) / (size / 2.0)
    a = np.clip(1.0 - r, 0, 1) ** 2
    out = np.zeros((size, size, 4), dtype=np.uint8)
    for i in range(3):
        out[:, :, i] = color[i]
    out[:, :, 3] = np.clip(a * 255 * power, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def text_glow(img, cx, y, s, fnt, color, glow_color, tracking=6):
    """Centered tracked text with a soft glow underneath. Auto-shrinks
    the font until the line fits the frame."""
    while True:
        total = sum(fnt.getlength(ch) + tracking for ch in s) - tracking
        if total <= W - 70 or fnt.size <= 24:
            break
        fnt = ImageFont.truetype(fnt.path, fnt.size - 4)
    x = cx - total / 2
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for ch in s:
        d.text((x, y), ch, font=fnt, fill=glow_color + (255,))
        x += fnt.getlength(ch) + tracking
    layer = layer.filter(ImageFilter.GaussianBlur(6))
    img.alpha_composite(layer)
    d = ImageDraw.Draw(img)
    x = cx - total / 2
    for ch in s:
        d.text((x, y), ch, font=fnt, fill=color + (255,))
        x += fnt.getlength(ch) + tracking


# ---------- sprites ----------
def traveller_sprite(scale=1.0):
    """Hooded traveller silhouette with glowing trim. One connected
    shape: pointed hood flowing straight into a flared cloak."""
    w, h = int(420 * scale), int(980 * scale)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = w // 2
    s = scale
    # cloak: single flared trapezoid, shoulders into hem, no notch
    cloak = [(cx - 78 * s, 205 * s), (cx + 78 * s, 205 * s),
             (cx + 118 * s, 520 * s), (cx + 172 * s, h - 8),
             (cx - 172 * s, h - 8), (cx - 118 * s, 520 * s)]
    d.polygon(cloak, fill=(8, 4, 20, 255))
    # hood: pointed top + round face opening, overlapping the cloak
    d.polygon([(cx - 62 * s, 96 * s), (cx, 2 * s), (cx + 62 * s, 96 * s),
               (cx + 88 * s, 210 * s), (cx - 88 * s, 210 * s)],
              fill=(8, 4, 20, 255))
    d.ellipse([cx - 95 * s, 26 * s, cx + 95 * s, 216 * s], fill=(8, 4, 20, 255))
    # face shadow with two glowing eyes
    d.ellipse([cx - 54 * s, 100 * s, cx + 54 * s, 196 * s], fill=(2, 1, 8, 255))
    for ex in (-22, 22):
        d.ellipse([cx + ex * s - 5, 142 * s, cx + ex * s + 5, 152 * s],
                  fill=(140, 240, 255, 255))
    # glowing trim along cloak edges
    d.line([(cx - 78 * s, 215 * s), (cx - 170 * s, h - 12)],
           fill=TEAL + (255,), width=max(3, int(5 * s)))
    d.line([(cx + 78 * s, 215 * s), (cx + 170 * s, h - 12)],
           fill=TEAL + (255,), width=max(3, int(5 * s)))
    d.line([(cx - 78 * s, 205 * s), (cx + 78 * s, 205 * s)],
           fill=MAGENTA + (255,), width=max(3, int(4 * s)))
    # chest sigil: small star
    sx, sy = cx, 380 * s
    for k in range(8):
        a = k * math.pi / 4
        d.line([sx, sy, sx + 26 * s * math.cos(a), sy + 26 * s * math.sin(a)],
               fill=GOLD + (255,), width=max(2, int(3 * s)))
    d.ellipse([sx - 8 * s, sy - 8 * s, sx + 8 * s, sy + 8 * s],
              fill=GOLD + (255,))
    return img


def sun_sprite():
    """Synthwave sun with slits, RGBA 900x900."""
    s = 900
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    arr = np.zeros((s, s, 4), dtype=np.uint8)
    yy, xx = np.mgrid[0:s, 0:s]
    cx = cy = s // 2
    r = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / (s * 0.42)
    t = np.clip((yy - 60) / (s - 120), 0, 1)
    top = np.array([255, 214, 106], dtype=np.float32)
    bot = np.array([255, 46, 136], dtype=np.float32)
    col = top[None, None, :] * (1 - t[:, :, None]) + bot[None, None, :] * t[:, :, None]
    mask = r <= 1.0
    slit = ((yy > s * 0.55) & (((yy - int(s * 0.55)) // 14) % 2 == 0) &
            (yy > s * 0.55 + (yy - s * 0.55) * 0.35))
    mask = mask & ~slit
    arr[:, :, 0:3] = col.astype(np.uint8)
    arr[:, :, 3] = np.where(mask, 255, 0).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def orb_sprite():
    """Chrome orb: radial gradient sphere, white core to magenta rim."""
    s = 460
    yy, xx = np.mgrid[0:s, 0:s]
    r = np.sqrt((xx - s / 2) ** 2 + (yy - s / 2) ** 2) / (s / 2)
    core = np.array([255, 255, 255], dtype=np.float32)
    mid = np.array([190, 222, 255], dtype=np.float32)
    rim = np.array([255, 46, 136], dtype=np.float32)
    col = np.where((r < 0.45)[..., None], core,
                   np.where((r < 0.8)[..., None], mid, rim))
    # blend core->mid and mid->rim smoothly
    w1 = np.clip((r - 0.35) / 0.45, 0, 1)[..., None]
    col = core * (1 - w1) + mid * w1
    w2 = np.clip((r - 0.7) / 0.3, 0, 1)[..., None]
    col = col * (1 - w2) + rim * w2
    arr = np.zeros((s, s, 4), dtype=np.uint8)
    arr[:, :, 0:3] = col.astype(np.uint8)
    arr[:, :, 3] = np.where(r <= 1.0, 255, 0).astype(np.uint8)
    img = Image.fromarray(arr, "RGBA")
    d = ImageDraw.Draw(img)
    d.ellipse([70, 55, 185, 150], fill=(255, 255, 255, 255))
    return img


def cassette_sprite():
    """Giant chrome cassette, RGBA 760x480."""
    w, h = 760, 480
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # body
    d.rounded_rectangle([6, 6, w - 6, h - 6], radius=42, fill=(226, 232, 244, 255),
                        outline=(120, 130, 155, 255), width=5)
    d.rounded_rectangle([26, 26, w - 26, h - 26], radius=32,
                        outline=(150, 160, 185, 255), width=3)
    # label
    d.rounded_rectangle([70, 60, w - 70, 210], radius=18, fill=(24, 8, 52, 255))
    d.text((w // 2, 88), "SIDE A", font=font(54), fill=(255, 215, 106, 255), anchor="ma")
    d.text((w // 2, 152), "★ THE SKY ★", font=font(44), fill=(255, 240, 214, 255), anchor="ma")
    # reels
    for cxr in (230, 530):
        d.ellipse([cxr - 78, 262, cxr + 78, 418], fill=(30, 16, 64, 255),
                  outline=(255, 110, 199, 255), width=5)
        d.ellipse([cxr - 34, 306, cxr + 34, 374], fill=(214, 224, 238, 255))
        for k in range(3):
            a = k * 2.094
            d.line([cxr, 340, cxr + 30 * math.cos(a), 340 + 30 * math.sin(a)],
                   fill=(30, 16, 64, 255), width=6)
    # tape window
    d.rounded_rectangle([300, 300, 460, 380], radius=10,
                        outline=(120, 130, 155, 255), width=3)
    return img


def pyramid_points(cx, base_y, half_w, height):
    return [(cx, base_y - height), (cx - half_w, base_y), (cx + half_w, base_y)]


def draw_pyramid(d, cx, base_y, half_w, height, t, glow_col=MAGENTA):
    pts = pyramid_points(cx, base_y, half_w, height)
    d.polygon(pts, outline=(230, 235, 245, 255), width=4)
    d.polygon([(cx, base_y - height), (cx, base_y), (cx - half_w, base_y)],
              fill=(255, 46, 136, 70))
    d.polygon([(cx, base_y - height), (cx, base_y), (cx + half_w, base_y)],
              fill=(25, 227, 214, 55))
    # floating cap
    cap_y = base_y - height - 26 - 10 * math.sin(t * 1.2)
    d.polygon([(cx, cap_y - 46), (cx - 62, cap_y + 8), (cx + 62, cap_y + 8)],
              outline=(255, 215, 106, 255), width=3)
    # beam
    d.line([cx, cap_y - 40, cx, cap_y - 190], fill=(255, 215, 106, 160), width=3)


def draw_grid(d, t, y0=1330, horizon=1330):
    vx, vy = W // 2, horizon
    for i in range(-9, 10):
        x = W // 2 + i * 150
        d.line([vx + i * 22, vy, x, H], fill=(255, 46, 136, 110), width=2)
    off = (t * 90) % 90
    z = 0
    while z < 8:
        y = horizon + (z * z) * 9 + off * (z + 1) * 0.55
        if y > H:
            break
        d.line([0, y, W, y], fill=(25, 227, 214, 120), width=2)
        z += 1


def draw_sigil_ring(d, cx, cy, r, t, color=GOLD, n=12):
    for k in range(n):
        a = t * 0.35 + k * 2 * math.pi / n
        x, y = cx + r * math.cos(a), cy + r * math.sin(a) * 0.92
        s = 13
        if k % 3 == 0:
            d.polygon([(x, y - s), (x + s, y + s), (x - s, y + s)],
                      outline=color + (230,), width=2)
        elif k % 3 == 1:
            d.ellipse([x - s, y - s, x + s, y + s], outline=color + (230,), width=2)
            d.line([x - s, y, x + s, y], fill=color + (230,), width=2)
        else:
            d.polygon([(x, y - s), (x + s, y), (x, y + s), (x - s, y)],
                      outline=color + (230,), width=2)
    d.ellipse([cx - r, cy - r * 0.92, cx + r, cy + r * 0.92],
              outline=color + (140,), width=2)


def draw_tape_ribbon(d, pts, t, width=7):
    for i in range(len(pts) - 1):
        f = i / max(1, len(pts) - 2)
        col = tuple(int(a + (b - a) * f) for a, b in zip(TEAL, MAGENTA))
        d.line([pts[i], pts[i + 1]], fill=col + (235,), width=width)
    for i, p in enumerate(pts[::3]):
        s = 5 + 3 * math.sin(t * 3 + i)
        d.ellipse([p[0] - s, p[1] - s, p[0] + s, p[1] + s],
                  fill=(255, 255, 255, 220))


# ---------- shared overlays ----------
SCAN = None
VIG = None


def overlays():
    global SCAN, VIG
    if SCAN is None:
        arr = np.zeros((H, W, 4), dtype=np.uint8)
        arr[::3, :, 3] = 14
        SCAN = Image.fromarray(arr, "RGBA")
        yy = np.linspace(-1, 1, H)[:, None]
        xx = np.linspace(-1, 1, W)[None, :]
        v = np.clip(1 - (xx ** 2 + yy ** 2) * 0.55, 0.55, 1)
        va = np.zeros((H, W, 4), dtype=np.uint8)
        va[:, :, 3] = ((1 - v) * 120).astype(np.uint8)
        VIG = Image.fromarray(va, "RGBA")
    return SCAN, VIG


# ---------- shot bases ----------
def base_sky(blobs, nstars=260):
    img = vgrad(INK, VIOLET, (24, 6, 44))
    img = nebula(img, blobs)
    return img, make_stars(nstars)


BLOBS = [
    (200, 300, 320, (90, 20, 130)), (880, 500, 380, (150, 30, 110)),
    (540, 180, 300, (40, 90, 160)), (120, 900, 260, (140, 40, 120)),
    (980, 1000, 300, (30, 110, 130)),
]
BASES = {}


def get_base(i):
    if i not in BASES:
        BASES[i] = base_sky(BLOBS)
    return BASES[i]


SUN = sun_sprite()
ORB = orb_sprite()
TRAV = traveller_sprite(1.0)
TRAV_SMALL = traveller_sprite(0.62)
CASS = cassette_sprite()
GLOW_MAG = glow_sprite(700, MAGENTA)
GLOW_TEAL = glow_sprite(700, TEAL)
GLOW_GOLD = glow_sprite(700, GOLD)


# ---------- shots: each takes (img RGBA, draw, t_local, t_global) ----------
def shot0(img, d, lt, gt):
    base, stars = get_base(0)
    img.paste(base, (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    draw_stars(d, stars, gt)
    # sun low on horizon
    img.alpha_composite(GLOW_MAG, (W // 2 - 350, 1080 - 350))
    img.paste(SUN, (W // 2 - 330, 1010), SUN)
    # chrome dune + grid
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(0, 1330), (W, 1330), (W, H), (0, H)], fill=(16, 6, 34, 255))
    draw_grid(d, gt)
    # traveller centre, large, back to viewer
    bob = 8 * math.sin(gt * 1.4)
    gx, gy = W // 2 - 210, 640 + int(bob)
    img.alpha_composite(GLOW_TEAL, (gx - 140, gy - 60))
    img.paste(TRAV, (gx, gy), TRAV)
    # title
    text_glow(img, W // 2, 150, "ASTRA", font(150), CREAM, MAGENTA)
    text_glow(img, W // 2, 330, "THE STARWOVEN TRAVELLER", font(46), TEAL, TEAL)
    text_glow(img, W // 2, 1760, "EPISODE ONE · THE SKY IS A CASSETTE", font(34),
              GOLD, GOLD)


def shot1(img, d, lt, gt):
    base, stars = get_base(1)
    img.paste(base, (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    draw_stars(d, stars, gt)
    img.alpha_composite(GLOW_MAG, (W // 2 - 350, 700 - 350))
    # giant cassette centre
    cw = 760
    cx, cy = W // 2 - cw // 2, 560 + int(10 * math.sin(gt * 1.1))
    img.paste(CASS, (cx, cy), CASS)
    # tangled ribbon spilling out, wobbling
    pts = []
    for i in range(26):
        f = i / 25
        x = 180 + f * 720 + 60 * math.sin(f * 9 + gt * 2.2) * (1 - f * 0.4)
        y = 1080 + f * 420 + 46 * math.sin(f * 6 + gt * 1.6)
        pts.append((x, y))
    draw_tape_ribbon(d, pts, gt, width=9)
    # pencil floating beside the cassette, short and clearly a pencil
    px, py = 760, 1250
    ang = -0.45 + math.sin(gt * 0.9) * 0.12
    ln = 170
    dx, dy = ln * math.cos(ang), ln * math.sin(ang)
    d.line([px - dx, py - dy, px + dx, py + dy], fill=(255, 215, 106, 255), width=16)
    d.polygon([(px + dx, py + dy), (px + dx + 30 * math.cos(ang), py + dy + 30 * math.sin(ang)),
               (px + dx + 15 * math.cos(ang + 1.57), py + dy + 15 * math.sin(ang + 1.57))],
              fill=(255, 240, 214, 255))
    d.line([px - dx, py - dy, px - dx - 22 * math.cos(ang), py - dy - 22 * math.sin(ang)],
           fill=(255, 110, 199, 255), width=16)
    # traveller small at bottom left, looking up
    img.paste(TRAV_SMALL, (90, 1280), TRAV_SMALL)
    text_glow(img, W // 2, 150, "THE TAPE JAMMED", font(72), CREAM, MAGENTA)
    text_glow(img, W // 2, 250, "THE STARS WENT QUIET", font(40), TEAL, TEAL)


def shot2(img, d, lt, gt):
    base, stars = get_base(2)
    img.paste(base, (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    # dim flickering stars: the tape jam stole their light
    for (x, y, r, ph, col, b) in stars:
        a = b * (0.25 + 0.35 * abs(math.sin(gt * 0.8 + ph)))
        d.ellipse([x - r, y - r, x + r, y + r], fill=col + (int(255 * a),))
    # tangled ribbon across the whole sky
    pts = []
    for i in range(40):
        f = i / 39
        x = f * W
        y = 420 + 260 * math.sin(f * 7 + gt * 0.7) + 90 * math.sin(f * 17 - gt * 1.3)
        pts.append((x, y))
    draw_tape_ribbon(d, pts, gt, width=8)
    # chrome pyramid right, dim
    draw_pyramid(d, 800, 1450, 240, 420, gt)
    d.polygon([(0, 1450), (W, 1450), (W, H), (0, H)], fill=(14, 5, 30, 255))
    draw_grid(d, gt)
    # traveller reaching up
    bob = 6 * math.sin(gt * 1.2)
    img.paste(TRAV_SMALL, (150, 1150 + int(bob)), TRAV_SMALL)
    text_glow(img, W // 2, 150, "A SKY WITH NO SONGS", font(64), CREAM, MAGENTA)


def shot3(img, d, lt, gt):
    base, stars = get_base(3)
    img.paste(base, (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    draw_stars(d, stars, gt)
    # sigil ring igniting around the cassette, wide enough to peek out
    img.alpha_composite(GLOW_GOLD, (W // 2 - 350, 950 - 350))
    draw_sigil_ring(d, W // 2, 950, 430, gt)
    draw_sigil_ring(d, W // 2, 950, 340, -gt * 0.6, color=TEAL)
    # cassette, pencil sliding into the left reel (progress with lt)
    prog = min(1.0, lt / 4.0)
    cx = W // 2 - 380
    cy = 640 + int((1 - prog) * 120)
    img.paste(CASS, (cx, cy), CASS)
    # short pencil, tip inside the left reel
    reel = (cx + 230, cy + 340)
    d.line([reel[0] - 210, reel[1] + 95, reel[0], reel[1]],
           fill=(255, 215, 106, 255), width=15)
    d.polygon([(reel[0], reel[1]), (reel[0] + 26, reel[1] - 8),
               (reel[0] + 12, reel[1] + 14)], fill=(255, 240, 214, 255))
    # traveller hands raised (sprite, arms implied by glow)
    img.alpha_composite(GLOW_TEAL, (W // 2 - 350, 1300 - 350))
    img.paste(TRAV_SMALL, (W // 2 - 130, 1250), TRAV_SMALL)
    text_glow(img, W // 2, 150, "ONE PENCIL.", font(80), CREAM, GOLD)
    text_glow(img, W // 2, 260, "ONE TURN. ONE REWIND.", font(40), TEAL, TEAL)


def shot4(img, d, lt, gt):
    base, stars = get_base(4)
    img.paste(base, (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    # stars streaming backwards as streaks
    for (x, y, r, ph, col, b) in stars:
        yy = (y + gt * 260) % 1250
        ln = 30 + 60 * ((gt * 2 + ph) % 1)
        d.line([x, yy, x, yy - ln], fill=col + (200,), width=2)
        d.ellipse([x - r, yy - r, x + r, yy + r], fill=col + (255,))
    # spinning chrome rings
    for k, (rr, col) in enumerate([(420, TEAL), (330, MAGENTA), (240, GOLD)]):
        a0 = gt * (0.6 + k * 0.25)
        d.ellipse([W // 2 - rr, 900 - rr * 0.8, W // 2 + rr, 900 + rr * 0.8],
                  outline=col + (200,), width=5)
        ax = W // 2 + rr * math.cos(a0)
        ay = 900 + rr * 0.8 * math.sin(a0)
        d.ellipse([ax - 14, ay - 14, ax + 14, ay + 14], fill=col + (255,))
    # cassette centre, glowing, rewinding
    img.alpha_composite(GLOW_MAG, (W // 2 - 350, 900 - 350))
    img.paste(CASS, (W // 2 - 380, 700), CASS)
    d.polygon([(0, 1450), (W, 1450), (W, H), (0, H)], fill=(14, 5, 30, 255))
    draw_grid(d, gt * 2.2)
    text_glow(img, W // 2, 150, "REWINDING THE SKY", font(66), CREAM, MAGENTA)


def shot5(img, d, lt, gt):
    base, stars = get_base(5)
    img.paste(base, (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    draw_stars(d, stars, gt)
    # chrome orb rising, glowing
    ox, oy = W // 2, 820
    img.alpha_composite(GLOW_GOLD, (ox - 350, oy - 350))
    img.alpha_composite(GLOW_MAG, (ox - 300, oy - 300))
    r = 210 + 12 * math.sin(gt * 1.5)
    orb = ORB.resize((int(r * 2), int(r * 2)))
    img.paste(orb, (int(ox - r), int(oy - r)), orb)
    # sigil ring around orb
    draw_sigil_ring(d, ox, oy, r + 90, gt, color=MAGENTA)
    # floor first, then the traveller standing on it
    d.polygon([(0, 1500), (W, 1500), (W, H), (0, H)], fill=(14, 5, 30, 255))
    draw_grid(d, gt)
    img.paste(TRAV, (W // 2 - 210, 950), TRAV)
    text_glow(img, W // 2, 150, "THE FIRST NOTE RETURNS", font(58), CREAM, GOLD)


def shot6(img, d, lt, gt):
    base, stars = get_base(6)
    img.paste(base, (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    draw_stars(d, stars, gt)
    # sunrise: sun rising with progress
    rise = min(1.0, lt / 6.0)
    sy = 1250 - rise * 260
    img.alpha_composite(GLOW_MAG, (W // 2 - 350, int(sy) - 350))
    img.paste(SUN, (W // 2 - 330, int(sy) - 330), SUN)
    # pyramid + restored constellations (connected star lines)
    draw_pyramid(d, 780, 1450, 260, 460, gt)
    const = [(180, 300), (330, 420), (300, 640), (470, 560), (620, 700), (180, 300)]
    for i in range(len(const) - 1):
        d.line([const[i], const[i + 1]], fill=(255, 215, 106, 220), width=3)
    for (x, y) in const[:-1]:
        d.ellipse([x - 10, y - 10, x + 10, y + 10], fill=(255, 255, 255, 255))
    d.polygon([(0, 1450), (W, 1450), (W, H), (0, H)], fill=(14, 5, 30, 255))
    draw_grid(d, gt)
    # traveller walking toward pyramid, small
    wx = 180 + lt * 26
    img.paste(TRAV_SMALL, (int(wx), 1180), TRAV_SMALL)
    text_glow(img, W // 2, 150, "THE SKY REMEMBERS ITS SONGS", font(52), CREAM, TEAL)


def shot7(img, d, lt, gt):
    base, stars = get_base(7)
    img.paste(base, (0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    draw_stars(d, stars, gt)
    img.alpha_composite(GLOW_MAG, (W // 2 - 350, 1050 - 350))
    img.paste(SUN, (W // 2 - 330, 980), SUN)
    d.polygon([(0, 1330), (W, 1330), (W, H), (0, H)], fill=(16, 6, 34, 255))
    draw_grid(d, gt)
    # Astra returns, centre, holding glowing cassette to chest
    bob = 6 * math.sin(gt * 1.1)
    img.alpha_composite(GLOW_GOLD, (W // 2 - 350, 900 - 350))
    img.paste(TRAV, (W // 2 - 210, 560 + int(bob)), TRAV)
    # small cassette in front of chest
    small = CASS.resize((300, 190))
    img.paste(small, (W // 2 - 150, 1020 + int(bob)), small)
    # one bright star winks above her hood
    tw = 0.5 + 0.5 * math.sin(gt * 3)
    sx, sy = W // 2, 500 + int(bob)
    d.ellipse([sx - 16 - 8 * tw, sy - 16 - 8 * tw, sx + 16 + 8 * tw, sy + 16 + 8 * tw],
              fill=(255, 255, 255, 255))
    text_glow(img, W // 2, 150, "ASTRA", font(120), CREAM, MAGENTA)
    text_glow(img, W // 2, 290, "SHE CAME BACK FOR THE SKY", font(40), TEAL, TEAL)
    text_glow(img, W // 2, 1760, "NEXT TIME · THE CHROME TIDE", font(36), GOLD, GOLD)


SHOTS = [shot0, shot1, shot2, shot3, shot4, shot5, shot6, shot7]


def render_frame(idx):
    t = idx / FPS
    shot_i = min(7, int(t // 7.5))
    lt = t - shot_i * 7.5
    img = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    SHOTS[shot_i](img, None, lt, t)
    scan, vig = overlays()
    img.alpha_composite(scan)
    img.alpha_composite(vig)
    return img.convert("RGB")


def render_segment(seg):
    path = os.path.join(SEGDIR, f"seg{seg:02d}.mp4")
    if os.path.exists(path):
        print(f"seg {seg:02d} exists, skip", flush=True)
        return
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
           "-preset", "medium", path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(seg * SEG * FPS, (seg + 1) * SEG * FPS):
        p.stdin.write(render_frame(f).tobytes())
    p.stdin.close()
    p.wait()
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg seg {seg} failed rc={p.returncode}")
    print(f"seg {seg:02d} done", flush=True)


# ---------- audio ----------
def render_audio():
    sr = 44100
    n = sr * DUR
    t = np.arange(n, dtype=np.float32) / sr
    out = np.zeros((n, 2), dtype=np.float32)
    chords = [
        [130.81, 164.81, 196.00, 246.94, 293.66],  # Cmaj9
        [110.00, 164.81, 196.00, 246.94, 261.63],  # Am9
        [87.31, 130.81, 174.61, 220.00, 261.63],   # Fmaj7
        [98.00, 123.47, 146.83, 174.61, 220.00],   # G9
    ]
    chord_len = 15.0
    for ci, freqs in enumerate(chords):
        s0 = int(ci * chord_len * sr)
        s1 = int(min(DUR, (ci + 1) * chord_len) * sr)
        seg_t = np.arange(s1 - s0, dtype=np.float32) / sr
        env = np.minimum(1.0, seg_t / 2.5) * np.minimum(
            1.0, (chord_len - seg_t) / 3.0 + 0.25)
        env = np.clip(env, 0, 1)
        for j, f in enumerate(freqs):
            det = 1.0 + (0.0015 if j % 2 else -0.0015)
            ph = 2 * np.pi * f * det * seg_t
            sig = np.sin(ph) + 0.35 * np.sin(2 * ph) + 0.12 * np.sin(3 * ph)
            pan = 0.5 + 0.18 * math.sin(j * 1.3)
            out[s0:s1, 0] += sig * env * 0.055 * pan
            out[s0:s1, 1] += sig * env * 0.055 * (1 - pan + 0.35)
        # sub bass on root
        out[s0:s1, 0] += np.sin(2 * np.pi * freqs[0] / 2 * seg_t) * env * 0.06
        out[s0:s1, 1] += np.sin(2 * np.pi * freqs[0] / 2 * seg_t) * env * 0.06
    # shimmer arpeggio: pentatonic plucks every 0.5s
    penta = [523.25, 587.33, 659.25, 783.99, 880.00, 1046.50, 783.99, 659.25]
    for k in range(int(DUR / 0.5)):
        f = penta[k % len(penta)] * (1 if (k // 8) % 2 == 0 else 1.122)
        s0 = int(k * 0.5 * sr)
        ln = min(int(0.9 * sr), n - s0)
        if ln <= 0:
            break
        tt = np.arange(ln, dtype=np.float32) / sr
        sig = (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(2 * np.pi * f * 2 * tt)) \
            * np.exp(-tt * 4.5) * 0.16
        ch = k % 2
        out[s0:s0 + ln, ch] += sig
        out[s0:s0 + ln, 1 - ch] += sig * 0.4
    # gentle fade out
    fade = np.minimum(1.0, (DUR - t) / 3.0)
    out *= fade[:, None]
    peak = np.max(np.abs(out))
    out = (out / peak * 0.89 * 32767).astype(np.int16)
    with wave.open(AUDIO, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(out.tobytes())
    print("audio written", AUDIO, flush=True)


def main():
    os.makedirs(SEGDIR, exist_ok=True)
    if not os.path.exists(AUDIO):
        render_audio()
    for seg in range(DUR // SEG):
        render_segment(seg)
    lst = os.path.join(SEGDIR, "concat.txt")
    with open(lst, "w") as f:
        for seg in range(DUR // SEG):
            f.write(f"file 'seg{seg:02d}.mp4'\n")
    tmp = os.path.join(HERE, "video_nosound.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0",
                    "-i", lst, "-c", "copy", tmp], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-i", AUDIO,
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                    "-shortest", OUT], check=True)
    print("wrote", OUT, os.path.getsize(OUT), "bytes", flush=True)


if __name__ == "__main__":
    main()
