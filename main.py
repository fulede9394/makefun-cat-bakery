#!/usr/bin/env python3
"""The Night Baker -- a cat secretly running a Christmas bakery.

Pure standard library.  The picture is painted back-to-front onto a raw
RGB buffer with a small set of shape stamps (discs, ellipses, polygons,
thick strokes, rounded slabs), then encoded as a 1024x1024 PNG.
No lettering anywhere in the scene.
"""

import math
import os
import struct
import zlib

W = H = 1024


# ---------------------------------------------------------------- canvas
class Sketch:
    """A flat RGB framebuffer with painterly stamp operations."""

    def __init__(self, width, height):
        self.w, self.h = width, height
        self.px = bytearray(width * height * 3)

    def _blend(self, x, y, rgb, alpha):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha >= 255:
                self.px[i], self.px[i + 1], self.px[i + 2] = rgb
            else:
                a = alpha / 255.0
                b = 1.0 - a
                self.px[i] = int(self.px[i] * b + rgb[0] * a)
                self.px[i + 1] = int(self.px[i + 1] * b + rgb[1] * a)
                self.px[i + 2] = int(self.px[i + 2] * b + rgb[2] * a)

    def slab(self, x0, y0, x1, y1, rgb, alpha=255):
        """Filled axis-aligned rectangle (clipped)."""
        x0, x1 = max(0, int(x0)), min(self.w, int(x1))
        y0, y1 = max(0, int(y0)), min(self.h, int(y1))
        if alpha >= 255:
            row = bytes(rgb) * max(0, x1 - x0)
            for y in range(y0, y1):
                i = (y * self.w + x0) * 3
                self.px[i:i + len(row)] = row
        else:
            for y in range(y0, y1):
                for x in range(x0, x1):
                    self._blend(x, y, rgb, alpha)

    def gradient(self, y0, y1, top, bottom, x0=0, x1=None):
        x1 = self.w if x1 is None else x1
        span = max(1, y1 - y0)
        for y in range(max(0, y0), min(self.h, y1)):
            t = (y - y0) / span
            rgb = tuple(int(top[c] + (bottom[c] - top[c]) * t) for c in range(3))
            self.slab(x0, y, x1, y + 1, rgb)

    def ellipse(self, cx, cy, rx, ry, rgb, alpha=255):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry if ry else 0
            if abs(t) > 1:
                continue
            half = rx * math.sqrt(1 - t * t)
            if alpha >= 255:
                self.slab(cx - half, y, cx + half + 1, y + 1, rgb)
            else:
                for x in range(int(cx - half), int(cx + half) + 1):
                    self._blend(x, y, rgb, alpha)

    def disc(self, cx, cy, r, rgb, alpha=255):
        self.ellipse(cx, cy, r, r, rgb, alpha)

    def ring(self, cx, cy, r_out, r_in, rgb, alpha=255):
        for y in range(int(cy - r_out), int(cy + r_out) + 1):
            dy = y - cy
            if abs(dy) > r_out:
                continue
            xo = r_out * math.sqrt(1 - (dy / r_out) ** 2)
            if abs(dy) < r_in:
                xi = r_in * math.sqrt(1 - (dy / r_in) ** 2)
                self.slab(cx - xo, y, cx - xi, y + 1, rgb, alpha)
                self.slab(cx + xi, y, cx + xo + 1, y + 1, rgb, alpha)
            else:
                self.slab(cx - xo, y, cx + xo + 1, y + 1, rgb, alpha)

    def polygon(self, pts, rgb, alpha=255):
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for a, b in zip(nodes[::2], nodes[1::2]):
                self.slab(a, y, b + 1, y + 1, rgb, alpha)

    def stroke(self, pts, width, rgb, alpha=255):
        """Thick polyline: stamps discs along every segment."""
        r = width / 2.0
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            steps = max(2, int(math.hypot(x2 - x1, y2 - y1)))
            for s in range(steps + 1):
                t = s / steps
                self.disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, rgb, alpha)

    def rounded(self, x0, y0, x1, y1, rad, rgb, alpha=255):
        self.slab(x0 + rad, y0, x1 - rad, y1, rgb, alpha)
        self.slab(x0, y0 + rad, x1, y1 - rad, rgb, alpha)
        for cx, cy in ((x0 + rad, y0 + rad), (x1 - rad, y0 + rad),
                       (x0 + rad, y1 - rad), (x1 - rad, y1 - rad)):
            self.disc(cx, cy, rad, rgb, alpha)

    def glow(self, cx, cy, radius, rgb, strength=90):
        """Soft radial light: concentric translucent discs, widest first."""
        steps = 14
        for s in range(steps, 0, -1):
            r = radius * s / steps
            self.disc(cx, cy, r, rgb, int(strength * (1 - s / steps) ** 1.5) + 4)

    def save_png(self, path):
        raw = bytearray()
        stride = self.w * 3
        for y in range(self.h):
            raw.append(0)
            raw += self.px[y * stride:(y + 1) * stride]

        def chunk(kind, data):
            body = kind + data
            return (struct.pack(">I", len(data)) + body
                    + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
               + chunk(b"IEND", b""))
        with open(path, "wb") as fh:
            fh.write(png)
        return len(png)


