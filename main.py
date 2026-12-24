"""A Cat Secretly Running a Christmas Bakery: Picture Contest.

Draws one original storybook-style picture (1024x1024 PNG) of a cat
caught running a Christmas bakery at midnight, and writes it to
$MAKEFUN_OUTPUT_DIR/entry.png, defaulting to /output/entry.png.
Pure standard library: a tiny rasteriser plus a PNG encoder, no network.
The scene is drawn at twice size and box-downscaled for smooth edges.
"""

import math
import os
import struct
import zlib

S = 2            # supersampling factor
W = H = 1024     # final picture size


def rgb(hex_text):
    return tuple(int(hex_text[i:i + 2], 16) for i in (1, 3, 5))


# Palette: deep green night walls, warm oven light, gingerbread browns.
WALL = rgb("#27473f")
WALL_D = rgb("#1d3831")
FLOOR = rgb("#6e452a")
FLOOR_D = rgb("#5b3820")
WOOD = rgb("#8a5a33")
WOOD_D = rgb("#6f4423")
CREAM = rgb("#f6ead2")
WHITE = rgb("#fffaf0")
CAT = rgb("#e8913a")
CAT_D = rgb("#c46a24")
CAT_L = rgb("#f7c98a")
PINK = rgb("#e58aa0")
RED = rgb("#b3372f")
RED_L = rgb("#d94f43")
GREEN = rgb("#2f7a45")
GREEN_D = rgb("#1f5c33")
GINGER = rgb("#a5662f")
GINGER_D = rgb("#7e4a1f")
BRICK = rgb("#7a3b2e")
BRICK_D = rgb("#62301f")
GLOW = rgb("#ffb347")
FIRE = rgb("#ff7b2e")
NIGHT = rgb("#16283f")
GOLD = rgb("#e9b949")
INK = rgb("#33241a")


class Canvas:
    """A simple RGB raster canvas in logical 1024x1024 coordinates."""

    def __init__(self):
        self.w = W * S
        self.h = H * S
        self.px = bytearray(self.w * self.h * 3)

    def _row(self, y, x0, x1, colour):
        y = int(y)
        x0 = max(0, int(x0))
        x1 = min(self.w - 1, int(x1))
        if y < 0 or y >= self.h or x1 < x0:
            return
        start = (y * self.w + x0) * 3
        self.px[start:start + (x1 - x0 + 1) * 3] = bytes(colour) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, colour):
        for yy in range(int(y * S), int((y + h) * S)):
            self._row(yy, x * S, (x + w) * S - 1, colour)

    def ellipse(self, cx, cy, rx, ry, colour):
        for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
            t = ((yy / S - cy) / ry) ** 2
            if t >= 1:
                continue
            half = rx * math.sqrt(1 - t)
            self._row(yy, (cx - half) * S, (cx + half) * S, colour)

    def circle(self, cx, cy, r, colour):
        self.ellipse(cx, cy, r, r, colour)

    def ring(self, cx, cy, rx, ry, width, colour):
        steps = max(40, int(2 * math.pi * max(rx, ry) / 3))
        for i in range(steps + 1):
            a = 2 * math.pi * i / steps
            self.circle(cx + rx * math.cos(a), cy + ry * math.sin(a),
                        width / 2, colour)

    def poly(self, points, colour):
        ys = [p[1] for p in points]
        for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
            y = yy / S
            nodes = []
            for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._row(yy, nodes[i] * S, nodes[i + 1] * S, colour)

    def line(self, x1, y1, x2, y2, width, colour):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist / 2))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        width / 2, colour)

    def curve(self, points, width, colour):
        for a, b in zip(points, points[1:]):
            self.line(a[0], a[1], b[0], b[1], width, colour)

    def halo(self, cx, cy, r, colour):
        # Soft radial light on a flat wall: concentric discs whose colour
        # is pre-blended from the wall colour toward the light colour.
        for i in range(16, 0, -1):
            t = (1 - i / 17) ** 2 * 0.55
            blended = tuple(int(WALL[k] * (1 - t) + colour[k] * t)
                            for k in range(3))
            self.circle(cx, cy, r * i / 16, blended)

    def downscale(self):
        out = bytearray(W * H * 3)
        for y in range(H):
            for x in range(W):
                total = [0, 0, 0]
                for dy in range(S):
                    base = ((y * S + dy) * self.w + x * S) * 3
                    for dx in range(S):
                        j = base + dx * 3
                        total[0] += self.px[j]
                        total[1] += self.px[j + 1]
                        total[2] += self.px[j + 2]
                j = (y * W + x) * 3
                out[j] = total[0] // (S * S)
                out[j + 1] = total[1] // (S * S)
                out[j + 2] = total[2] // (S * S)
        return out


