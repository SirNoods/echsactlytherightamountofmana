#!/usr/bin/env python3
"""Draws all the game art. Needs Pillow and numpy.

Everything is drawn at 1280x720 density; the client shows it at half size on a
640x360 layout. Wizard parts use plain greys for anything the player can dye.
"""
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "client" / "assets"
OUT.mkdir(parents=True, exist_ok=True)
INK = (18, 13, 24)
BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 - .47
rnd = random.Random(7)
nrs = np.random.RandomState(7)


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def ramp(*cols):
    return [rgb(c) for c in cols]


DYE = [(g, g, g) for g in (48, 96, 144, 192, 240)]      # recoloured by the client
GOLD = ramp("#5c3414", "#9a5f1e", "#d89a30", "#ffd05a", "#fff2b4")
STEEL = ramp("#343a52", "#58627e", "#8893ac", "#bcc6d8", "#f0f4fa")
WOOD = ramp("#2e1a12", "#4e2e1c", "#74472a", "#9c6a3e", "#c49560")
BLUE = ramp("#16245c", "#24489c", "#3a7ade", "#74bcf8", "#d4f4ff")
RED = ramp("#4c1020", "#8c1f2c", "#cc3a34", "#f27a50", "#ffd0a0")
GREEN = ramp("#123c30", "#1f6a40", "#3da254", "#8ad86c", "#e4ffb8")
PURPLE = ramp("#261444", "#48247c", "#7a42b8", "#b47ce8", "#ecccff")
BONE = ramp("#4a3c4c", "#8a7a80", "#c4b6a8", "#eae0cc", "#fffcf0")
FLAME = ramp("#5c1020", "#a81f24", "#e2432a", "#f58a28", "#ffd04a", "#fffbd8")
ICE = ramp("#0a3a6e", "#0f6fb8", "#1ea4ee", "#7adcff", "#e4faff")
YELLOW = ramp("#5a4200", "#a88400", "#ecc800", "#ffee4a", "#fffcd0")
SILVER = ramp("#2e3036", "#565a62", "#8c9199", "#c4c9cf", "#f8f9fa")
BRONZE = ramp("#341c12", "#603820", "#965c34", "#cc9058", "#f4d0a0")
VOLT = ramp("#1c2470", "#3058d0", "#50a8ff", "#b0f0ff", "#ffffff")
DARK = ramp("#1a1626", "#2a2438", "#40384f", "#5c546e", "#867e98")