# ---------------------------------------------------------------- palette
INK = (43, 30, 38)
WALL_TOP, WALL_BOT = (38, 74, 82), (24, 48, 58)
WOOD_D, WOOD, WOOD_L = (96, 58, 38), (140, 88, 54), (178, 120, 74)
CREAM, FLOUR = (255, 243, 220), (252, 248, 238)
RED, RED_D = (196, 48, 52), (150, 34, 42)
GREEN, GREEN_D = (46, 112, 66), (30, 82, 50)
GOLD = (244, 183, 64)
CAT, CAT_D, CAT_L = (238, 150, 74), (205, 108, 48), (252, 196, 138)
PINK = (248, 168, 178)


def bulb_string(s, x0, x1, y_top, sag, count, phase=0):
    """One sagging strand of Christmas lights."""
    pts = []
    for i in range(61):
        t = i / 60
        pts.append((x0 + (x1 - x0) * t, y_top + sag * 4 * t * (1 - t)))
    s.stroke(pts, 4, (26, 40, 36))
    colours = [(255, 92, 92), (255, 196, 72), (110, 220, 140),
               (110, 190, 255), (255, 140, 200)]
    for i in range(count):
        t = (i + 0.5) / count
        x = x0 + (x1 - x0) * t
        y = y_top + sag * 4 * t * (1 - t)
        c = colours[(i + phase) % len(colours)]
        s.glow(x, y + 16, 34, c, 70)
        s.slab(x - 4, y, x + 4, y + 9, (40, 40, 44))
        s.ellipse(x, y + 19, 9, 12, c)
        s.ellipse(x - 3, y + 15, 3, 4, (255, 255, 240))


def garland(s, x0, x1, y_top, sag, baubles=True):
    """Pine swag with berries and baubles."""
    for i in range(41):
        t = i / 40
        x = x0 + (x1 - x0) * t
        y = y_top + sag * 4 * t * (1 - t)
        s.disc(x, y, 17, GREEN_D)
        s.disc(x - 5, y - 6, 12, GREEN)
    for i in range(9):
        t = (i + 0.5) / 9
        x = x0 + (x1 - x0) * t
        y = y_top + sag * 4 * t * (1 - t)
        if baubles:
            s.disc(x, y + 12, 10, RED if i % 2 else GOLD)
            s.disc(x - 3, y + 8, 3, (255, 240, 210))
        s.disc(x + 14, y - 8, 5, RED)
        s.disc(x + 22, y - 2, 5, RED)