# A tiny 5x7 bitmap font, only the letters the signage needs.
FONT = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    " ": ["00000"] * 7,
}


def text(cv, cx, cy, word, size, colour):
    """Draw centred uppercase text; size is the height of one letter."""
    cell = size / 7
    width = len(word) * 6 * cell - cell
    x = cx - width / 2
    for ch in word:
        glyph = FONT[ch]
        for row_i, row in enumerate(glyph):
            for col_i, bit in enumerate(row):
                if bit == "1":
                    cv.rect(x + col_i * cell - cell * 0.14,
                            cy - size / 2 + row_i * cell - cell * 0.14,
                            cell * 1.28, cell * 1.28, colour)
        x += 6 * cell


def gingerbread_man(cv, cx, cy, scale, icing=WHITE):
    """A little gingerbread person with icing trim and candy buttons."""
    cv.circle(cx, cy - 26 * scale, 17 * scale, GINGER)
    cv.ellipse(cx, cy + 12 * scale, 16 * scale, 26 * scale, GINGER)
    cv.line(cx - 12 * scale, cy - 2 * scale, cx - 34 * scale, cy + 12 * scale,
            13 * scale, GINGER)
    cv.line(cx + 12 * scale, cy - 2 * scale, cx + 34 * scale, cy + 12 * scale,
            13 * scale, GINGER)
    cv.line(cx - 7 * scale, cy + 30 * scale, cx - 16 * scale, cy + 56 * scale,
            13 * scale, GINGER)
    cv.line(cx + 7 * scale, cy + 30 * scale, cx + 16 * scale, cy + 56 * scale,
            13 * scale, GINGER)
    cv.circle(cx - 6 * scale, cy - 30 * scale, 2.6 * scale, icing)
    cv.circle(cx + 6 * scale, cy - 30 * scale, 2.6 * scale, icing)
    cv.ring(cx, cy - 20 * scale, 6 * scale, 4 * scale, 2.4 * scale, icing)
    for i, col in enumerate((RED_L, GREEN, GOLD)):
        cv.circle(cx, cy + (2 + i * 13) * scale, 3.4 * scale, col)


def cupcake(cv, cx, cy, scale, frosting):
    cv.poly([(cx - 20 * scale, cy), (cx + 20 * scale, cy),
             (cx + 14 * scale, cy + 30 * scale),
             (cx - 14 * scale, cy + 30 * scale)], RED)
    cv.ellipse(cx, cy - 4 * scale, 23 * scale, 13 * scale, frosting)
    cv.ellipse(cx, cy - 16 * scale, 16 * scale, 11 * scale, frosting)
    cv.circle(cx, cy - 28 * scale, 6 * scale, RED_L)


def jar(cv, cx, cy, scale, fill):
    cv.rect(cx - 17 * scale, cy - 34 * scale, 34 * scale, 46 * scale, fill)
    cv.rect(cx - 19 * scale, cy - 42 * scale, 38 * scale, 10 * scale, WOOD_D)
    cv.ellipse(cx, cy - 8 * scale, 10 * scale, 13 * scale, CREAM)


def loaf(cv, cx, cy, scale):
    cv.ellipse(cx, cy, 34 * scale, 19 * scale, rgb("#c98a45"))
    for dx in (-18, 0, 18):
        cv.line(cx + (dx - 6) * scale, cy - 12 * scale,
                cx + (dx + 6) * scale, cy - 4 * scale, 4 * scale, CREAM)


def paw_print(cv, cx, cy, scale, colour, angle=0):
    ca, sa = math.cos(angle), math.sin(angle)
    for dx, dy, r in ((0, 6, 9), (-13, -6, 5), (0, -11, 5.5), (13, -6, 5)):
        cv.circle(cx + (dx * ca - dy * sa) * scale,
                  cy + (dx * sa + dy * ca) * scale, r * scale, colour)