class Art:
    """A small canvas whose shapes are shaded, dithered and outlined."""

    def __init__(self, w, h=None):
        self.w, self.h = w, h or w
        self.a = np.zeros((self.h, self.w, 4), np.uint8)
        self.dither = .7
        self.y, self.x = np.mgrid[0:self.h, 0:self.w]

    def mask(self, *shapes):
        im = Image.new("1", (self.w, self.h))
        d = ImageDraw.Draw(im)
        for kind, pts, *extra in shapes:
            if kind == "o":
                cx, cy, rx = pts[:3]
                ry = pts[3] if len(pts) > 3 else rx
                d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=1)
            elif kind == "p":
                d.polygon(pts, fill=1)
            elif kind == "r":
                d.rectangle(pts, fill=1)
            elif kind == "l":
                d.line(pts, fill=1, width=extra[0] if extra else 1, joint="curve")
        return np.array(im)

    def shade(self, m, cols, depth=6, bias=0., dither=None, outline=INK, light=(-.55, -.8)):
        """Fill a mask as if it were a rounded solid lit from the top left."""
        if outline:
            grow = m.copy()
            for ax, by in ((0, 1), (0, -1), (1, 1), (1, -1)):
                grow |= shift(m, by, ax)
            self.a[grow & ~m] = (*outline, 255)
        dist, cur = np.zeros(m.shape), m.copy()
        for _ in range(depth):
            dist += cur
            cur = cur & shift(cur, 1, 0) & shift(cur, -1, 0) & shift(cur, 1, 1) & shift(cur, -1, 1)
        height = np.sqrt(np.clip(1 - (1 - dist / depth) ** 2, 0, 1)) * depth
        gy, gx = np.gradient(height)
        lum = .56 + bias - (gx * -light[0] + gy * -light[1]) * -.42
        self.paint(m, lum, cols, dither)

    def paint(self, m, lum, cols, dither=None):
        dither = self.dither if dither is None else dither
        b = np.tile(BAYER, (self.h // 4 + 1, self.w // 4 + 1))[:self.h, :self.w]
        i = np.clip(np.floor(lum * len(cols) + b * dither), 0, len(cols) - 1).astype(int)
        self.a[m, :3] = np.array(cols, np.uint8)[i][m]
        self.a[m, 3] = 255

    def flat(self, m, col, alpha=255):
        self.a[m] = (*col[:3], alpha)

    def on(self, m):
        return m & (self.a[..., 3] > 0)

    def image(self):
        return Image.fromarray(self.a).copy()

    def save(self, name):
        self.image().save(OUT / f"{name}.png")


def shift(m, by, axis):
    out = np.roll(m, by, axis)
    edge = [slice(None)] * 2
    edge[axis] = 0 if by > 0 else -1
    out[tuple(edge)] = False
    return out


def noise(w, h, cell, octaves=3):
    out, amp = np.zeros((h, w)), 1.
    for o in range(octaves):
        c = max(1, cell >> o)
        g = nrs.rand(h // c + 3, w // c + 3)
        im = Image.fromarray((g * 255).astype(np.uint8)).resize(((w // c + 3) * c, (h // c + 3) * c), Image.BICUBIC)
        out += np.array(im)[:h, :w] / 255 * amp
        amp /= 2
    return (out - out.min()) / (out.max() - out.min())


def star(cx, cy, r, inner=.42, n=5, turn=-90):
    return [(cx + math.cos(math.radians(turn + i * 180 / n)) * r * (inner if i % 2 else 1),
             cy + math.sin(math.radians(turn + i * 180 / n)) * r * (inner if i % 2 else 1)) for i in range(n * 2)]


# ======================= card art (56x56) =======================
def sparkle(a, x, y, col, r=2):
    a.flat(a.mask(("l", [(x - r, y), (x + r, y)]), ("l", [(x, y - r), (x, y + r)])), col)


a = Art(56)
nz = noise(56, 56, 10)
field = np.full((56, 56), -9.)
for i in range(40):
    t = i / 39
    cx, cy, r = 21 + 31 * t, 35 - 32 * t, 17 * (1 - t) ** .75 + 1
    field = np.maximum(field, 1 - np.hypot(a.x - cx, a.y - cy) / r - t * .25)
field += (nz - .5) * .9 * np.clip((a.x - a.y + 24) / 50, .15, 1)
a.paint(field > 0, np.clip(field * 1.15, 0, .99), FLAME, .9)
for x, y in ((46, 24), (34, 50), (50, 14), (8, 14), (28, 6), (42, 34)):
    a.flat(a.mask(("r", (x, y, x + 1, y + 1))), FLAME[4])
a.save("fireball")

a = Art(56)
core = 1 - np.hypot(a.x - 28, a.y - 28) / 13
r2 = random.Random(5)
for k in range(9):
    ang = k * math.tau / 9 + r2.uniform(-.2, .2)
    pts, rad = [(28, 28)], 0
    while rad < 27:
        rad += r2.uniform(4, 7)
        off = r2.uniform(-.32, .32)
        pts.append((28 + math.cos(ang + off) * rad, 28 + math.sin(ang + off) * rad))
    a.flat(a.mask(("l", pts, 5)) & (a.a[..., 3] == 0), VOLT[1])
    a.flat(a.mask(("l", pts, 3)), GOLD[3])
    a.flat(a.mask(("l", pts, 1)), VOLT[4])
a.paint(core > 0, np.clip(core * 1.5 + (noise(56, 56, 6) - .5) * .4, 0, .99), VOLT)
a.save("explosion")

a = Art(56)
outer = [(28, 3), (50, 9), (49, 30), (42, 43), (28, 53), (14, 43), (7, 30), (6, 9)]
inner = [(28, 9), (44, 13), (43, 29), (37, 39), (28, 46), (19, 39), (13, 29), (12, 13)]
a.shade(a.mask(("p", outer)), STEEL, 5)
a.shade(a.mask(("p", inner)), BLUE, 9)
a.shade(a.mask(("p", star(28, 26, 11))), GOLD, 4)
for x, y in ((10, 13), (46, 13), (11, 29), (45, 29), (28, 50)):
    a.flat(a.mask(("r", (x, y, x + 1, y + 1))), STEEL[4])
a.save("shield")

a = Art(56)
halo = 1 - np.hypot(a.x - 28, a.y - 28) / 27
ring = (halo > 0) & (halo < .13)
a.paint(ring, np.where(a.y < 28, .75, .4), GREEN)
a.shade(a.mask(("r", (21, 9, 35, 47)), ("r", (9, 21, 47, 35))), GREEN, 7, .08)
a.shade(a.mask(("r", (25, 14, 31, 42)), ("r", (14, 25, 42, 31))), BONE, 3, .25, outline=None)
for x, y in ((12, 11), (45, 13), (43, 45), (11, 43)):
    sparkle(a, x, y, GREEN[4], 3)
a.save("heal")

a = Art(56)
a.shade(a.mask(("p", [(12, 44), (44, 40), (49, 46), (17, 52)])), BONE, 3)
for k in range(3):
    a.flat(a.on(a.mask(("l", [(16, 46 + k * 2), (47, 42 + k * 2)]))), BONE[1])
a.shade(a.mask(("p", [(9, 8), (41, 4), (46, 39), (13, 45)])), PURPLE, 5)
a.shade(a.mask(("p", [(9, 8), (15, 7), (19, 44), (13, 45)])), PURPLE, 4, -.2, outline=None)
a.shade(a.mask(("p", star(30, 24, 10))), GOLD, 4)
for p in ([(35, 5), (41, 4), (42, 10)], [(45, 33), (46, 39), (40, 40)]):
    a.shade(a.mask(("p", p)), GOLD, 2, outline=None)
a.flat(a.mask(("l", [(18, 11), (37, 9)])) | a.mask(("l", [(22, 40), (42, 37)])), GOLD[2])
a.save("spellbook")

a = Art(56)
a.shade(a.mask(("o", (28, 27, 16))), PURPLE, 15)
band = a.mask(("o", (28, 27, 16))) & (np.abs(a.y - 22 - np.sin(a.x / 5) * 1.5) < 2)
a.flat(band, PURPLE[3])
ell = np.hypot((a.x - 28) + (a.y - 29) * .25, ((a.y - 29) - (a.x - 28) * -.25) * 3.6)
ringm = (ell > 21) & (ell < 26.5) & ~((a.y < 29 - (a.x - 28) * .25) & (np.hypot(a.x - 28, a.y - 27) < 17))
a.shade(ringm, GOLD, 2, .1)
for x, y, r in ((8, 9, 4), (47, 10, 3), (45, 47, 4), (12, 49, 3)):
    a.shade(a.mask(("p", star(x, y, r + 1, .8, 4, 20))), STEEL, 3)
a.save("gravity")

a = Art(96)
a.shade(a.mask(("r", (38, 8, 57, 40)), ("o", (48, 60, 30))), BLUE, 5, .12, light=(.4, .5))
glass = a.mask(("o", (48, 60, 26)), ("r", (42, 14, 53, 38)))
a.flat(glass, (34, 40, 84))
liquid = glass & (a.y > 48 + np.sin(a.x / 6) * 1.6)
a.paint(liquid, .85 - (a.y - 44) / 60 + (noise(96, 96, 12) - .5) * .25, BLUE)
a.flat(liquid & (a.y < 51 + np.sin(a.x / 6) * 1.6), BLUE[4])
for x, y, r in ((38, 70, 3), (56, 62, 2), (60, 74, 4), (47, 78, 2), (45, 58, 2), (66, 60, 2)):
    a.flat(a.mask(("o", (x, y, r))), BLUE[3])
    a.flat(a.mask(("r", (x - 1, y - 1, x, y))), BLUE[4])
a.shade(a.mask(("r", (35, 10, 60, 16))), STEEL, 3)
a.shade(a.mask(("r", (40, 1, 55, 10))), WOOD, 4, .1)
a.flat(a.mask(("l", [(29, 48), (25, 58), (27, 70)], 4)), BLUE[4])
a.flat(a.mask(("r", (44, 20, 46, 34))), BLUE[4])
a.save("potion")

# ======================= small icons =======================
a = Art(14)
m = a.mask(("o", (4, 4, 3)), ("o", (9, 4, 3)), ("p", [(1, 6), (12, 6), (7, 12), (6, 12)]))
a.shade(m, RED, 4)
a.flat(a.mask(("r", (3, 3, 4, 4))), RED[4])
a.save("heart")
for name, col in (("heart_empty", (62, 50, 78)), ("heart_ghost", (255, 255, 255))):
    b = Art(14)
    b.shade(m, [col])
    b.save(name)
a = Art(16)
a.shade(a.mask(("p", [(7, 1), (8, 1), (12, 8), (3, 8)]), ("o", (7.5, 9.5, 4.5))), BLUE, 5)
a.flat(a.mask(("r", (5, 9, 6, 10))), BLUE[4])
a.save("drop")
a = Art(16)
f = 1 - np.hypot((a.x - 7.5) * (1 + (14 - a.y) * .07), (a.y - 10) * np.where(a.y < 10, .62, 1)) / 5.4
a.shade(f > 0, FLAME, 3)
a.paint(f > 0, np.clip(f * 1.2 + .15, 0, .99), FLAME[1:])
a.save("el_fire")
a = Art(16)
for k in range(3):
    c, s = math.cos(k * math.pi / 3), math.sin(k * math.pi / 3)
    a.flat(a.mask(("l", [(7.5 - c * 6, 7.5 - s * 6), (7.5 + c * 6, 7.5 + s * 6)], 2)), ICE[3])
a.flat(a.mask(("o", (7.5, 7.5, 2))), ICE[4])
a.save("el_ice")
a = Art(16)
a.shade(a.mask(("p", [(9, 1), (3, 9), (7, 9), (5, 14), (12, 6), (8, 6), (11, 1)])), YELLOW, 2, .15)
a.save("el_electric")
a = Art(16)
a.shade(a.mask(("p", [(6, 3), (13, 4), (12, 14), (5, 13)])), PURPLE, 2)
a.shade(a.mask(("p", [(2, 2), (9, 1), (10, 12), (3, 13)])), PURPLE, 2, .1)
a.flat(a.mask(("p", [(6, 5), (8, 7), (6, 9), (4, 7)])), GOLD[3])
a.save("cards")
for name in ("sound_on", "sound_off"):
    a = Art(24, 20)
    a.shade(a.mask(("p", [(2, 7), (6, 7), (11, 2), (11, 17), (6, 12), (2, 12)])), BONE, 3)
    if name == "sound_on":
        for r in (4, 8):
            q = np.hypot(a.x - 12, a.y - 9.5)
            a.flat((np.abs(q - r) < .8) & (a.x > 13) & (np.abs(a.y - 9.5) < r * .8), BONE[3])
    else:
        a.flat(a.mask(("l", [(15, 6), (21, 13)], 2), ("l", [(21, 6), (15, 13)], 2)), RED[2])
    a.save(name)
for name in ("flash_on", "flash_off"):
    a = Art(24, 20)
    a.shade(a.mask(("p", [(13, 1), (5, 11), (10, 11), (8, 18), (17, 7), (12, 7), (15, 1)])),
            GOLD if name == "flash_on" else BONE, 3)
    if name == "flash_off":
        a.flat(a.mask(("l", [(3, 3), (20, 17)], 2)), RED[2])
    a.save(name)
a = Art(64, 56)
for x in (16, 46):
    a.shade(a.mask(("r", (x - 2, 44, x + 3, 53))), DARK, 3)
a.shade(a.mask(("o", (31.5, 31, 27, 20)), ) & (a.y > 16), DARK, 12, .12)
a.shade(a.mask(("o", (31.5, 16, 29, 8))), DARK, 3, .2)
pool = a.mask(("o", (31.5, 16, 24, 5)))
a.paint(pool, .35 + noise(64, 56, 8) * .6, BLUE)
for x, y, r in ((22, 14, 3), (38, 17, 2), (31, 11, 3), (44, 14, 2)):
    a.shade(a.mask(("o", (x, y, r))), BLUE, 3, .2, outline=None)
a.save("cauldron")

# ======================= frames =======================
def notch(im, r):
    px = im.load()
    for i in range(r):
        for j in range(r - i):
            for x, y in ((i, j), (im.width - 1 - i, j), (i, im.height - 1 - j), (im.width - 1 - i, im.height - 1 - j)):
                px[x, y] = (0, 0, 0, 0)
    return im


def box(x0, y0, x1, y1):
    return ("r", (x0, y0, x1, y1))


# Attack cards wear their element, everything else its type.
FRAMES = {"fire": RED, "defensive": SILVER, "supporting": GREEN, "curse": PURPLE, "artefact": BRONZE,
          "event": ramp("#0c3438", "#14585c", "#239490", "#6cd8c4", "#dcfff0"), "ice": ICE, "electric": YELLOW}
for kind, cols in FRAMES.items():
    if kind == "ice":      # came later: leave the random numbers for the rest of the art as they were
        dice = nrs.get_state()
    a = Art(168, 244)
    a.flat(a.mask(box(0, 0, 167, 243)), INK)
    a.shade(a.mask(box(2, 2, 165, 241)), GOLD, 4, outline=None, dither=.3)
    a.flat(a.mask(box(6, 6, 161, 237)), INK)
    grain = noise(168, 244, 16)
    a.paint(a.mask(box(7, 7, 160, 236)), .2 + grain * .28, cols)
    a.paint(a.mask(box(8, 8, 159, 49)), .5 - (a.y - 8) / 41 * .22 + (grain - .5) * .12, cols)
    a.flat(a.mask(box(8, 8, 159, 9)), cols[3])
    a.flat(a.mask(box(8, 51, 159, 112)), GOLD[1])
    a.flat(a.mask(box(10, 53, 157, 110)), INK)
    glow = 1 - np.hypot((a.x - 84) / 84, (a.y - 82) / 40)
    rays = .06 * np.sin(np.arctan2(a.y - 82, a.x - 84) * 14)
    a.paint(a.mask(box(11, 54, 156, 109)), np.clip(glow * .62 + rays, 0, .7), cols, 1)
    a.flat(a.mask(box(8, 114, 159, 209)), GOLD[1])
    paper = ramp("#b89c70", "#d8c298", "#ead9b4", "#f4e8cc")
    edge = np.minimum(np.minimum(a.x - 10, 157 - a.x), np.minimum(a.y - 116, 207 - a.y)) / 10
    a.paint(a.mask(box(10, 116, 157, 207)), .3 + np.clip(edge, 0, 1) * .38 + (noise(168, 244, 20) - .5) * .3, paper)
    a.paint(a.mask(box(8, 211, 159, 235)), np.full((244, 168), .14), cols)
    a.flat(a.mask(box(8, 211, 159, 211)), cols[2])
    for x, y in ((8, 8), (159, 8), (8, 235), (159, 235), (8, 82), (159, 82)):
        a.shade(a.mask(("p", [(x, y - 6), (x + 6, y), (x, y + 6), (x - 6, y)])), GOLD, 3)
    notch(a.image(), 5).save(OUT / f"frame_{kind}.png")
nrs.set_state(dice)

a = Art(60, 84)
a.flat(a.mask(box(0, 0, 59, 83)), INK)
a.shade(a.mask(box(1, 1, 58, 82)), GOLD, 3, outline=None)
a.flat(a.mask(box(4, 4, 55, 79)), INK)
a.paint(a.mask(box(5, 5, 54, 78)), .3 + .12 * (((a.x + a.y) % 10 < 1) | ((a.x - a.y) % 10 < 1)), PURPLE, .2)
a.shade(a.mask(("p", [(30, 20), (47, 42), (30, 64), (13, 42)])), GOLD, 3)
a.shade(a.mask(("p", [(30, 27), (41, 42), (30, 57), (19, 42)])), PURPLE, 6)
a.shade(a.mask(("p", star(30, 42, 7))), GOLD, 3, .15)
notch(a.image(), 4).save(OUT / "cardback.png")


def nine(name, cols, face, rivets=False, down=False, alpha=255):
    a = Art(32)
    a.flat(a.mask(box(0, 0, 31, 31)), INK)
    a.flat(a.mask(box(2, 2, 29, 29)), cols[1 if down else 3])
    a.flat(a.mask(box(4, 4, 29, 29)), cols[3 if down else 1])
    a.flat(a.mask(box(4, 4, 27, 27)), face, alpha)
    if not down:
        a.flat(a.mask(box(4, 26, 27, 27)), tuple(int(c * .8) for c in face), alpha)
    if rivets:
        for x in (3, 27):
            for y in (3, 27):
                a.flat(a.mask(box(x, y, x + 1, y + 1)), cols[4])
    notch(a.image(), 3).save(OUT / f"{name}.png")


BTN = ramp("#1c1430", "#30244a", "#4a3a6c", "#7a64a4", "#b8a4dc")
nine("btn", BTN, BTN[2])
nine("btn_hover", BTN[1:] + [BONE[4]], (94, 76, 134))
nine("btn_down", BTN, (44, 33, 68), down=True)
nine("btn_off", ramp("#15121c", "#221e2c", "#2c2636", "#3a3346", "#4a4258"), (44, 38, 54))
nine("btn_gold", GOLD, (206, 150, 52))
nine("btn_gold_hover", GOLD[1:] + [BONE[4]], (240, 184, 72))
nine("btn_mana", ICE, (22, 98, 172))
nine("btn_mana_hover", ICE[1:] + [BONE[4]], (34, 124, 206))
nine("btn_red", RED, (150, 40, 46))
nine("btn_red_hover", RED[1:] + [BONE[4]], (184, 54, 52))
NIGHT = (36, 27, 50)
nine("panel", ramp("#2a2438", "#4a4060", "#6a5f84", "#8a7ea6", "#c0b6d8"), NIGHT, True, alpha=244)
nine("panel_turn", GOLD, (48, 36, 54), True, alpha=244)
nine("panel_target", RED, (54, 28, 48), True, alpha=244)
nine("panel_dead", ramp("#15121c", "#25202e", "#2c2636", "#38323f", "#4a4258"), (26, 21, 34), alpha=244)

# ======================= backdrop (1280x720) =======================
W, H, TABLE = 1280, 720, 436
a = Art(W, H)
grain, blotch = noise(W, H, 8), noise(W, H, 160)
STONE = ramp("#17131f", "#221c2e", "#2e263e", "#3b3250", "#4b4164", "#61557c")
lum = np.full((H, W), .06)
for row in range(TABLE // 30 + 1):
    x = -(row % 2) * 34 - rnd.randint(0, 12)
    while x < W:
        w, tone = rnd.choice((56, 66, 76)), rnd.uniform(-.07, .07)
        m = (slice(row * 30, row * 30 + 27), slice(max(0, x), max(0, x + w - 3)))
        ex = np.minimum(a.x[m] - x, x + w - 4 - a.x[m])
        ey = a.y[m] - row * 30
        v = .47 + tone + (grain[m] - .5) * .28
        v = np.where((ey < 2) | (a.x[m] - x < 2), v + .17, v)
        v = np.where((ey > 24) | (x + w - 4 - a.x[m] < 2), v - .17, v)
        lum[m] = np.where((ex < 2) & ((ey < 2) | (ey > 24)), .06, v)
        x += w
lum += (blotch - .5) * .22 - np.clip((a.y - 300) / 900, 0, .2)
a.paint(np.ones((H, W), bool), lum, STONE)
for _ in range(16):                                               # cracks
    x, y = rnd.randint(0, W), rnd.randint(0, 400)
    pts = [(x, y)]
    for _ in range(4):
        pts.append((pts[-1][0] + rnd.randint(-9, 9), pts[-1][1] + rnd.randint(4, 12)))
    a.flat(a.mask(("l", pts)), STONE[0])

cx, cy = 640, 124                                                 # window
def arch(r, bottom):
    return a.mask(("o", (cx, cy, r)), ("r", (cx - r, cy, cx + r, bottom)))
frame = arch(126, 384)
a.shade(frame, STONE[1:], 10, .05)
ang = np.degrees(np.arctan2(a.y - cy, a.x - cx))
a.flat(frame & (((a.y < cy) & (np.abs((ang + 90) % 20 - 10) < .6)) | ((a.y >= cy) & (a.y % 32 < 2))), STONE[0])
sky = arch(106, 368)
SKY = ramp("#0e1036", "#161a4c", "#222864", "#343a80", "#50509c", "#7a68b4")
a.flat(arch(109, 371), INK)
clouds = noise(W, H, 60, 4)
a.paint(sky, a.y / 400 + np.clip(clouds - .6, 0, 1) * .7, SKY, 1)
for _ in range(110):
    x, y = rnd.randint(536, 744), rnd.randint(20, 290)
    if sky[y, x]:
        a.a[y, x] = rnd.choice(((255, 255, 255, 255), (170, 180, 255, 255), (255, 230, 190, 255)))
moon = a.mask(("o", (692, 82, 25)))
a.shade(moon, ramp("#a89878", "#d8c89c", "#f0e4bc", "#fff8dc"), 12, .2, outline=None)
for x, y, r in ((684, 76, 5), (700, 90, 4), (696, 70, 3), (682, 94, 3)):
    a.flat(a.mask(("o", (x, y, r))), rgb("#d0bf94"))
for base, amp, col in ((292, 26, "#262456"), (326, 16, "#171636")):
    ridge = base + np.sin(a.x / 19 + base) * amp * .5 + np.sin(a.x / 7.3) * amp * .2 + np.sin(a.x / 47) * amp
    a.flat(sky & (a.y > ridge), rgb(col))
for x, h in ((588, 50), (600, 72), (612, 44)):                    # far castle
    a.flat(sky & a.mask(box(x, 322 - h, x + 9, 340), ("p", [(x - 2, 322 - h), (x + 11, 322 - h), (x + 4, 304 - h)])), rgb("#171636"))
    a.flat(a.mask(box(x + 4, 330 - h, x + 5, 333 - h)), GOLD[3])
bars = a.mask(box(637, 14, 643, 370), box(534, 190, 746, 196), ("l", [(534, 124), (746, 124)], 4))
a.shade(bars & sky, DARK, 3)
a.shade(a.mask(box(500, 372, 780, 392)), STONE[1:], 6, .12)

SPINES = [RED, BLUE, GREEN, PURPLE, GOLD, WOOD, DARK]             # bookshelves
for sx in (20, 1020):
    for shelf in range(3):
        base = 130 + shelf * 84
        a.flat(a.mask(box(sx, base - 66, sx + 240, base)), (20, 15, 26))
        x = sx + 8
        while x < sx + 222:
            kind = rnd.random()
            if kind < .74:
                w, h = rnd.randint(9, 17), rnd.randint(38, 58)
                cols = rnd.choice(SPINES)
                a.shade(a.mask(box(x, base - h, x + w, base - 1)), cols[:4], 4, -.12)
                for yy in (base - h + 6, base - 10):
                    a.flat(a.mask(box(x + 1, yy, x + w - 1, yy + 1)), GOLD[2])
                x += w + 2
            elif kind < .9:
                cols = rnd.choice([GREEN, PURPLE, BLUE, RED])
                a.shade(a.mask(("o", (x + 12, base - 13, 11)), box(x + 9, base - 34, x + 15, base - 20)), cols, 7)
                a.shade(a.mask(box(x + 8, base - 39, x + 16, base - 34)), WOOD, 2)
                x += 28
            else:
                x += rnd.randint(8, 22)
        a.shade(a.mask(box(sx - 6, base, sx + 246, base + 9)), WOOD, 4)
    for x in (sx - 8, sx + 240):
        a.shade(a.mask(box(x, 50, x + 9, 326)), WOOD, 4, -.05)
    a.shade(a.mask(box(sx - 12, 44, sx + 253, 55)), WOOD, 4, .05)
for x in (312, 968):                                              # candles
    a.shade(a.mask(box(x - 22, 146, x + 22, 152), box(x - 4, 152, x + 4, 172)), DARK, 3, .1)
    a.shade(a.mask(box(x - 8, 104, x + 8, 145), ("o", (x + 8, 124, 3, 8))), BONE, 7, .05)
    a.flat(a.mask(box(x - 1, 98, x, 104)), INK)

wood = a.y >= TABLE                                               # table
TOP = ramp("#26140c", "#3a2012", "#50301a", "#684224", "#805432", "#a0703f")
v = np.zeros((H, W))
for i, y in enumerate(range(TABLE, H, 48)):
    s = slice(y, min(H, y + 48))
    off, tone = rnd.randint(0, 999), rnd.uniform(-.06, .06)
    yy = a.y[s] - y
    wob = np.sin((a.x[s] + off) / 130) * 5 + np.sin((a.x[s] + off) / 47) * 2
    kx, ky = rnd.randint(100, W - 100), 24
    knot = np.hypot((a.x[s] - kx) / 3, yy - ky)
    rings = np.sin((yy + wob) * .95 + 9 * np.exp(-knot / 6)) * .08
    v[s] = .4 + tone + rings - np.exp(-knot / 2.5) * .25 + (grain[s] - .5) * .1
    v[s] = np.where(yy < 2, v[s] + .14, np.where(yy > 45, .04, v[s]))
a.paint(wood, v - (a.y - TABLE) / 1700, TOP)
a.shade(a.mask(box(0, TABLE - 10, W, TABLE + 3)), WOOD, 5, .1)
a.image().convert("RGB").save(OUT / "backdrop.png")

yy, xx = np.mgrid[0:320, 0:320]
g = np.clip(1 - np.hypot(xx - 160, yy - 160) / 160, 0, 1) ** 2
glow = np.zeros((320, 320, 4), np.uint8)
glow[..., :3] = (255, 170, 80)
glow[..., 3] = np.round(g * 14 + np.tile(BAYER, (80, 80)) * .8).clip(0) / 14 * 130
Image.fromarray(glow).save(OUT / "glow.png")
e = np.clip(np.hypot((a.x - 640) / 640, (a.y - 360) / 360) - .7, 0, .6)
vig = np.full((H, W, 4), 255, np.uint8)
vig[..., 3] = np.round(e / .6 * 12 + np.tile(BAYER, (180, 320))).clip(0, 12) / 12 * 200
Image.fromarray(vig).save(OUT / "vignette.png")

# ======================= wizard parts (64x64 cells) =======================
parts = {}


def part(row, col):
    parts[(row, col)] = p = Art(64)
    p.dither = .3
    return p


# rows: 0 back hair, 1 staff, 2 robe, 3 skin, 4 face, 5 hair, 6 beard, 7 hat, 8 familiar
p = part(3, 0)                                                    # head
p.shade(p.mask(("o", (21, 31, 3, 4)), ("o", (43, 31, 3, 4))), DYE, 3)
p.shade(p.mask(("o", (32, 30, 11, 11))), DYE, 9, .1)
p.shade(p.mask(("o", (32, 34, 2.5, 2.5))), DYE, 3, .15, outline=None)
p.flat(p.mask(box(30, 37, 34, 37)), DYE[0])
p = part(3, 1)                                                    # hands
p.shade(p.mask(("o", (52, 50, 3.4))), DYE, 3, .05)
p.shade(p.mask(("o", (15, 55, 3))), DYE, 3, .05)


def robe(p, cols=DYE):
    p.shade(p.mask(("p", [(23, 41), (41, 41), (47, 52), (50, 63), (14, 63), (17, 52)])), cols, 9)
    p.shade(p.mask(("p", [(24, 42), (17, 44), (11, 55), (19, 58), (26, 50)])), cols, 5)
    p.shade(p.mask(("p", [(40, 42), (46, 43), (53, 47), (51, 54), (38, 51)])), cols, 5)


body = lambda p: p.mask(("p", [(26, 42), (38, 42), (43, 52), (47, 63), (17, 63), (21, 52)]))
for i in range(6):
    p = part(2, i)
    robe(p)
    if i == 0:
        p.shade(p.mask(box(21, 53, 43, 55)), WOOD, 2)
        p.shade(p.mask(box(30, 52, 34, 56)), GOLD, 2)
    elif i == 1:
        for x, y, r in ((27, 47, 3), (37, 53, 3.5), (25, 58, 3.5), (42, 61, 2.5), (33, 61, 2)):
            p.flat(p.on(p.mask(("p", star(x, y, r)))), GOLD[3])
    elif i == 2:
        p.shade(p.mask(box(30, 42, 34, 63)), GOLD, 3, outline=None)
        p.shade(p.mask(box(14, 61, 50, 63)) & (p.a[..., 3] > 0), GOLD, 2, outline=None)
        p.shade(p.mask(("p", [(32, 42), (36, 47), (32, 52), (28, 47)])), RED, 3)
    elif i == 3:
        dark = body(p) & (((p.x - 32) + (p.y % 12 > 5) * 6) // 6 % 2 == 0)
        p.a[dark, :3] = np.clip(p.a[dark, :3].astype(int) - 48, 48, 240)
    elif i == 4:
        p.shade(p.mask(("o", (24, 45, 7, 5)), ("o", (32, 46, 7, 5)), ("o", (40, 45, 7, 5))), BONE, 4)
        for x, y in ((21, 46), (27, 47), (33, 48), (39, 47), (43, 45), (30, 45)):
            p.flat(p.mask(("l", [(x, y), (x + 1, y + 2)])), BONE[1])
    elif i == 5:
        p.shade(p.mask(("p", [(27, 42), (37, 42), (40, 57), (32, 61), (24, 57)])), STEEL, 5)
        p.shade(p.mask(("o", (21, 45, 5, 4)), ("o", (43, 45, 5, 4))), STEEL, 4)
        p.flat(p.mask(("l", [(32, 45), (32, 57)])), STEEL[1])

EYE, WHITE = (30, 20, 36), (255, 250, 240)
def eyes(p, y=30, white=True):
    for x in (27, 36):
        if white:
            p.flat(p.mask(box(x - 1, y - 2, x + 2, y + 1)), WHITE)
        p.flat(p.mask(box(x, y - 2, x + 1, y + 1)), EYE)
        p.flat(p.mask(box(x, y - 2, x, y - 2)), WHITE)
def brows(p, dy):
    p.flat(p.mask(("l", [(25, 25 + max(0, -dy)), (29, 25 + max(0, dy))], 2), ("l", [(39, 25 + max(0, -dy)), (35, 25 + max(0, dy))], 2)), EYE)
eyes(part(4, 0))
brows(parts[4, 0], 0)
eyes(part(4, 1), 31)
brows(parts[4, 1], 3)
p = part(4, 2)
for x in (27, 36):
    p.flat(p.mask(("l", [(x - 2, 31), (x, 28), (x + 1, 28), (x + 3, 31)], 2)), EYE)
    p.flat(p.mask(box(x - 3 if x < 30 else x + 2, 33, x - 2 if x < 30 else x + 4, 34)), (240, 120, 120))
p = part(4, 3)
for x in (27, 37):
    p.shade(p.mask(("o", (x, 30, 4.5))), GOLD, 2, outline=None)
    p.flat(p.mask(("o", (x, 30, 3))), (206, 238, 255))
    p.flat(p.mask(box(x, 29, x + 1, 31)), EYE)
    p.flat(p.mask(box(x - 2, 28, x - 1, 28)), WHITE)
p.flat(p.mask(box(31, 29, 33, 30)), GOLD[2])
p = part(4, 4)
eyes(p)
p.flat(p.mask(("l", [(21, 23), (43, 29)], 2)), EYE)
p.shade(p.mask(("o", (37, 30, 4, 4))), DARK, 3)
p = part(4, 5)
for x in (27, 37):
    p.flat(p.mask(("o", (x, 30, 4, 3))), INK)
    p.flat(p.mask(("o", (x, 30, 2.6, 1.6))), (110, 240, 255))
    p.flat(p.mask(box(x, 30, x, 30)), WHITE)
p = part(4, 7)                                                    # blink
for x in (27, 36):
    p.flat(p.mask(("l", [(x - 1, 31), (x + 2, 31)])), EYE)
brows(p, 0)

# hair: 0 bald, 1 short, 2 long, 3 curls, 4 braids
def cap(p):
    m = p.mask(("o", (32, 27, 12.5, 11))) & (p.y < 25 + np.abs(p.x - 32) * .45)
    p.shade(m, DYE, 6)
def strands(p):
    m = (p.a[..., 3] > 0) & (p.a[..., 0] == p.a[..., 1]) & ((p.x * 2 + p.y) % 7 == 0)
    p.a[m, :3] = np.clip(p.a[m, :3].astype(int) - 48, 48, 240)
cap(part(5, 1))
strands(parts[5, 1])
p = part(0, 2)
p.shade(p.mask(("p", [(19, 24), (45, 24), (49, 50), (43, 55), (21, 55), (15, 50)])), DYE, 7, -.05)
strands(p)
p = part(5, 2)
cap(p)
p.shade(p.mask(("p", [(20, 27), (23, 27), (22, 46), (17, 44)]), ("p", [(44, 27), (41, 27), (42, 46), (47, 44)])), DYE, 3)
strands(p)
p = part(0, 3)
p.shade(p.mask(*[("o", (32 + math.cos(t) * 13, 29 + math.sin(t) * 11, 5)) for t in np.linspace(0, math.tau, 12)]), DYE, 5)
p = part(5, 3)
for x, y in ((21, 24), (43, 24), (25, 19), (39, 19), (32, 17), (19, 31), (45, 31)):
    p.shade(p.mask(("o", (x, y, 4.6))), DYE, 4)
p = part(5, 4)
cap(p)
for x in (19, 45):
    for k in range(4):
        p.shade(p.mask(("o", (x, 33 + k * 5, 3.2, 3.2))), DYE, 3)
    p.shade(p.mask(box(x - 2, 50, x + 2, 52)), GOLD, 2)
    p.shade(p.mask(("p", [(x - 2, 53), (x + 2, 53), (x, 58)])), DYE, 2)

# beard: 0 none, 1 moustache, 2 goatee, 3 full, 4 long, 5 forked
def tache(p):
    p.shade(p.mask(("p", [(32, 35), (26, 36), (22, 39), (27, 40), (32, 38)]), ("p", [(32, 35), (38, 36), (42, 39), (37, 40), (32, 38)])), DYE, 3, .1)
def mouth(p):
    p.flat(p.mask(box(30, 40, 34, 41)), (120, 40, 50))
tache(part(6, 1))
p = part(6, 2)
p.shade(p.mask(("p", [(29, 39), (35, 39), (34, 46), (32, 49), (30, 46)])), DYE, 3)
JAW = [(20, 31), (24, 35), (40, 35), (44, 31), (44, 39), (39, 46), (32, 49), (25, 46), (20, 39)]
for i in (3, 4, 5):
    p = part(6, i)
    if i == 4:
        p.shade(p.mask(("p", JAW), ("p", [(22, 42), (42, 42), (39, 54), (32, 62), (26, 54)])), DYE, 7)
    elif i == 5:
        p.shade(p.mask(("p", JAW)), DYE, 6)
        for x in (27, 37):
            for k in range(3):
                p.shade(p.mask(("o", (x, 47 + k * 4, 3))), DYE, 3)
            p.shade(p.mask(box(x - 2, 57, x + 2, 59)), GOLD, 2)
    else:
        p.shade(p.mask(("p", JAW)), DYE, 6)
    strands(p)
    tache(p)
    mouth(p)

# hats: 0 pointy, 1 floppy, 2 wide, 3 hood, 4 crown, 5 mushroom, 6 top hat, 7 none
def brim(p, rx, ry=4, y=22):
    p.shade(p.mask(("o", (32, y, rx, ry))), DYE, 4, .05)
def band(p, pts, cols=GOLD):
    p.shade(p.mask(("p", pts)), cols, 2, outline=None)
p = part(7, 0)
brim(p, 17)
p.shade(p.mask(("p", [(21, 21), (43, 21), (37, 9), (33, 1), (27, 10)])), DYE, 7)
band(p, [(21, 18), (43, 18), (43, 21), (21, 21)])
p.flat(p.mask(("p", star(33, 13, 3.4))), GOLD[3])
p = part(7, 1)
brim(p, 18)
p.shade(p.mask(("p", [(21, 21), (43, 21), (41, 11), (47, 8), (54, 13), (57, 11), (51, 3), (39, 2), (28, 7)])), DYE, 6)
band(p, [(21, 18), (43, 18), (43, 21), (21, 21)], WOOD)
p.shade(p.mask(("o", (56, 14, 3))), GOLD, 3)
p = part(7, 2)
brim(p, 25, 5)
p.shade(p.mask(("p", [(20, 21), (44, 21), (40, 9), (35, 5), (25, 8)])), DYE, 7)
band(p, [(20, 17), (44, 17), (44, 21), (20, 21)], RED)
p.shade(p.mask(("p", [(41, 18), (46, 4), (50, 3), (47, 14)])), BONE, 3)
p = part(7, 3)
hood = p.mask(("o", (32, 27, 17, 18)), ("p", [(24, 14), (38, 11), (30, 4)]), ("p", [(16, 30), (48, 30), (45, 46), (19, 46)]))
p.shade(hood & ~p.mask(("o", (32, 32, 11.5, 12))), DYE, 6)
hole = p.mask(("o", (32, 32, 11.5, 12)))
p.a[hole] = 0
rim = hole & ~p.mask(("o", (32, 33, 10.5, 11.5))) & (p.y < 34)
p.flat(rim, INK)
p = part(7, 4)
p.shade(p.mask(("p", [(20, 22), (44, 22), (47, 9), (39, 15), (32, 6), (25, 15), (17, 9)])), GOLD, 5)
for x, c in ((25, RED), (32, BLUE), (39, GREEN)):
    p.shade(p.mask(("o", (x, 18, 1.6))), c, 2)
p = part(7, 5)
p.shade(p.mask(("o", (32, 20, 21, 17))) & (p.y < 24), DYE, 10)
p.shade(p.mask(("o", (32, 23, 17, 3))), BONE, 2, -.1)
for x, y, r in ((22, 14, 3.5), (34, 8, 3), (43, 15, 4), (31, 17, 2.5), (15, 20, 2)):
    p.shade(p.mask(("o", (x, y, r))), BONE, 3, .1, outline=None)
p = part(7, 6)
brim(p, 17, 3)
p.shade(p.mask(("p", [(22, 21), (42, 21), (44, 2), (20, 2)])), DYE, 8)
band(p, [(22, 16), (42, 16), (42, 20), (22, 20)])

# staffs: 0 none, 1 orb, 2 crystal, 3 crook, 4 moon, 5 broom
def shaft(p, top=20):
    p.shade(p.mask(("l", [(53, top), (52, 63)], 3)), WOOD, 2, .05)
p = part(1, 1)
shaft(p)
p.shade(p.mask(("p", [(48, 21), (58, 21), (55, 27), (51, 27)])), GOLD, 3)
p.shade(p.mask(("o", (53, 15, 6))), BLUE, 6, .08)
p = part(1, 2)
shaft(p)
p.shade(p.mask(("p", [(53, 4), (58, 13), (53, 24), (48, 13)])), PURPLE, 4, .1)
p.flat(p.mask(("l", [(53, 6), (51, 13), (53, 21)])), PURPLE[4])
p = part(1, 3)
shaft(p, 14)
p.shade(p.mask(("l", [(53, 16), (54, 9), (58, 7), (60, 11), (57, 14)], 3)), WOOD, 2, .05)
p.shade(p.mask(("p", [(50, 20), (46, 16), (45, 21)])), GREEN, 3)
p = part(1, 4)
shaft(p)
crescent = p.mask(("o", (53, 13, 8))) & ~p.mask(("o", (56, 10, 6.5)))
p.shade(crescent, GOLD, 4, .1)
p.flat(p.mask(("p", star(57, 10, 3))), WHITE)
p = part(1, 5)
shaft(p, 24)
p.shade(p.mask(("p", [(51, 25), (55, 25), (60, 6), (55, 3), (51, 4), (46, 7)])), GOLD[:4], 5)
for x in (49, 52, 55, 58):
    p.flat(p.mask(("l", [(x, 6), (53, 23)])), GOLD[0])
p.shade(p.mask(box(50, 21, 56, 23)), RED, 2)

# familiars: 0 none, 1 frog, 2 cat, 3 owl, 4 slime, 5 lizard
p = part(8, 1)
p.shade(p.mask(("o", (6, 60, 4, 3)), ("o", (17, 60, 4, 3))), GREEN, 3)
p.shade(p.mask(("o", (11.5, 56, 8, 6)), ("o", (7, 50, 3)), ("o", (16, 50, 3))), GREEN, 5, .1)
for x in (7, 16):
    p.flat(p.mask(("o", (x, 50, 1.6))), GOLD[3])
    p.flat(p.mask(box(x, 49, x, 51)), INK)
p.flat(p.mask(("l", [(7, 56), (11, 58), (16, 56)])), GREEN[0])
p = part(8, 2)
p.shade(p.mask(("l", [(3, 61), (2, 54), (4, 51)], 3)), DARK, 2, .1)
p.shade(p.mask(("o", (11, 58, 6, 6))), DARK, 5, .05)
p.shade(p.mask(("o", (12, 49, 6, 5)), ("p", [(6, 48), (7, 41), (11, 45)]), ("p", [(18, 48), (17, 41), (13, 45)])), DARK, 5, .1)
for x in (9, 14):
    p.flat(p.mask(box(x, 48, x + 1, 50)), (190, 255, 110))
    p.flat(p.mask(box(x + 1, 48, x + 1, 50)), INK)
p.flat(p.mask(box(12, 51, 12, 51)), (255, 150, 160))
p = part(8, 3)
p.shade(p.mask(("o", (11, 53, 7.5, 9)), ("p", [(4, 47), (4, 40), (10, 45)]), ("p", [(18, 47), (18, 40), (12, 45)])), WOOD, 6, .1)
p.shade(p.mask(("o", (11, 57, 4, 5))), BONE, 4, outline=None)
for x in (8, 14):
    p.flat(p.mask(("o", (x, 49, 2.8))), GOLD[4])
    p.flat(p.mask(box(x, 48, x + 1, 49)), INK)
p.flat(p.mask(("p", [(10, 51), (12, 51), (11, 54)])), GOLD[2])
p = part(8, 4)
p.shade(p.mask(("o", (11, 57, 9, 8))) & (p.y < 63), ramp("#0c4a4c", "#168484", "#2cc4ae", "#8cf4d0", "#f0fff4"), 8, .08)
for x in (8, 14):
    p.flat(p.mask(box(x, 54, x + 1, 57)), INK)
p.flat(p.mask(("l", [(10, 59), (13, 59)])), INK)
p.flat(p.mask(box(6, 51, 8, 52)), WHITE)
p = part(8, 5)
LIZARD = ramp("#143c2c", "#1f7a3c", "#4cb848", "#a4e45c", "#f0ffb0")
p.shade(p.mask(("l", [(12, 60), (5, 61), (2, 57), (4, 53), (7, 55)], 3)), LIZARD, 2, .05)       # curled tail
p.shade(p.mask(("p", [(7, 61), (9, 53), (13, 46), (18, 46), (18, 54), (16, 61)])), LIZARD, 5, .08)
p.flat(p.mask(("p", [(15, 52), (18, 50), (17, 58), (14, 60)])), LIZARD[4])                       # pale belly
p.shade(p.mask(("p", [(10, 46), (11, 41), (15, 39), (22, 43), (23, 46), (17, 49), (12, 49)])), LIZARD, 5, .1)
for x, y in ((9, 43), (8, 48), (6, 53)):                                                         # crest
    p.shade(p.mask(("p", [(x + 3, y - 2), (x - 1, y), (x + 2, y + 3)])), RED[1:], 2, .1)
p.shade(p.mask(("l", [(15, 54), (20, 55), (21, 53)], 2)), LIZARD, 2, .1)
p.shade(p.mask(("l", [(12, 61), (18, 61)], 3)), LIZARD, 2)
p.flat(p.mask(("o", (15, 43, 1.7))), GOLD[4])
p.flat(p.mask(box(15, 42, 15, 44)), INK)
p.flat(p.mask(("l", [(17, 47), (22, 46)])), LIZARD[0])

sheet = Image.new("RGBA", (64 * 8, 64 * 9))
for (row, col), p in parts.items():
    sheet.paste(p.image(), (col * 64, row * 64))
sheet.save(OUT / "wizard_parts.png")

# ======================= the rest of the deck (56x56, saved by card id) =======================
ICE = ramp("#1c3a70", "#3470b8", "#62acec", "#a8e0ff", "#f4feff")
TEAL = FRAMES["event"]
SKIN = ramp("#5c2c24", "#9a5440", "#d08a64", "#f0b88c", "#ffe0bc")
NIGHTS = ramp("#0c0a1c", "#1a1638", "#2c2660", "#463c90", "#7468c4")


def line(a, pts, cols, w=3, bias=0.):
    a.shade(a.mask(("l", pts, w)), cols, max(1, w // 2), bias)


def dot(a, x, y, r, cols, bias=0.):
    a.shade(a.mask(("o", (x, y, r))), cols, max(2, int(r)), bias)


def ball(a, x, y, r, cols):
    g = 1 - np.hypot(a.x - x, a.y - y) / r
    a.paint(g > 0, np.clip(g * 1.3, 0, .99), cols)


def flame(a, x, y, w, h, cols=FLAME):
    """A tongue of fire standing on (x, y)."""
    t = np.clip((y - a.y) / h, 0, 1)
    sway = np.sin(t * 5 + x) * w * .22 * t
    f = 1 - np.abs(a.x - x - sway) / (w * np.clip(1 - t, 0, 1) ** .7 + .01)
    m = (f > 0) & (a.y <= y) & (a.y > y - h)
    a.paint(m, np.clip(f * .75 + (1 - t) * .3, 0, .99), cols)


def flake(a, x, y, r, w=3):
    arms = []
    for k in range(6):
        c, s = math.cos(k * math.pi / 3 + math.pi / 6), math.sin(k * math.pi / 3 + math.pi / 6)
        arms.append(("l", [(x, y), (x + c * r, y + s * r)], w))
        for side in (-1, 1):
            b = k * math.pi / 3 + math.pi / 6 + side * .8
            arms.append(("l", [(x + c * r * .55, y + s * r * .55),
                               (x + c * r * .55 + math.cos(b) * r * .4, y + s * r * .55 + math.sin(b) * r * .4)], max(1, w - 1)))
    a.shade(a.mask(*arms), ICE, 2, .22)


def zap(a, pts, w=6):
    a.shade(a.mask(("l", pts, w)), GOLD, 2, .2)
    a.flat(a.mask(("l", pts, max(1, w - 4))), VOLT[4])


BOLT = [(31, 1), (12, 31), (25, 31), (18, 54), (45, 22), (31, 22), (41, 1)]


def boltshape(a, dx=0, dy=0, k=1.):
    a.shade(a.mask(("p", [(28 + (x - 28) * k + dx, 28 + (y - 28) * k + dy) for x, y in BOLT])), GOLD, 4, .15)


def skull(a, x, y, k, eye, cols=BONE):
    a.shade(a.mask(("o", (x, y, 15 * k, 14 * k)), ("r", (x - 9 * k, y + 8 * k, x + 9 * k, y + 17 * k))), cols, int(9 * k))
    for s in (-1, 1):
        a.flat(a.mask(("o", (x + s * 6.5 * k, y + 2 * k, 4.6 * k))), INK)
        ball(a, x + s * 6.5 * k, y + 2 * k, 3.6 * k, eye)
    a.flat(a.mask(("p", [(x, y + 6 * k), (x + 2 * k, y + 9 * k), (x - 2 * k, y + 9 * k)])), INK)
    for s in (-4, 0, 4):
        a.flat(a.mask(("l", [(x + s * k, y + 13 * k), (x + s * k, y + 17 * k)])), INK)


def hand(a, cols, x=0, y=0, up=True):
    """An open hand, reaching up or down."""
    f = [((14, 30), (9, 17)), ((20, 26), (17, 8)), ((28, 25), (28, 5)), ((36, 26), (39, 8))]
    shapes = [("l", [p, q], 7) for p, q in f] + [("o", (*q, 3)) for _, q in f]
    shapes += [("l", [(38, 38), (48, 26)], 7), ("o", (48, 26, 3)), ("o", (27, 36, 13, 12)), ("r", (19, 42, 35, 54))]
    m = a.mask(*shapes)
    if not up:
        m = m[::-1]
    a.shade(shift(shift(m, x, 1) if x else m, y, 0) if y else (shift(m, x, 1) if x else m), cols, 4)


def flask(a, x, y, r, cols):
    a.shade(a.mask(("o", (x, y, r)), ("r", (x - 4, y - r - 9, x + 4, y))), STEEL, 4, .1)
    m = a.mask(("o", (x, y, r - 3)))
    a.flat(m, NIGHTS[1])
    a.paint(m & (a.y > y - 3), .85 - (a.y - y + 4) / (2.2 * r), cols)
    a.shade(a.mask(("r", (x - 5, y - r - 13, x + 5, y - r - 8))), WOOD, 3, .1)
    a.flat(a.mask(("l", [(x - r + 5, y - 2), (x - r + 7, y - 7)], 2)), STEEL[4])


def card(a, x, y, face, tilt=0):
    p = [(x, y), (x + 18, y - tilt), (x + 18 + tilt, y + 25 - tilt), (x + tilt, y + 25)]
    a.shade(a.mask(("p", p)), GOLD, 2)
    cx, cy = x + 9 + tilt / 2, y + 12.5 - tilt / 2
    a.shade(a.mask(("p", [(cx + (px - cx) * .78, cy + (py - cy) * .82) for px, py in p])), face, 5, outline=None)
    a.shade(a.mask(("p", star(cx, cy, 5))), GOLD, 2, .2)


def turnarrow(a, x, y, r, start, sweep, cols, w=5):
    pts = [(x + math.cos(math.radians(start + sweep * i / 20)) * r, y + math.sin(math.radians(start + sweep * i / 20)) * r)
           for i in range(21)]
    e = math.radians(start + sweep)
    d = 1 if sweep > 0 else -1
    tip = (pts[-1][0] - math.sin(e) * 8 * d, pts[-1][1] + math.cos(e) * 8 * d)
    head = [tip] + [(x + math.cos(e) * (r + k), y + math.sin(e) * (r + k)) for k in (8, -8)]
    a.shade(a.mask(("l", pts, w), ("p", head)), cols, 3, .1)


def cloud(a, y, cols):
    a.shade(a.mask(("o", (17, y, 11, 9)), ("o", (30, y - 5, 13, 11)), ("o", (42, y + 1, 10, 8)),
                   ("r", (14, y, 44, y + 8))), cols, 7)


def art(name):
    def run(draw):
        a = Art(56)
        draw(a)
        a.save(name)
    return run


# --- fire
@art("arrow")
def _(a):
    line(a, [(8, 48), (40, 16)], WOOD, 4, .1)
    for k in (0, 5):
        line(a, [(8 + k, 48 - k), (4 + k, 41 - k)], RED, 3)
        line(a, [(8 + k, 48 - k), (15 + k, 52 - k)], RED, 3)
    ball(a, 41, 16, 14, FLAME)
    flame(a, 36, 22, 9, 21)
    a.shade(a.mask(("p", [(52, 4), (47, 20), (43, 14), (36, 9)])), STEEL, 4, .15)


@art("meteor")
def _(a):
    for x, y, r in ((17, 38, 11), (39, 25, 8), (38, 48, 6)):
        for k in range(14):
            ball(a, x + k * 1.6, y - k * 2, r * (1.25 - k * .075), FLAME)
        dot(a, x, y, r - 2, ramp("#2a1a1c", "#4e3230", "#7c5448", "#b08064", "#e0b890"))
        a.flat(a.mask(("o", (x + 1, y + 2, r * .22))), INK)


@art("armageddon")
def _(a):
    dot(a, 28, 36, 18, BLUE)
    a.shade(a.on(a.mask(("o", (22, 32, 7, 5)), ("o", (35, 42, 6, 5)))), GREEN, 4, outline=None)
    line(a, [(28, 18), (24, 27), (31, 33), (25, 41), (30, 53)], FLAME, 4, .25)
    for x, w, h in ((12, 6, 18), (28, 8, 24), (44, 6, 18)):
        flame(a, x, 24, w, h)
    ball(a, 28, 17, 7, FLAME)


@art("implosion")
def _(a):
    ang = np.arctan2(a.y - 28, a.x - 28)
    dist = np.hypot(a.x - 28, a.y - 28)
    swirl = np.sin(ang * 3 + dist * .42)
    a.paint((dist < 27) & (swirl > -.1), np.clip(1 - dist / 30, 0, .99), FLAME)
    a.paint((dist < 25) & (swirl <= -.1), np.clip(1 - dist / 30, 0, .99), PURPLE)
    a.flat(a.mask(("o", (28, 28, 7))), INK)
    dot(a, 28, 28, 4, BLUE, .2)


# --- ice
@art("icebolt")
def _(a):
    a.shade(a.mask(("p", [(50, 4), (44, 24), (30, 36), (20, 26), (32, 12)])), ICE, 8)
    a.shade(a.mask(("p", [(20, 26), (30, 36), (6, 50)])), ICE, 5, -.05)
    a.flat(a.mask(("l", [(47, 8), (27, 30), (12, 45)])), ICE[4])
    for x, y in ((12, 28), (32, 46), (46, 38)):
        sparkle(a, x, y, ICE[4], 3)


@art("blizzard")
def _(a):
    cloud(a, 17, STEEL)
    for x, y, r in ((14, 38, 8), (32, 43, 10), (47, 34, 6)):
        flake(a, x, y, r, 2)


@art("boomerang")
def _(a):
    a.shade(a.mask(("p", [(8, 10), (16, 6), (46, 28), (48, 34), (18, 51), (10, 46), (30, 31)])), ICE, 6, .05)
    a.flat(a.mask(("l", [(16, 10), (41, 29)])), ICE[4])
    for r in (0, 5):
        a.flat(a.mask(("l", [(44 + r, 10), (50 + r / 2, 18), (52, 26)])), ICE[3])
    sparkle(a, 12, 28, ICE[4], 3)


@art("vampiric")
def _(a):
    a.shade(a.mask(("p", [(28, 12), (34, 20), (52, 10), (54, 30), (44, 27), (38, 36), (28, 42), (18, 36), (12, 27), (2, 30),
                         (4, 10), (22, 20)])), NIGHTS, 7, .1)
    dot(a, 28, 22, 9, NIGHTS, .15)
    for s in (-1, 1):
        a.shade(a.mask(("p", [(28 + s * 8, 16), (28 + s * 7, 7), (28 + s * 2, 14)])), NIGHTS, 3, .1)
        a.flat(a.mask(("o", (28 + s * 4, 21, 1.6))), FLAME[4])
        a.flat(a.mask(("p", [(28 + s * 4, 27), (28 + s * 1, 27), (28 + s * 3, 32)])), BONE[4])
    a.shade(a.mask(("p", [(28, 40), (33, 48), (23, 48)]), ("o", (28, 49, 5))), RED, 4, .1)


@art("freeze")
def _(a):
    a.shade(a.mask(("p", [(9, 14), (28, 5), (47, 14), (47, 42), (28, 52), (9, 42)])), ICE, 5, -.1)
    a.paint(a.mask(("p", [(11, 16), (28, 24), (28, 49), (11, 40)])), .34 + noise(56, 56, 8) * .2, ICE)
    a.paint(a.mask(("p", [(28, 7), (45, 15), (28, 23), (11, 15)])), np.full((56, 56), .8), ICE)
    dot(a, 28, 32, 8, SKIN)
    a.shade(a.mask(("p", [(18, 28), (38, 28), (28, 11)])), PURPLE, 4)
    for x in (25, 31):
        a.flat(a.mask(("r", (x, 31, x + 1, 33))), INK)
    a.flat(a.mask(("l", [(14, 20), (14, 32)], 2), ("l", [(42, 24), (42, 38)], 2)), ICE[4])


@art("grasp")
def _(a):
    hand(a, ICE)
    for x, y in ((9, 15), (17, 6), (28, 3), (39, 6), (49, 24)):
        a.shade(a.mask(("p", [(x - 3, y + 2), (x + 3, y + 2), (x, y - 5)])), ICE, 2, .3)
    flake(a, 27, 37, 8, 2)


# --- electricity
@art("lightning")
def _(a):
    boltshape(a)
    for pts in ([(8, 12), (13, 18), (9, 23)], [(48, 34), (44, 39), (49, 45)]):
        a.flat(a.mask(("l", pts, 2)), VOLT[3])


@art("flash")
def _(a):
    d = np.hypot(a.x - 28, a.y - 28)
    ray = np.cos(np.arctan2(a.y - 28, a.x - 28) * 10)
    a.paint((d < 27) & (ray > d / 27 - .3), np.clip(1.15 - d / 27, 0, .99), GOLD)
    a.shade(a.mask(("p", [(8, 28), (18, 19), (28, 16), (38, 19), (48, 28), (38, 37), (28, 40), (18, 37)])), BONE, 5, .15)
    dot(a, 28, 28, 8, VOLT)
    line(a, [(10, 44), (46, 12)], RED, 4)


@art("arc")
def _(a):
    for x, y in ((9, 42), (47, 42), (28, 10)):
        dot(a, x, y, 6, STEEL)
    zap(a, [(28, 10), (18, 17), (22, 25), (10, 31), (9, 42)], 5)
    zap(a, [(28, 10), (38, 18), (33, 26), (46, 31), (47, 42)], 5)


@art("paralyse")
def _(a):
    hand(a, SKIN)
    zap(a, [(6, 8), (22, 24), (17, 32), (36, 36), (31, 44), (50, 52)], 5)
    for x, y in ((46, 10), (8, 40)):
        sparkle(a, x, y, VOLT[3], 4)


# --- defence
@art("mirror")
def _(a):
    a.shade(a.mask(("o", (26, 28, 20, 24))), GOLD, 4)
    m = a.mask(("o", (26, 28, 15, 19)))
    a.paint(m, .75 - (a.x + a.y - 20) / 90 + .22 * ((a.x + a.y) % 26 < 6), ICE, .3)
    a.shade(a.mask(("p", [(56, 4), (43, 7), (47, 11), (32, 26), (37, 31), (51, 15), (54, 19)])), RED, 3, .1)


@art("bunny")
def _(a):
    for s in (-1, 1):
        a.shade(a.mask(("o", (28 + s * 7, 14, 5, 12))), ICE, 4, .1)
        a.flat(a.mask(("o", (28 + s * 7, 15, 2, 8))), PURPLE[3])
    a.shade(a.mask(("o", (28, 43, 16, 10))), ICE, 8, .05)
    a.shade(a.mask(("o", (28, 31, 13, 11))), ICE, 8, .15)
    for s in (-1, 1):
        a.flat(a.mask(("o", (28 + s * 5, 30, 2, 2.6))), INK)
        a.flat(a.mask(("r", (28 + s * 5, 28, 28 + s * 5, 28))), BONE[4])
        a.flat(a.mask(("l", [(28 + s * 8, 35), (28 + s * 16, 33)])), ICE[1])
    a.flat(a.mask(("p", [(26, 34), (30, 34), (28, 36)])), RED[3])
    for x, y in ((7, 24), (49, 22), (50, 48)):
        sparkle(a, x, y, ICE[4], 3)


@art("wish")
def _(a):
    skull(a, 28, 34, 1.05, FLAME)
    a.shade(a.mask(("p", star(28, 11, 11))), GOLD, 4, .15)
    for x, y in ((9, 16), (47, 16), (6, 40), (50, 40)):
        sparkle(a, x, y, GOLD[3], 3)


@art("capture")
def _(a):
    hand(a, BLUE, 0, -9, up=False)
    card(a, 17, 28, RED, 3)
    a.shade(a.mask(("l", [(20, 27), (19, 36)], 6), ("l", [(28, 27), (28, 38)], 6)), BLUE, 3)
    for x, y in ((8, 34), (48, 40)):
        sparkle(a, x, y, BLUE[4], 3)


@art("annihilate")
def _(a):
    card(a, 17, 15, PURPLE, 2)
    d = np.hypot(a.x - 28, a.y - 28)
    a.flat((a.x - a.y > 6 + 4 * np.sin(a.y * .9)) & (d < 40), INK, 0)
    ball(a, 38, 19, 13, FLAME)
    for k in range(7):
        t = k * 51
        line(a, [(38 + math.cos(math.radians(t)) * 9, 19 + math.sin(math.radians(t)) * 9),
                 (38 + math.cos(math.radians(t)) * 16, 19 + math.sin(math.radians(t)) * 16)], FLAME, 3, .2)


# --- support
@art("greatheal")
def _(a):
    d = np.hypot(a.x - 28, a.y - 28)
    ray = np.cos(np.arctan2(a.y - 28, a.x - 28) * 8)
    a.paint((d < 27) & (ray > .1), np.clip(1 - d / 30, 0, .99), GREEN)
    heart = [("o", (19, 21, 10)), ("o", (37, 21, 10)), ("p", [(10, 26), (46, 26), (28, 48)])]
    a.shade(a.mask(*heart), GREEN, 9, .12)
    a.shade(a.mask(("r", (25, 17, 31, 37)), ("r", (18, 24, 38, 30))), BONE, 3, .25)


@art("exchange")
def _(a):
    card(a, 6, 19, RED, -1)
    card(a, 31, 11, BLUE, 1)
    turnarrow(a, 28, 28, 23, 200, 75, GREEN, 4)
    turnarrow(a, 28, 28, 23, 20, 75, GREEN, 4)


@art("hand")
def _(a):
    card(a, 4, 6, RED, 2)
    card(a, 32, 6, BLUE, -2)
    hand(a, SKIN, 0, 4)
    a.shade(a.mask(("r", (15, 49, 39, 55))), GREEN, 3)


@art("field")
def _(a):
    d = np.hypot(a.x - 28, (a.y - 30))
    a.shade(a.mask(("p", [(28, 18), (39, 50), (17, 50)])), PURPLE, 6)
    dot(a, 28, 24, 6, SKIN)
    a.shade(a.mask(("p", [(20, 22), (36, 22), (29, 8)])), PURPLE, 3)
    shell = (d < 26) & (a.y < 52)
    hexes = (np.abs(np.sin(a.x * .36) + np.sin(a.x * .18 + a.y * .31) + np.sin(a.x * .18 - a.y * .31)) < .16)
    a.flat(shell & hexes & (d > 13), GREEN[3], 210)
    a.paint((np.abs(d - 25) < 1.8) & (a.y < 52), .9 - a.y / 90, GREEN)
    a.flat(a.mask(("l", [(11, 20), (15, 14), (20, 10)], 2)), GREEN[4])


@art("elixir")
def _(a):
    flask(a, 24, 36, 17, PURPLE)
    for x, y, r in ((20, 38, 2), (28, 42, 3), (25, 35, 1.5)):
        dot(a, x, y, r, PURPLE, .25)
    line(a, [(47, 8), (47, 22)], GOLD, 4, .15)
    line(a, [(40, 15), (54, 15)], GOLD, 4, .15)


@art("shift")
def _(a):
    a.shade(a.mask(("o", (28, 28, 17, 25))), GREEN, 4)
    m = a.mask(("o", (28, 28, 13, 21)))
    a.paint(m, .1 + noise(56, 56, 14) * .55, NIGHTS)
    for x, y in ((24, 17), (33, 25), (22, 33), (30, 41), (35, 14)):
        sparkle(a, x, y, BONE[4], 1)
    card(a, 34, 27, GREEN, 3)
    for x, y in ((6, 12), (8, 44)):
        sparkle(a, x, y, GREEN[4], 3)


# --- curses
@art("rules")
def _(a):
    a.shade(a.mask(("r", (12, 8, 44, 48))), BONE, 5, .05)
    for y in (8, 48):
        a.shade(a.mask(("r", (8, y - 4, 48, y + 3))), BONE, 3, -.12)
    for k, w in enumerate((22, 18, 24)):
        a.flat(a.mask(("r", (17, 16 + k * 6, 17 + w, 17 + k * 6))), BONE[0])
    skull(a, 36, 39, .62, PURPLE[1:])


@art("elder")
def _(a):
    a.shade(a.mask(("p", [(12, 26), (44, 26), (40, 44), (28, 55), (16, 44)])), BONE, 8, .1)
    dot(a, 28, 24, 11, SKIN)
    a.shade(a.mask(("p", [(13, 19), (43, 19), (34, 3), (24, 6)])), PURPLE, 6)
    a.shade(a.mask(("p", [(19, 30), (37, 30), (33, 36), (28, 34), (23, 36)])), BONE, 3, .2, outline=None)
    for s in (-1, 1):
        line(a, [(28 + s * 3, 22), (28 + s * 8, 20)], BONE, 2, .2)
        a.flat(a.mask(("r", (28 + s * 5 - 1, 25, 28 + s * 5, 26))), INK)


@art("younger")
def _(a):
    a.shade(a.mask(("o", (28, 50, 14, 8))), PURPLE, 5)
    dot(a, 28, 30, 15, SKIN, .1)
    for s in (-1, 1):
        a.flat(a.mask(("o", (28 + s * 6, 30, 2.6, 3.4))), INK)
        a.flat(a.mask(("r", (28 + s * 6, 28, 28 + s * 6 + 1, 29))), BONE[4])
    dot(a, 28, 39, 4, BLUE, .15)
    a.shade(a.mask(("p", [(16, 19), (40, 19), (35, 4)])), PURPLE, 5)
    dot(a, 35, 5, 3, GOLD)


@art("vigour")
def _(a):
    a.shade(a.mask(("p", [(28, 5), (40, 27), (16, 27)]), ("o", (28, 33, 15))), BLUE, 10, -.05)
    skull(a, 28, 33, .72, RED)


def calendar(a, dots):
    a.shade(a.mask(("r", (8, 10, 48, 50))), BONE, 5, .05)
    a.shade(a.mask(("r", (8, 10, 48, 20))), PURPLE, 4)
    for x in (17, 39):
        line(a, [(x, 5), (x, 14)], STEEL, 4)
    for x, y in dots:
        dot(a, x, y, 5, PURPLE)


@art("even")
def _(a):
    calendar(a, ((18, 28), (38, 28), (18, 42), (38, 42)))


@art("odd")
def _(a):
    calendar(a, ((17, 27), (28, 35), (39, 43)))


# --- artefacts
@art("tiara")
def _(a):
    a.shade(a.mask(("p", [(5, 42), (4, 18), (15, 30), (20, 12), (28, 26), (36, 12), (41, 30), (52, 18), (51, 42)])), GOLD, 5)
    a.shade(a.mask(("r", (5, 40, 51, 47))), GOLD, 3, -.1)
    dot(a, 28, 34, 6, RED, .1)
    for x, y in ((4, 17), (20, 11), (36, 11), (52, 17)):
        dot(a, x, y, 3, RED, .1)


@art("boots")
def _(a):
    for dx in (18, 0):
        a.shade(a.mask(("p", [(8 + dx, 12), (22 + dx, 12), (22 + dx, 34), (35 + dx, 40), (36 + dx, 48), (8 + dx, 48)])), WOOD, 6, .12)
        a.shade(a.mask(("r", (6 + dx, 8, 24 + dx, 15))), BONE, 4, .1)
        a.shade(a.mask(("r", (7 + dx, 46, 36 + dx, 51))), DARK, 2)
        for y in (22, 28):
            a.flat(a.mask(("l", [(14 + dx, y), (21 + dx, y + 1)])), GOLD[3])


@art("cloak")
def _(a):
    a.shade(a.mask(("p", [(20, 8), (36, 8), (49, 50), (40, 46), (34, 52), (28, 47), (22, 52), (16, 46), (7, 50)])), BLUE, 7)
    a.flat(a.mask(("p", [(28, 14), (32, 45), (24, 45)])), NIGHTS[1])
    for k in range(14, 46, 7):
        w = 6 + k * .3
        a.flat(a.on(a.mask(("l", [(28 - w, k + 4), (28 + w, k + 4)]))), STEEL[3])
    a.shade(a.mask(("o", (28, 10, 10, 6))), STEEL, 4)
    dot(a, 28, 14, 3, GOLD, .1)


@art("wildfire")
def _(a):
    for x, w, h in ((14, 9, 30), (42, 9, 30), (28, 14, 46)):
        flame(a, x, 44, w, h)
    a.shade(a.mask(("p", [(10, 40), (46, 40), (38, 52), (18, 52)])), GOLD, 5)


@art("dragonglass")
def _(a):
    a.shade(a.mask(("p", [(30, 2), (40, 14), (34, 36), (22, 36), (20, 14)])), ICE, 7, -.05)
    a.flat(a.mask(("p", [(30, 4), (30, 35), (24, 35), (22, 15)])), ICE[3], 160)
    a.shade(a.mask(("p", [(12, 34), (28, 38), (44, 34), (41, 41), (15, 41)])), GOLD, 3)
    a.shade(a.mask(("r", (25, 41, 31, 51))), WOOD, 3, .1)
    dot(a, 28, 52, 3, GOLD)


@art("tesla")
def _(a):
    a.shade(a.mask(("p", [(16, 53), (40, 53), (36, 46), (20, 46)])), WOOD, 3, .1)
    a.shade(a.mask(("r", (24, 22, 32, 47))), GOLD, 4)
    for y in range(26, 46, 4):
        a.flat(a.mask(("l", [(22, y), (34, y + 1)], 2)), RED[2])
    a.shade(a.mask(("o", (28, 18, 13, 6))), STEEL, 5)
    for pts in ([(16, 16), (9, 10), (12, 6), (4, 2)], [(40, 16), (47, 11), (44, 6), (53, 3)], [(41, 20), (48, 26), (45, 31), (53, 37)]):
        a.flat(a.mask(("l", pts, 3)), VOLT[2])
        a.flat(a.mask(("l", pts, 1)), VOLT[4])


@art("cap")
def _(a):
    a.shade(a.mask(("p", [(14, 42), (22, 18), (38, 5), (46, 12), (38, 16), (42, 42)])), BLUE, 9)
    a.shade(a.mask(("o", (28, 44, 25, 7))), BLUE, 4, -.05)
    a.shade(a.mask(("p", [(15, 36), (41, 36), (42, 42), (14, 42)])), GOLD, 3)
    for x, y, r in ((28, 27, 5), (36, 19, 3)):
        a.shade(a.mask(("p", star(x, y, r))), GOLD, 2, .2)


@art("armor")
def _(a):
    a.shade(a.mask(("p", [(16, 9), (22, 15), (34, 15), (40, 9), (44, 26), (39, 38), (42, 52), (14, 52), (17, 38), (12, 26)])),
            STEEL, 8)
    for x in (10, 46):
        a.shade(a.mask(("o", (x, 15, 8, 9))), STEEL, 6, .05)
        a.shade(a.mask(("o", (x, 22, 8, 2))), GOLD, 2)
    a.shade(a.mask(("r", (16, 38, 40, 42))), GOLD, 2)
    a.flat(a.mask(("l", [(28, 18), (28, 44)], 2), ("l", [(28, 24), (35, 18)], 2), ("l", [(28, 32), (21, 26)], 2),
                  ("l", [(28, 40), (35, 34)], 2)), PURPLE[3])


@art("scroll")
def _(a):
    a.shade(a.mask(("p", [(10, 12), (44, 8), (47, 44), (13, 48)])), BONE, 5, .05)
    for p, q in (((7, 12), (46, 7)), ((10, 49), (50, 44))):
        line(a, [p, q], WOOD, 7, .1)
        dot(a, *p, 4, GOLD)
        dot(a, *q, 4, GOLD)
    flame(a, 19, 35, 6, 17)
    flake(a, 29, 28, 6, 2)
    a.shade(a.mask(("p", [(41, 18), (35, 28), (39, 28), (37, 36), (44, 25), (40, 25)])), GOLD, 2, .1)


@art("glove")
def _(a):
    hand(a, PURPLE)
    a.shade(a.mask(("r", (15, 45, 39, 54))), GOLD, 3)
    turnarrow(a, 27, 34, 7, -60, 290, GOLD, 3)


@art("scry")
def _(a):
    a.shade(a.mask(("r", (25, 40, 31, 54))), GOLD, 3)
    a.shade(a.mask(("o", (28, 23, 20))), GOLD, 4)
    ball_ = a.mask(("o", (28, 23, 15)))
    a.paint(ball_, .15 + noise(56, 56, 12) * .5, NIGHTS)
    a.shade(a.mask(("p", [(16, 23), (28, 16), (40, 23), (28, 30)])), BONE, 3, .15)
    dot(a, 28, 23, 4, PURPLE)


# --- events
@art("archmage")
def _(a):
    a.shade(a.mask(("p", [(28, 22), (48, 54), (8, 54)])), TEAL, 9)
    a.shade(a.mask(("p", [(18, 28), (38, 28), (28, 52)])), BONE, 5, .15)
    dot(a, 28, 26, 8, SKIN)
    a.shade(a.mask(("p", [(14, 23), (42, 23), (31, 2)])), TEAL, 6, .08)
    a.shade(a.mask(("p", star(29, 15, 5))), GOLD, 2, .15)
    for x in (24, 31):
        a.flat(a.mask(("r", (x, 26, x + 1, 27))), VOLT[3])
    line(a, [(49, 18), (47, 54)], WOOD, 3, .1)
    dot(a, 49, 13, 5, BLUE, .1)


@art("notenough")
def _(a):
    flask(a, 28, 34, 18, BLUE)
    a.flat(a.mask(("o", (28, 34, 15))) & (a.y < 45), NIGHTS[1])
    a.flat(a.mask(("l", [(20, 20), (26, 28), (22, 33), (30, 40)], 2)), STEEL[4])
    for x, y in ((46, 50), (51, 44)):
        dot(a, x, y, 2.5, BLUE, .2)


def storm(a):
    cloud(a, 18, DARK)


@art("firestorm")
def _(a):
    storm(a)
    for x, y in ((13, 52), (28, 55), (43, 51)):
        flame(a, x, y, 7, 24)


@art("icestorm")
def _(a):
    storm(a)
    for x, y, h in ((12, 29, 18), (23, 30, 24), (34, 30, 16), (44, 29, 22)):
        a.shade(a.mask(("p", [(x - 4, y), (x + 4, y), (x, y + h)])), ICE, 3, .1)


@art("voltstorm")
def _(a):
    storm(a)
    boltshape(a, -9, 13, .5)
    boltshape(a, 12, 13, .5)


@art("focus")
def _(a):
    for r, c in ((26, 1), (21, 2), (16, 3)):
        a.flat(np.abs(np.hypot(a.x - 28, a.y - 28) - r) < 1.1, BLUE[c])
    a.shade(a.mask(("p", [(28, 9), (39, 29), (17, 29)]), ("o", (28, 33, 12))), BLUE, 8, .05)
    a.shade(a.mask(("o", (24, 33, 5)), ("o", (32, 33, 5)), ("p", [(20, 36), (36, 36), (28, 44)])), RED, 4, .1)


@art("blessing")
def _(a):
    for x in (12, 28, 44):
        m = np.abs(a.x - (28 + (x - 28) * (a.y + 14) / 60)) < 2 + a.y / 14
        a.paint(m, .85 - a.y / 90, GOLD)
    a.shade(a.mask(("o", (20, 28, 9)), ("o", (36, 28, 9)), ("p", [(12, 32), (44, 32), (28, 50)])), RED, 8, .1)
    a.shade(a.mask(("o", (28, 10, 14, 5))) & ~a.mask(("o", (28, 10, 9, 2))), GOLD, 2, .15)
    a.flat(a.mask(("o", (17, 25, 2.5))), RED[4])


@art("warp")
def _(a):
    d = np.hypot(a.x - 28, a.y - 28)
    s = np.sin(np.arctan2(a.y - 28, a.x - 28) * 2 - d * .33)
    a.paint((d < 27) & (s > .1), np.clip(1.05 - d / 27, 0, .99), TEAL)
    a.paint((d < 24) & (s < -.45), np.clip(.8 - d / 34, 0, .99), PURPLE)
    zap(a, [(6, 10), (19, 20), (16, 27), (28, 28), (39, 29), (37, 37), (50, 46)], 5)


@art("transmute")
def _(a):
    a.shade(a.mask(("o", (13, 15, 6)), ("o", (22, 15, 6)), ("p", [(7, 18), (28, 18), (17.5, 30)])), RED, 5, .1)
    flask(a, 39, 42, 11, BLUE)
    turnarrow(a, 28, 28, 22, 275, 62, GOLD, 4)
    turnarrow(a, 28, 28, 22, 95, 62, GOLD, 4)


# Small icons for costs that ask for a kind of card.
a = Art(16)
skull(a, 7.5, 6, .46, PURPLE[2:])
a.save("el_curse")
a = Art(16)
a.shade(a.mask(("r", (6, 2, 9, 13)), ("r", (2, 6, 13, 9))), GREEN, 2, .15)
a.save("el_supporting")
a = Art(16)
a.shade(a.mask(("p", [(7.5, 1), (13, 3), (12, 10), (7.5, 14), (3, 10), (2, 3)])), SILVER, 3, .15)
a.save("el_defensive")

# ======================= the round table (1280x720, over the backdrop) =======================
a = Art(1280, 720)
OAK = ramp("#1c100c", "#2c1a12", "#40281a", "#573822", "#6f4a2c", "#8a6038")
IRON = ramp("#14141c", "#24262f", "#3a3e4a", "#565c6a", "#808898")
FLOOR = ramp("#120d18", "#1c1424", "#281c30", "#36263e")
grain = noise(1280, 720, 48, 4)
plank = ((a.x // 80 + (a.y // 60) * 3) % 5) * .05
seam = (a.x % 80 < 2) | ((a.y + (a.x // 80) * 37) % 120 < 2)
a.paint(a.y >= 250, np.where(seam, .05, .3 + plank + (grain - .5) * .3), FLOOR)
a.flat((a.y >= 246) & (a.y < 254), INK)


def oval(k):
    return (np.abs((a.x - 640) / (598 * k)) ** 2.5 + np.abs((a.y - 402) / (344 * k)) ** 2.5) ** .4


edge = oval(1)
under = (np.abs((a.x - 640) / 606) ** 2.5 + np.abs((a.y - 418) / 352) ** 2.5) ** .4 < 1.03
a.flat(under & (edge >= 1), INK)
top = edge < .9
# Boards of uneven width, each with its own tone, grain and butt joints.
cuts = [0, 92, 158, 236, 300, 384, 452, 536, 602, 720]
board = np.searchsorted(cuts, np.arange(720), side="right") - 1
tone = np.array([.02, -.05, .05, -.02, .04, -.06, .03, -.03, .01, 0])[board][:, None]
fibre = Image.fromarray((nrs.rand(720, 1280 // 40 + 2) * 255).astype(np.uint8)).resize((1280, 720), Image.BICUBIC)
fibre = np.array(fibre) / 255 - .5
wave = np.sin((a.y + np.array([0, 40, 11, 70, 23, 55, 8, 61, 30, 0])[board][:, None]) * .55
              + (noise(1280, 720, 160, 2) - .5) * 16) * .05
light = np.clip(1 - np.hypot((a.x - 640) / 660, (a.y - 270) / 400), 0, 1)
a.paint(top, .2 + light * .42 + tone + fibre * .16 + wave, OAK, .5)
gap = np.isin(a.y, cuts) | np.isin(a.y - 1, cuts)
a.flat(top & gap, OAK[0])
a.flat(top & np.isin(a.y - 2, cuts), OAK[3])
for k, y0 in enumerate(cuts[:-1]):
    for x in ((330, 905), (610, 1090), (210, 760), (480, 1010), (270, 850), (560, 1130), (380, 940), (690, 200), (450, 830))[k]:
        a.flat(top & (np.abs(a.x - x) < 1.5) & (a.y > y0) & (a.y < cuts[k + 1]), OAK[0])
        for nx in (x - 12, x + 12):
            for ny in (y0 + 14, cuts[k + 1] - 12):
                if edge[min(ny, 719), nx] < .87:
                    dot(a, nx, ny, 3, IRON, .1)
for x, y, rx in ((262, 268, 15), (1010, 418, 18), (450, 494, 13), (890, 120, 11), (700, 566, 16)):      # knots
    d = np.hypot((a.x - x) / rx, (a.y - y) / (rx * .55))
    a.paint((d < 1) & top, .12 + np.abs(np.sin(d * 9)) * .3, OAK, .3)
for x, y, dx, dy in ((300, 420, 60, 14), (330, 436, 34, -12), (930, 330, 50, 20), (820, 480, 70, -10), (560, 420, 26, 16)):
    m = a.mask(("l", [(x, y), (x + dx, y + dy)]))                      # knife marks
    a.flat(m, OAK[0])
    a.flat(shift(m, 1, 0), OAK[4])
# An iron hoop with studs holds the top together, over a thick wooden lip.
a.paint((edge < 1) & (edge >= .96), .5 - (edge - .96) * 7 + fibre * .2, OAK, .5)
a.flat((edge < .963) & (edge >= .957), INK)
a.paint((edge < .957) & (edge >= .905), .62 - np.abs(edge - .926) * 9 + (grain - .5) * .35, IRON, .6)
a.flat((edge < .905) & (edge >= .898), INK)
for k in range(44):
    t = k * math.tau / 44 + .07
    c, sn = math.cos(t), math.sin(t)
    r = .931 / (abs(c) ** 2.5 + abs(sn) ** 2.5) ** .4
    dot(a, 640 + 598 * r * c, 402 + 344 * r * sn, 5, IRON, .22)
# A summoning circle burnt into the wood.
ring = np.hypot(a.x - 640, (a.y - 296) * 1.45)
burn = lambda m: (a.flat(m & top, OAK[0]), a.flat(shift(m, 1, 0) & ~m & top, OAK[4]))
for r, w in ((190, 2.6), (160, 1.8)):
    burn(np.abs(ring - r) < w)
RUNES = [((0, -6, 0, 6), (0, -6, 4, -2), (0, -1, 4, 3)), ((-3, 6, -3, -6), (3, 6, 3, -6), (-3, -2, 3, 2)),
         ((0, 6, 0, -6), (0, -2, -4, -6), (0, -2, 4, -6)), ((-3, -6, 3, 0), (3, 0, -3, 6)),
         ((-2, 6, -2, -6), (-2, -6, 3, -3), (3, -3, -2, 0), (-2, 0, 3, 6)), ((-4, -5, 4, 5), (4, -5, -4, 5))]
for k in range(20):
    t = k * math.tau / 20
    x, y = 640 + math.cos(t) * 175, 296 + math.sin(t) * 175 / 1.45
    burn(a.mask(*[("l", [(x + p[0], y + p[1]), (x + p[2], y + p[3])], 2) for p in RUNES[k % 6]]))
a.save("table")

for k, (lean, tall) in enumerate(((0, 22), (3, 20), (-3, 19), (1, 17))):
    a = Art(18, 26)
    top = 25 - tall
    a.shade(a.mask(("p", [(8 + lean, top), (12 + lean, top + 5), (13, 21), (9, 24), (4, 21), (4 + lean, top + 6)])), BLUE, 4, .1)
    a.flat(a.mask(("l", [(8 + lean, top + 2), (8, 21)])), BLUE[4])
    a.save(f"crystal_{k}")
a = Art(30, 46)
a.shade(a.mask(("p", [(14, 1), (24, 12), (25, 38), (15, 44), (4, 38), (5, 12)])), PURPLE, 7, .1)
a.flat(a.mask(("l", [(13, 4), (12, 41)], 2)), PURPLE[4])
a.save("crystal_big")

a = Art(28, 40)
a.flat(a.mask(box(0, 0, 27, 39)), INK)
a.shade(a.mask(box(1, 1, 26, 38)), GOLD, 2, outline=None)
a.paint(a.mask(box(3, 3, 24, 36)), np.full((40, 28), .32), PURPLE)
a.shade(a.mask(("p", [(14, 9), (21, 20), (14, 31), (7, 20)])), GOLD, 2)
a.shade(a.mask(("p", [(14, 14), (18, 20), (14, 26), (10, 20)])), PURPLE, 3)
notch(a.image(), 2).save(OUT / "cardback_small.png")

# The app icon is the wizard's hat, enlarged.
hat = Image.open(OUT / "cap.png").convert("RGBA")
hat = hat.crop(hat.getbbox())
k = 240 // max(hat.size)
hat = hat.resize((hat.width * k, hat.height * k), Image.NEAREST)
icon = Image.new("RGBA", (256, 256))
icon.paste(hat, ((256 - hat.width) // 2, (256 - hat.height) // 2))
icon.save(OUT.parent / "icon.png")

# The lizard that stands in for "Echs" in the title.
a = Art(58, 34)
a.shade(a.mask(("l", [(20, 22), (13, 25), (6, 23), (3, 17), (5, 11), (10, 9), (13, 12), (11, 15)], 3)), LIZARD, 2, .1)
for leg in ([(21, 22), (17, 26), (20, 30)], [(38, 22), (43, 26), (41, 30)]):       # the far legs
    a.shade(a.mask(("l", leg, 3), ("l", [leg[2], (leg[2][0] + 4, 31)], 2)), LIZARD, 2, -.25)
a.shade(a.mask(("o", (29, 20, 12, 6)), ("p", [(14, 24), (22, 15), (26, 25)]), ("p", [(33, 15), (41, 9), (47, 14), (39, 25)]),
               ("o", (46, 10, 7, 6)), ("o", (51, 12, 5, 3.5))), LIZARD, 6, -.08)
for leg in ([(25, 23), (23, 27), (26, 30)], [(35, 23), (33, 27), (36, 30)]):
    a.shade(a.mask(("l", leg, 3), ("l", [leg[2], (leg[2][0] + 4, 31)], 2)), LIZARD, 2, .15)
for x, y in ((22, 17), (27, 15), (32, 15), (37, 13)):                            # spots on its back
    a.flat(a.mask(box(x, y, x + 1, y + 1)), LIZARD[4])
a.flat(a.mask(("l", [(48, 14), (55, 13)])), LIZARD[0])
a.flat(a.mask(("o", (46, 8, 4))), LIZARD[0])
a.flat(a.mask(("o", (46, 8, 3))), GOLD[4])
a.flat(a.mask(box(47, 6, 48, 9)), INK)
a.save("echse")

# The title as a picture for the README, outlined so it reads on light and dark pages.
font = ImageFont.truetype(OUT / "jersey15.ttf", 26)
im = Image.new("1", (300, 28))
d = ImageDraw.Draw(im)
d.fontmode = "1"
d.text((2, 2), "actlytherightamountofmana", fill=1, font=font)
im = im.crop((0, 0, im.getbbox()[2] + 2, 28))
text = np.array(im.resize((im.width * 3, im.height * 3), Image.NEAREST))
text = np.pad(text, ((34, 12), (a.w * 3 + 4, 12)))
drop = shift(shift(text, 6, 0), 6, 1)
edge = text | drop
for axis in (0, 1):
    edge = edge | shift(edge, 3, axis) | shift(edge, -3, axis)
logo = np.zeros((*text.shape, 4), np.uint8)
for m, col in ((edge, INK), (drop, rgb("#7a2230")), (text, rgb("#ffd84a"))):
    logo[m] = (*col, 255)
logo = Image.fromarray(logo)
lizard = a.image().resize((a.w * 3, a.h * 3), Image.NEAREST)
logo.alpha_composite(lizard, (0, 34 + 10 * 6 - lizard.height + 3))
logo.crop(logo.getbbox()).save(OUT.parent.parent / ".github" / "logo.png")