def wreath(s, cx, cy, r):
    s.ring(cx, cy, r, r * 0.58, GREEN_D)
    for a in range(0, 360, 18):
        rad = math.radians(a)
        x, y = cx + math.cos(rad) * r * 0.8, cy + math.sin(rad) * r * 0.8
        s.disc(x, y, r * 0.22, GREEN)
    for a in range(15, 360, 45):
        rad = math.radians(a)
        x, y = cx + math.cos(rad) * r * 0.8, cy + math.sin(rad) * r * 0.8
        s.disc(x, y, 8, RED if a % 90 else GOLD)
    # bow at the bottom
    bx, by = cx, cy + r * 0.92
    s.polygon([(bx, by), (bx - 34, by - 18), (bx - 30, by + 20)], RED)
    s.polygon([(bx, by), (bx + 34, by - 18), (bx + 30, by + 20)], RED)
    s.disc(bx, by, 10, RED_D)


def window(s):
    """Left window: moon, snow, sleeping rooftops -- nobody about."""
    x0, y0, x1, y1 = 64, 150, 338, 486
    s.rounded(x0 - 14, y0 - 14, x1 + 14, y1 + 14, 18, WOOD_D)
    s.gradient(y0, y1, (18, 30, 74), (52, 74, 128), x0, x1)
    s.glow(268, 228, 86, (240, 240, 200), 60)
    s.disc(268, 228, 40, (248, 244, 214))
    s.disc(252, 216, 34, (30, 44, 92))          # crescent bite
    for sx, sy in ((110, 200), (160, 250), (120, 320), (300, 330), (200, 190)):
        s.disc(sx, sy, 3, (255, 255, 240))
    # rooftops, all windows dark
    s.polygon([(x0, y1), (x0, 408), (150, 368), (232, 408), (232, y1)], (24, 34, 66))
    s.polygon([(210, y1), (210, 430), (282, 392), (x1, 430), (x1, y1)], (18, 28, 58))
    s.slab(x0, 402, 232, 412, FLOUR)
    s.polygon([(210, 430), (282, 392), (x1, 430), (x1, 440), (282, 404), (210, 440)], FLOUR)
    # falling snow
    for i in range(70):
        x = x0 + 12 + (i * 67) % (x1 - x0 - 24)
        y = y0 + 14 + (i * 113) % (y1 - y0 - 90)
        s.disc(x, y, 2 + (i % 3), (240, 246, 255), 210)
    # frame cross + sill with snow
    s.slab(194, y0, 208, y1, WOOD_D)
    s.slab(x0, 308, x1, 322, WOOD_D)
    s.rounded(x0 - 22, y1 + 8, x1 + 22, y1 + 34, 10, WOOD)
    s.ellipse(200, y1 + 10, 170, 13, FLOUR)


def oven(s):
    """Brick oven on the right, glowing, tray of bakes inside."""
    x0, y0, x1, y1 = 706, 292, 976, 742
    s.rounded(x0, y0, x1, y1, 26, (146, 84, 66))
    for row in range(9):                        # brick courses
        y = y0 + 26 + row * 50
        s.slab(x0 + 8, y, x1 - 8, y + 5, (118, 64, 50))
        for col in range(4):
            bx = x0 + 30 + col * 68 + (34 if row % 2 else 0)
            if bx < x1 - 16:
                s.slab(bx, y - 44, bx + 5, y, (118, 64, 50))
    s.rounded(x0, y0, x1, y0 + 44, 22, WOOD_D)  # mantel
    # arched mouth
    cx, cy, r = 841, 512, 118
    s.ellipse(cx, cy, r, r + 26, (58, 34, 30))
    s.slab(cx - r, cy, cx + r, cy + 150, (58, 34, 30))
    s.glow(cx, cy + 60, 150, (255, 150, 50), 110)
    s.ellipse(cx, cy + 34, r - 22, r - 2, (255, 166, 64))
    s.slab(cx - r + 22, cy + 34, cx + r - 22, cy + 150, (255, 166, 64))
    s.ellipse(cx, cy + 96, r - 44, 52, (255, 214, 110))
    # flames
    for fx, fh, fc in ((-58, 74, (255, 120, 40)), (-18, 104, (255, 170, 60)),
                       (24, 88, (255, 140, 46)), (62, 64, (255, 190, 80))):
        s.polygon([(cx + fx - 24, cy + 148), (cx + fx, cy + 148 - fh),
                   (cx + fx + 24, cy + 148)], fc)
    # tray with croissants + gingerbread figures silhouetted in the glow
    s.rounded(cx - 96, cy + 118, cx + 96, cy + 136, 8, (70, 44, 36))
    for i, gx in enumerate((-66, -22, 22, 66)):
        croissant(s, cx + gx, cy + 104, 0.8)
    # chimney smoke curl + dial
    s.disc(922, y0 - 34, 17, (220, 228, 234), 150)
    s.disc(940, y0 - 66, 23, (220, 228, 234), 110)
    s.disc(964, y0 - 104, 29, (220, 228, 234), 75)
    s.disc(841, y0 + 84, 24, CREAM)
    s.ring(841, y0 + 84, 24, 19, INK)
    s.stroke([(841, y0 + 84), (855, y0 + 70)], 5, RED)