def draw_room(cv):
    cv.rect(0, 0, W, 812, WALL)
    cv.halo(512, 430, 560, rgb("#8a6a3a"))       # warm bakery light
    cv.halo(190, 610, 300, rgb("#a85a28"))       # oven light
    cv.rect(0, 640, W, 172, WALL_D)
    cv.rect(0, 632, W, 10, WOOD_D)
    cv.rect(0, 812, W, 212, FLOOR)
    for i in range(9):
        cv.rect(0, 812 + i * 26, W, 3, FLOOR_D)
    for x in range(60, W, 170):
        cv.rect(x, 812, 3, 212, FLOOR_D)
    # Rug in front of the counter.
    cv.ellipse(512, 962, 330, 52, RED)
    cv.ellipse(512, 962, 292, 40, rgb("#8f2a24"))
    cv.ellipse(512, 962, 250, 30, RED)
    # Snowy window, top left: the humans are asleep, snow is falling.
    cv.rect(52, 58, 252, 300, WOOD_D)
    cv.rect(68, 74, 220, 268, NIGHT)
    cv.circle(238, 128, 30, rgb("#f3e5bb"))
    cv.circle(224, 118, 26, NIGHT)
    for i in range(46):
        x = 78 + (i * 53) % 200
        y = 84 + (i * 37) % 244
        cv.circle(x, y, 2.6 if i % 3 else 4, WHITE)
    cv.poly([(68, 342), (150, 292), (224, 330), (288, 300), (288, 342)], WHITE)
    cv.rect(172, 74, 10, 268, WOOD_D)
    cv.rect(68, 200, 220, 10, WOOD_D)
    cv.rect(44, 352, 268, 14, WOOD)
    # Wreath on the window.
    cv.ring(178, 150, 42, 42, 20, GREEN_D)
    cv.ring(178, 150, 42, 42, 11, GREEN)
    for i in range(10):
        a = i * 2 * math.pi / 10
        cv.circle(178 + 42 * math.cos(a), 150 + 42 * math.sin(a), 5, RED_L)
    cv.poly([(178, 196), (152, 178), (156, 208)], RED)
    cv.poly([(178, 196), (204, 178), (200, 208)], RED)
    cv.circle(178, 196, 8, RED_L)
    # Wall clock striking midnight, clear of the chef hat.
    cv.circle(658, 112, 46, WOOD_D)
    cv.circle(658, 112, 38, CREAM)
    for i in range(12):
        a = i * math.pi / 6
        cv.circle(658 + 30 * math.sin(a), 112 - 30 * math.cos(a), 3, INK)
    cv.line(658, 112, 658, 84, 6, INK)
    cv.line(658, 112, 672, 98, 5, INK)
    cv.circle(658, 112, 4, INK)
    # String lights in two swags across the top.
    bulbs = (RED_L, GOLD, GREEN, rgb("#5aa7d6"), PINK)
    for swag, (x0, x1) in enumerate(((0, 512), (512, 1024))):
        pts = []
        for i in range(41):
            t = i / 40
            pts.append((x0 + (x1 - x0) * t, 26 + 74 * math.sin(math.pi * t)))
        cv.curve(pts, 3.5, INK)
        for i in range(1, 10):
            t = i / 10
            x = x0 + (x1 - x0) * t
            y = 26 + 74 * math.sin(math.pi * t)
            cv.line(x, y, x, y + 12, 3, INK)
            cv.circle(x, y + 20, 9, bulbs[(i + swag * 2) % len(bulbs)])
            cv.circle(x - 3, y + 16, 3, WHITE)


def draw_shelves(cv):
    # Three laden shelves, top right.
    for shelf_y in (196, 316, 436):
        cv.rect(716, shelf_y, 272, 14, WOOD)
        cv.rect(716, shelf_y + 14, 272, 5, WOOD_D)
    jar(cv, 756, 182, 1.0, rgb("#d98a4a"))
    jar(cv, 806, 182, 0.85, RED_L)
    cupcake(cv, 862, 158, 1.0, PINK)
    loaf(cv, 936, 176, 1.0)
    gingerbread_man(cv, 762, 262, 0.72)
    # A gingerbread house with a snowy roof.
    cv.rect(826, 252, 92, 64, GINGER)
    cv.poly([(818, 254), (872, 208), (926, 254)], GINGER_D)
    cv.poly([(818, 254), (872, 208), (926, 254), (912, 254), (872, 222),
             (832, 254)], WHITE)
    cv.rect(858, 278, 28, 38, GINGER_D)
    cv.circle(872, 272, 9, GOLD)
    cv.circle(840, 272, 6, RED_L)
    cv.circle(904, 272, 6, GREEN)
    jar(cv, 952, 302, 0.8, rgb("#8a5aa0"))
    cupcake(cv, 762, 398, 1.05, CREAM)
    cupcake(cv, 826, 398, 0.9, rgb("#9fd0a8"))
    loaf(cv, 902, 416, 1.1)
    jar(cv, 962, 422, 0.75, GOLD)