def croissant(s, cx, cy, k=1.0):
    body = (222, 158, 82)
    for dx, r in ((-30, 13), (-16, 18), (0, 21), (16, 18), (30, 13)):
        s.disc(cx + dx * k, cy - abs(dx) * 0.18 * k, r * k, body)
    for dx in (-22, -8, 8, 22):
        s.stroke([(cx + dx * k, cy - 16 * k), (cx + dx * k, cy + 12 * k)],
                  4 * k, (184, 116, 54))


def cupcake(s, cx, cy, k=1.0, frosting=(255, 240, 246), wrapper=RED):
    s.polygon([(cx - 30 * k, cy), (cx + 30 * k, cy),
               (cx + 21 * k, cy + 44 * k), (cx - 21 * k, cy + 44 * k)], wrapper)
    for dx in (-18, -6, 6, 18):
        s.stroke([(cx + dx * k, cy + 3 * k), (cx + dx * 0.72 * k, cy + 41 * k)],
                  4 * k, RED_D if wrapper == RED else (60, 120, 90))
    s.ellipse(cx, cy - 4 * k, 34 * k, 17 * k, frosting)
    s.ellipse(cx, cy - 20 * k, 25 * k, 15 * k, frosting)
    s.ellipse(cx, cy - 34 * k, 15 * k, 12 * k, frosting)
    s.disc(cx, cy - 48 * k, 8 * k, RED)         # cherry
    s.disc(cx - 3 * k, cy - 51 * k, 2.6 * k, (255, 230, 230))


def gingerbread(s, cx, cy, k=1.0):
    body = (168, 104, 56)
    s.disc(cx, cy - 34 * k, 17 * k, body)
    s.rounded(cx - 15 * k, cy - 20 * k, cx + 15 * k, cy + 26 * k, 12 * k, body)
    s.stroke([(cx - 12 * k, cy - 10 * k), (cx - 38 * k, cy + 6 * k)], 15 * k, body)
    s.stroke([(cx + 12 * k, cy - 10 * k), (cx + 38 * k, cy + 6 * k)], 15 * k, body)
    s.stroke([(cx - 8 * k, cy + 22 * k), (cx - 20 * k, cy + 52 * k)], 16 * k, body)
    s.stroke([(cx + 8 * k, cy + 22 * k), (cx + 20 * k, cy + 52 * k)], 16 * k, body)
    s.disc(cx - 6 * k, cy - 38 * k, 3 * k, CREAM)
    s.disc(cx + 6 * k, cy - 38 * k, 3 * k, CREAM)
    for i, c in enumerate((RED, GREEN, GOLD)):
        s.disc(cx, cy - 6 * k + i * 13 * k, 4.4 * k, c)