def draw_oven(cv):
    # Brick oven, left, fire lit and a tray of cookies inside.
    cv.rect(36, 452, 292, 382, BRICK)
    cv.rect(36, 452, 292, 20, BRICK_D)
    for row in range(9):
        y = 486 + row * 40
        cv.rect(36, y, 292, 4, BRICK_D)
        for col in range(4):
            cv.rect(96 + col * 74 + (37 if row % 2 else 0), y - 36, 4, 36,
                    BRICK_D)
    cv.rect(150, 356, 64, 100, BRICK_D)          # chimney
    cv.rect(140, 344, 84, 16, WOOD_D)
    # Arched mouth with firelight, high enough to clear the counter.
    cv.ellipse(182, 572, 104, 108, INK)
    cv.rect(78, 572, 208, 168, INK)
    cv.ellipse(182, 596, 88, 84, rgb("#5a2413"))
    cv.rect(94, 596, 176, 144, rgb("#5a2413"))
    cv.ellipse(182, 640, 76, 72, rgb("#8a3a16"))
    cv.ellipse(182, 656, 58, 52, rgb("#b3541e"))
    for fx, fh, col in ((132, 74, FIRE), (182, 104, FIRE), (232, 74, FIRE),
                        (158, 62, GLOW), (208, 62, GLOW),
                        (182, 66, rgb("#ffe29a"))):
        cv.poly([(fx - 24, 700), (fx - 10, 700 - fh * 0.55), (fx, 700 - fh),
                 (fx + 12, 700 - fh * 0.5), (fx + 24, 700)], col)
    cv.rect(104, 700, 156, 12, WOOD_D)           # logs
    cv.line(116, 700, 248, 688, 13, rgb("#4a2c17"))
    # Cookie tray on the oven shelf, steam curling up.
    cv.rect(66, 768, 232, 12, rgb("#9aa3a8"))
    for cx in (104, 152, 200, 248):
        cv.circle(cx, 758, 20, rgb("#c98a45"))
        for dx, dy in ((-7, -4), (6, -8), (2, 7), (-4, 3)):
            cv.circle(cx + dx, 758 + dy, 3.4, GINGER_D)
    # Hanging utensils beside the oven.
    cv.line(352, 470, 352, 560, 6, WOOD_D)
    cv.ellipse(352, 584, 17, 26, rgb("#c8ced2"))
    cv.line(392, 470, 392, 548, 6, WOOD_D)
    cv.circle(392, 568, 19, rgb("#c8ced2"))
    cv.circle(392, 568, 12, WALL)


def draw_cat(cv):
    # Tail curling out from behind the counter, striped tip up.
    cv.curve([(664, 700), (742, 690), (786, 620), (770, 540)], 44, CAT)
    cv.curve([(776, 586), (772, 548)], 46, CAT_D)
    cv.circle(770, 536, 24, CAT_L)
    # Body and apron (the counter will cover the lower half).
    cv.ellipse(512, 640, 196, 216, CAT)
    cv.ellipse(512, 676, 128, 164, CAT_L)
    cv.poly([(424, 540), (600, 540), (640, 800), (384, 800)], CREAM)
    cv.poly([(424, 540), (600, 540), (612, 640), (412, 640)], WHITE)
    cv.rect(456, 618, 112, 66, rgb("#efe0c4"))
    cv.rect(456, 618, 112, 8, rgb("#d9c49c"))
    gingerbread_man(cv, 512, 632, 0.34)
    # Red neckerchief.
    cv.poly([(458, 524), (566, 524), (512, 598)], RED)
    cv.circle(512, 534, 16, RED_L)
    # Left arm reaching to the rolling pin on the counter.
    cv.curve([(392, 600), (322, 646), (272, 688)], 62, CAT)
    cv.circle(268, 692, 34, CAT)
    for dx in (-16, 0, 16):
        cv.line(268 + dx, 676, 268 + dx, 660, 5, CAT_D)
    # Right arm raised, balancing a tray of gingerbread people.
    cv.curve([(632, 610), (706, 592), (748, 566)], 60, CAT)
    cv.circle(752, 562, 32, CAT)
    cv.ellipse(758, 540, 108, 17, rgb("#9aa3a8"))
    cv.ellipse(758, 534, 108, 15, rgb("#c8ced2"))
    gingerbread_man(cv, 692, 486, 0.82)
    gingerbread_man(cv, 762, 478, 0.92)
    gingerbread_man(cv, 826, 488, 0.78)
    # Ears, then the big round head.
    cv.poly([(382, 318), (356, 176), (478, 252)], CAT)
    cv.poly([(642, 318), (668, 176), (546, 252)], CAT)
    cv.poly([(388, 292), (376, 212), (448, 258)], PINK)
    cv.poly([(636, 292), (648, 212), (576, 258)], PINK)
    cv.circle(512, 392, 168, CAT)
    cv.ellipse(512, 452, 104, 76, CAT_L)
    # Forehead and cheek stripes.
    for dx in (-52, 0, 52):
        cv.line(512 + dx, 238, 512 + dx * 0.8, 282, 13, CAT_D)
    for side in (-1, 1):
        cv.line(512 + side * 150, 400, 512 + side * 112, 412, 11, CAT_D)
        cv.line(512 + side * 146, 448, 512 + side * 110, 450, 11, CAT_D)
    # Wide caught-in-the-act eyes, staring straight at the viewer.
    for side in (-1, 1):
        cx = 512 + side * 66
        cv.ellipse(cx, 386, 37, 44, WHITE)
        cv.ellipse(cx, 392, 20, 27, rgb("#3f7a3a"))
        cv.ellipse(cx, 394, 10, 19, INK)
        cv.circle(cx - 8, 378, 7, WHITE)
        cv.ring(cx, 386, 37, 44, 6, CAT_D)
        # Raised brows: pure guilt.
        cv.curve([(cx - 34, 326), (cx, 312), (cx + 34, 326)], 8, CAT_D)
    # Flour dusted across one cheek and the nose.
    cv.ellipse(420, 452, 34, 20, WHITE)
    cv.ellipse(606, 470, 26, 15, WHITE)
    cv.poly([(494, 438), (530, 438), (512, 458)], PINK)
    cv.ellipse(512, 482, 13, 16, INK)           # small "o" of surprise
    cv.ellipse(512, 488, 7, 8, PINK)
    # Whiskers.
    for side in (-1, 1):
        for dy, tilt in ((-14, -22), (2, 0), (18, 22)):
            cv.line(512 + side * 58, 452 + dy,
                    512 + side * 196, 452 + dy + tilt, 4.5, WHITE)
    # Chef hat, tilted, with a sprig of holly.
    cv.ellipse(486, 196, 118, 74, WHITE)
    cv.circle(408, 216, 54, WHITE)
    cv.circle(566, 210, 58, WHITE)
    cv.circle(488, 156, 62, WHITE)
    cv.poly([(392, 238), (584, 226), (588, 282), (396, 294)], CREAM)
    cv.line(396, 292, 588, 280, 7, rgb("#d9c49c"))
    cv.ellipse(588, 238, 22, 12, GREEN)
    cv.ellipse(606, 224, 20, 11, GREEN_D)
    cv.circle(592, 248, 9, RED_L)
    cv.circle(606, 240, 8, RED_L)