def shelf(s):
    """Wall shelf between window and wreath: jars and a tiny tree."""
    s.rounded(372, 330, 636, 352, 8, WOOD)
    s.polygon([(396, 352), (420, 352), (396, 384)], WOOD_D)
    s.polygon([(612, 352), (588, 352), (612, 384)], WOOD_D)
    for jx, fill in ((404, (240, 200, 120)), (466, (250, 246, 236)), (528, (214, 120, 96))):
        s.rounded(jx - 24, 258, jx + 24, 330, 10, (196, 220, 224))
        s.rounded(jx - 20, 282, jx + 20, 326, 8, fill)
        s.rounded(jx - 26, 246, jx + 26, 262, 7, WOOD_D)
    # miniature tree with star
    tx = 596
    for i, (tw, ty) in enumerate(((46, 330), (36, 296), (25, 264))):
        s.polygon([(tx - tw, ty), (tx + tw, ty), (tx, ty - 48)], GREEN if i % 2 else GREEN_D)
    s.disc(tx, 212, 9, GOLD)
    for dx, dy in ((-20, 312), (16, 292), (-8, 262), (22, 322)):
        s.disc(tx + dx, dy, 5, RED)


def cat(s):
    """The baker herself: caught mid-pipe, glancing at the viewer."""
    cx = 500
    # tail curling out from behind the counter, striped, tip up
    tail = [(cx - 168, 742), (cx - 238, 716), (cx - 262, 640), (cx - 238, 566)]
    s.stroke(tail, 44, CAT)
    s.stroke(tail, 44, CAT)                     # keep edge solid
    for tx, ty in ((cx - 252, 668), (cx - 258, 612)):
        s.stroke([(tx - 16, ty + 12), (tx + 16, ty - 12)], 13, CAT_D)
    s.disc(cx - 238, 562, 24, CAT_L)
    # body + apron (counter will cover the bottom)
    s.ellipse(cx, 700, 158, 168, CAT)
    s.polygon([(cx - 104, 586), (cx + 104, 586), (cx + 138, 760), (cx - 138, 760)], FLOUR)
    s.stroke([(cx - 104, 586), (cx - 138, 760)], 7, RED)
    s.stroke([(cx + 104, 586), (cx + 138, 760)], 7, RED)
    s.slab(cx - 138, 716, cx + 138, 732, RED)   # apron sash line
    s.rounded(cx - 44, 648, cx + 44, 706, 12, (246, 236, 218))   # pocket
    s.stroke([(cx - 44, 660), (cx + 44, 660)], 5, RED)
    gingerbread(s, cx, 668, 0.42)               # pocket motif
    # neckerchief
    s.polygon([(cx - 66, 548), (cx + 66, 548), (cx, 626)], RED)
    s.disc(cx, 560, 15, RED_D)
    # ears
    for side in (-1, 1):
        ex = cx + side * 96
        s.polygon([(ex - 52, 372), (ex + side * 30, 252), (ex + 58, 356)], CAT)
        s.polygon([(ex - 26, 356), (ex + side * 22, 288), (ex + 34, 344)], PINK)
    # head
    s.ellipse(cx, 440, 142, 126, CAT)
    s.ellipse(cx - 108, 492, 52, 44, CAT)       # cheeks
    s.ellipse(cx + 108, 492, 52, 44, CAT)
    for dx in (-52, 0, 52):                     # forehead stripes
        s.stroke([(cx + dx, 326), (cx + dx * 0.8, 366)], 13, CAT_D)
    for side in (-1, 1):                        # cheek stripes
        s.stroke([(cx + side * 128, 452), (cx + side * 96, 462)], 10, CAT_D)
        s.stroke([(cx + side * 124, 492), (cx + side * 94, 496)], 10, CAT_D)
    # chef hat, tilted, slightly too big
    s.ellipse(cx + 6, 300, 118, 40, FLOUR)
    for hx, hy, hr in ((-78, 262, 52), (-26, 232, 62), (34, 230, 64), (88, 258, 52)):
        s.disc(cx + hx, hy, hr, FLOUR)
    s.ellipse(cx + 6, 316, 124, 30, (238, 230, 214))
    s.stroke([(cx - 112, 306), (cx + 124, 306)], 6, (214, 202, 180))
    s.disc(cx + 96, 238, 10, FLOUR)             # flour puff on the hat
    # muzzle
    s.ellipse(cx, 508, 62, 42, CAT_L)
    s.polygon([(cx - 15, 486), (cx + 15, 486), (cx, 502)], (224, 110, 120))
    s.ellipse(cx, 524, 13, 16, (120, 52, 58))   # little "o" of surprise
    s.ellipse(cx, 530, 8, 8, (196, 96, 104))
    # whiskers
    for side in (-1, 1):
        for dy, tilt in ((-8, -14), (6, 2), (20, 16)):
            s.stroke([(cx + side * 46, 500 + dy),
                      (cx + side * 158, 500 + dy + tilt)], 4, (255, 250, 238))
    # eyes: wide, pupils slid toward the viewer (caught!)
    for side in (-1, 1):
        ex = cx + side * 58
        s.ellipse(ex, 438, 31, 37, (255, 252, 244))
        s.ellipse(ex - 9, 446, 19, 25, (64, 140, 92))
        s.ellipse(ex - 11, 446, 9, 17, INK)
        s.disc(ex - 16, 434, 6, (255, 255, 255))
        s.disc(ex - 4, 456, 3.4, (255, 255, 255))
        s.stroke([(ex - 30, 402), (ex + 30, 396)], 9, CAT_D)   # raised brows
    s.ellipse(cx - 104, 500, 24, 14, PINK, 150)  # blush
    s.ellipse(cx + 104, 500, 24, 14, PINK, 150)
    # left arm raised: paw to lips -- "shh, it's a secret"
    s.stroke([(cx - 132, 640), (cx - 178, 556), (cx - 92, 512)], 52, CAT)
    s.disc(cx - 84, 508, 34, CAT_L)
    for dx in (-18, 0, 18):
        s.stroke([(cx - 84 + dx, 484), (cx - 84 + dx, 502)], 5, CAT_D)
    # right arm raised, squeezing the piping bag over the cupcake
    s.stroke([(cx + 136, 646), (cx + 205, 640), (cx + 232, 592)], 52, CAT)
    s.disc(cx + 238, 586, 33, CAT_L)


def piping_bag(s):
    """Piping bag in the right paw, frosting swirl landing on a cupcake."""
    tip = (748, 648)
    s.polygon([(700, 548), (792, 572), tip], (250, 244, 232))
    s.polygon([(700, 548), (792, 572), (764, 610)], (238, 226, 204))
    s.stroke([(700, 548), (792, 572)], 12, RED)
    s.disc(746, 552, 19, FLOUR)                 # twisted top, under the paw
    s.polygon([(tip[0] - 7, tip[1]), (tip[0] + 7, tip[1]), (748, 670)], GOLD)
    s.stroke([(748, 670), (748, 686)], 9, (255, 240, 246))   # frosting thread
    s.disc(738, 586, 31, CAT_L)                 # paw gripping the bag
    for dx in (-16, 0, 16):
        s.stroke([(738 + dx, 564), (738 + dx, 580)], 5, CAT_D)


def counter(s):
    """Wooden counter across the bottom, dressed for Christmas."""
    s.slab(0, 742, W, 786, WOOD_L)              # worktop
    s.slab(0, 742, W, 756, (204, 150, 96))
    s.gradient(786, H, WOOD, WOOD_D)
    for x in range(64, W, 128):                 # front panels
        s.rounded(x, 824, x + 96, 972, 12, (122, 74, 46))
        s.rounded(x + 10, 834, x + 86, 962, 10, (134, 84, 52))
    garland(s, -10, 350, 792, 58)
    garland(s, 330, 690, 792, 58)
    garland(s, 670, 1034, 792, 58)
    # flour spill + pawprints across the worktop
    s.ellipse(330, 766, 150, 17, FLOUR, 220)
    s.ellipse(858, 770, 110, 14, FLOUR, 200)
    for px, py, flip in ((238, 764, 1), (300, 774, -1), (368, 762, 1),
                         (806, 776, -1), (884, 764, 1)):
        pawprint(s, px, py, flip)