def draw_counter(cv):
    # Counter front covering the cat's lower body.
    cv.rect(168, 724, 688, 196, WOOD)
    cv.rect(168, 724, 688, 16, WOOD_D)
    for x in (252, 392, 632, 772):
        cv.rect(x, 756, 96, 132, rgb("#7c4f2a"))
        cv.rect(x + 10, 766, 76, 112, WOOD)
    # Hanging sign: the shop is shut, whatever the ovens say.
    cv.line(452, 740, 472, 772, 5, INK)
    cv.line(572, 740, 552, 772, 5, INK)
    cv.rect(420, 770, 184, 104, rgb("#3d2a1a"))
    cv.rect(430, 780, 164, 84, CREAM)
    text(cv, 512, 810, "CLOSED", 34, RED)
    text(cv, 512, 846, "NO HUMANS", 19, INK)
    # Counter top, dusted with flour.
    cv.rect(138, 690, 748, 42, rgb("#a9743f"))
    cv.rect(138, 690, 748, 10, CREAM)
    for cx, cy, rx in ((250, 706, 86), (470, 714, 110), (700, 706, 92),
                       (830, 714, 56)):
        cv.ellipse(cx, cy, rx, 13, WHITE)
    paw_print(cv, 392, 708, 0.8, rgb("#e8dcc2"), angle=0.4)
    paw_print(cv, 612, 714, 0.8, rgb("#e8dcc2"), angle=-0.3)
    # Rolled dough and rolling pin under the cat's left paw.
    cv.ellipse(262, 700, 88, 20, rgb("#f3dfba"))
    cv.line(196, 684, 330, 684, 26, rgb("#c98a45"))
    cv.line(172, 684, 198, 684, 13, WOOD_D)
    cv.line(328, 684, 354, 684, 13, WOOD_D)
    # The cat's left paw resting on the rolling pin, flour and all.
    cv.ellipse(292, 678, 36, 24, CAT)
    for dx in (-18, 0, 18):
        cv.line(292 + dx, 664, 292 + dx, 650, 5, CAT_D)
    cv.ellipse(306, 688, 16, 8, WHITE)
    # Mixing bowl with a spoon, centre left.
    cv.poly([(356, 664), (452, 664), (432, 706), (376, 706)], RED)
    cv.ellipse(404, 664, 48, 12, CREAM)
    cv.line(428, 660, 462, 612, 9, WOOD_D)
    cv.ellipse(466, 606, 12, 17, WOOD)
    # Cupcake stand, right.
    cv.line(824, 690, 824, 648, 10, GOLD)
    cv.ellipse(824, 692, 40, 9, GOLD)
    cv.ellipse(824, 648, 68, 12, CREAM)
    cupcake(cv, 782, 622, 0.72, PINK)
    cupcake(cv, 828, 614, 0.82, WHITE)
    cupcake(cv, 866, 624, 0.68, rgb("#9fd0a8"))
    # Flour sack on the floor, and a mouse accomplice with a spoon.
    cv.poly([(876, 812), (972, 812), (988, 930), (860, 930)], rgb("#e6d3ae"))
    cv.poly([(876, 812), (972, 812), (964, 844), (884, 844)], rgb("#d3ba8a"))
    text(cv, 924, 886, "FLOUR", 25, GINGER_D)
    cv.ellipse(838, 918, 30, 22, rgb("#9aa3a8"))
    cv.circle(812, 900, 19, rgb("#9aa3a8"))
    cv.circle(800, 882, 11, rgb("#9aa3a8"))
    cv.circle(800, 882, 6, PINK)
    cv.circle(806, 898, 3.6, INK)
    cv.circle(796, 904, 4, PINK)
    cv.curve([(866, 928), (902, 946), (936, 938)], 6, PINK)
    cv.line(824, 912, 856, 876, 7, WOOD_D)
    cv.ellipse(860, 870, 9, 13, WOOD)
    # Floury paw-print trail across the floor from oven to counter.
    for i, (x, y) in enumerate(((300, 896), (366, 922), (436, 900),
                                (508, 928), (584, 904))):
        paw_print(cv, x, y, 0.9, rgb("#e8dcc2"), angle=0.5 if i % 2 else -0.4)
    # A fallen bauble by the rug.
    cv.circle(196, 950, 17, RED_L)
    cv.circle(190, 943, 5, WHITE)
    cv.rect(190, 928, 12, 8, GOLD)


def render():
    cv = Canvas()
    draw_room(cv)
    draw_shelves(cv)
    draw_oven(cv)
    draw_cat(cv)
    draw_counter(cv)
    return cv.downscale()


def png_bytes(pixels):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw.extend(pixels[y * stride:(y + 1) * stride])
    header = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main() -> None:
    data = png_bytes(render())
    # Competition gate: one whole PNG, at most 1 MiB, 1024x1024.
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(data) <= 1024 * 1024, len(data)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "entry.png"), "wb") as fh:
        fh.write(data)
    print(f"entry.png: {W}x{H}, {len(data)} bytes")


if __name__ == "__main__":
    main()