def pawprint(s, cx, cy, flip=1):
    s.ellipse(cx, cy, 15, 10, (255, 252, 244))
    for dx, dy in ((-16, -9), (-6, -13), (5, -13), (15, -9)):
        s.ellipse(cx + dx * flip, cy + dy, 5.5, 7, (255, 252, 244))


def counter_goods(s):
    # cake stand with cupcakes, left
    s.ellipse(168, 738, 118, 16, (226, 232, 238))
    s.polygon([(150, 738), (186, 738), (196, 766), (140, 766)], (198, 208, 218))
    s.ellipse(168, 768, 58, 10, (198, 208, 218))
    cupcake(s, 104, 668, 0.92, (255, 214, 226))
    cupcake(s, 176, 652, 1.0, (255, 240, 246))
    cupcake(s, 244, 670, 0.9, (214, 240, 220), GREEN)
    # mixing bowl with batter + spoon, left-centre
    s.ellipse(356, 742, 66, 15, (90, 140, 170))
    s.polygon([(290, 736), (422, 736), (396, 782), (316, 782)], (110, 164, 196))
    s.ellipse(356, 736, 66, 15, (255, 226, 170))
    s.stroke([(392, 736), (436, 678)], 13, WOOD_L)
    s.ellipse(440, 672, 15, 20, WOOD_L)
    # the cupcake being piped, standing on the worktop right of centre
    cupcake(s, 748, 714, 1.05, (255, 240, 246))
    # plate of croissants + gingerbread, far right (in front of oven)
    s.ellipse(916, 752, 96, 15, (226, 232, 238))
    croissant(s, 876, 724, 1.0)
    croissant(s, 946, 718, 0.9)
    gingerbread(s, 916, 690, 0.72)
    # rolling pin + scattered stars, centre-left of worktop
    s.rounded(428, 748, 566, 772, 12, (222, 182, 128))
    s.rounded(404, 754, 432, 766, 6, WOOD)
    s.rounded(562, 754, 590, 766, 6, WOOD)
    for sx, sy in ((452, 726), (520, 720), (636, 732)):
        star_cookie(s, sx, sy, 17)


def star_cookie(s, cx, cy, r):
    pts = []
    for i in range(10):
        rad = r if i % 2 == 0 else r * 0.48
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
    s.polygon(pts, (232, 184, 104))
    s.disc(cx, cy, 4, RED)


def atmosphere(s):
    """Warm haze, flour dust motes, gentle vignette."""
    s.glow(841, 560, 300, (255, 160, 70), 46)
    s.glow(500, 470, 360, (255, 196, 110), 34)
    for i in range(46):
        x = 60 + (i * 197) % 900
        y = 180 + (i * 149) % 540
        s.disc(x, y, 2 + (i % 3), (255, 246, 224), 90)
    for edge in range(0, 90, 6):
        a = int(52 * (1 - edge / 90))
        s.slab(0, edge, W, edge + 6, (10, 16, 24), a // 2)
        s.slab(edge, 0, edge + 6, H, (10, 16, 24), a // 2)
        s.slab(W - edge - 6, 0, W - edge, H, (10, 16, 24), a // 2)


def paint():
    s = Sketch(W, H)
    s.gradient(0, 760, WALL_TOP, WALL_BOT)
    s.slab(0, 700, W, 760, (20, 40, 48))        # shadow band behind counter
    window(s)
    shelf(s)
    wreath(s, 648, 196, 62)
    oven(s)
    garland(s, 30, 994, 44, 66)
    bulb_string(s, 16, 512, 96, 62, 9, phase=0)
    bulb_string(s, 512, 1008, 96, 62, 9, phase=2)
    cat(s)
    counter(s)
    counter_goods(s)
    piping_bag(s)
    atmosphere(s)
    return s


def main():
    sketch = paint()
    out_dir = "/output" if os.path.isdir("/output") else os.path.join(".", "output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = sketch.save_png(path)
    print(f"wrote {path}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
