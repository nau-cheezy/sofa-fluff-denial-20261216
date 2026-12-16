"""Draw a square picture of a proud golden retriever sitting in the
exploded stuffing of a plum sofa, pretending it had nothing to do with it.

Standard library only (the PNG is encoded by hand with zlib). The scene
is rendered at 2x and downsampled for smooth edges, uses a fixed seed,
and is written to picture.png inside MAKEFUN_OUTPUT_DIR (default
/output). No text appears in the picture.
"""

import math
import os
import random
import struct
import zlib
from pathlib import Path

SIZE = 1024
SS = 2  # supersampling factor
SEED = 20261216

# Palette
WALL_TOP = (246, 231, 205)
WALL_BOT = (238, 214, 180)
FLOOR = (176, 124, 82)
FLOOR_DARK = (150, 102, 66)
RUG = (196, 110, 96)
RUG_IN = (214, 140, 118)
FRAME_WOOD = (122, 79, 52)
FRAME_IN = (250, 243, 226)
PLUM = (109, 42, 74)
PLUM_LIGHT = (133, 57, 92)
PLUM_DARK = (82, 30, 56)
PLUM_DEEP = (62, 21, 43)
LINING = (243, 227, 196)
LINING_SHADE = (222, 199, 160)
FLUFF = (255, 249, 238)
FLUFF_SHADE = (231, 217, 194)
FLUFF_LINE = (205, 188, 158)
GOLD = (232, 170, 84)
GOLD_LIGHT = (244, 192, 110)
GOLD_DARK = (198, 132, 58)
EAR = (186, 116, 52)
CREAM = (252, 238, 214)
CREAM_SHADE = (240, 218, 182)
NOSE = (74, 44, 38)
INK = (58, 36, 30)
BLUSH = (242, 168, 140)
THREAD = (250, 240, 216)


class Canvas:
    """Tiny RGB raster canvas; coordinates are in final-image pixels."""

    def __init__(self, size):
        self.size = size
        self.w = size * SS
        self.buf = bytearray(self.w * self.w * 3)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= self.w:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        start = (y * self.w + x0) * 3
        self.buf[start:start + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def rect(self, x0, y0, x1, y1, color):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self._span(y, int(x0 * SS), int(x1 * SS) - 1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        if rx <= 0 or ry <= 0:
            return
        y_lo = int((cy - ry) * SS)
        y_hi = int((cy + ry) * SS)
        for y in range(y_lo, y_hi + 1):
            dy = ((y + 0.5) / SS - cy) / ry
            if abs(dy) >= 1:
                continue
            half = rx * math.sqrt(1 - dy * dy)
            self._span(y, int((cx - half) * SS), int((cx + half) * SS), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def rrect(self, x0, y0, x1, y1, r, color):
        r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
        for y in range(int(y0 * SS), int(y1 * SS) + 1):
            fy = (y + 0.5) / SS
            if fy < y0 + r:
                dy = (y0 + r - fy) / r
                inset = r - r * math.sqrt(max(0.0, 1 - dy * dy))
            elif fy > y1 - r:
                dy = (fy - (y1 - r)) / r
                inset = r - r * math.sqrt(max(0.0, 1 - dy * dy))
            else:
                inset = 0
            self._span(y, int((x0 + inset) * SS), int((x1 - inset) * SS), color)

    def poly(self, points, color):
        ys = [p[1] for p in points]
        for y in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            fy = (y + 0.5) / SS
            nodes = []
            for i in range(len(points)):
                ax, ay = points[i]
                bx, by = points[(i + 1) % len(points)]
                if (ay <= fy < by) or (by <= fy < ay):
                    nodes.append(ax + (fy - ay) * (bx - ax) / (by - ay))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, int(nodes[i] * SS), int(nodes[i + 1] * SS), color)

    def line(self, x0, y0, x1, y1, width, color):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(dist / 1.5))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, width / 2, color)

    def arc(self, cx, cy, rx, ry, start_deg, end_deg, width, color):
        steps = max(8, int(abs(end_deg - start_deg) / 4))
        prev = None
        for i in range(steps + 1):
            a = math.radians(start_deg + (end_deg - start_deg) * i / steps)
            point = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev is not None:
                self.line(prev[0], prev[1], point[0], point[1], width, color)
            prev = point

    def dashed(self, x0, y0, x1, y1, width, color, dash=12, gap=9):
        dist = math.hypot(x1 - x0, y1 - y0)
        if dist == 0:
            return
        ux, uy = (x1 - x0) / dist, (y1 - y0) / dist
        pos = 0.0
        while pos < dist:
            end = min(dist, pos + dash)
            self.line(x0 + ux * pos, y0 + uy * pos,
                      x0 + ux * end, y0 + uy * end, width, color)
            pos += dash + gap

    def to_png_bytes(self):
        """Downsample by SS and encode as an RGB PNG."""
        size, w = self.size, self.w
        raw = bytearray()
        for y in range(size):
            raw.append(0)  # filter: none
            top = (y * SS) * w * 3
            bot = (y * SS + SS - 1) * w * 3
            for x in range(size):
                i = top + x * SS * 3
                j = bot + x * SS * 3
                for c in range(3):
                    total = (self.buf[i + c] + self.buf[i + 3 + c]
                             + self.buf[j + c] + self.buf[j + 3 + c])
                    raw.append(total // 4)

        def chunk(kind, data):
            body = kind + data
            return (struct.pack(">I", len(data)) + body
                    + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

        ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
                + chunk(b"IEND", b""))


def rot_point(cx, cy, lx, ly, deg):
    a = math.radians(deg)
    return (cx + lx * math.cos(a) - ly * math.sin(a),
            cy + lx * math.sin(a) + ly * math.cos(a))


def fluff_cluster(cv, rng, cx, cy, scale):
    """One puff of cushion stuffing: shaded base, bright lobes on top."""
    lobes = []
    for _ in range(rng.randint(5, 7)):
        ang = rng.uniform(0, math.tau)
        rad = rng.uniform(0, 0.55) * scale
        lobes.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang) * 0.8,
                      rng.uniform(0.34, 0.52) * scale))
    for x, y, r in lobes:
        cv.circle(x, y + r * 0.22, r, FLUFF_SHADE)
    for x, y, r in lobes:
        cv.circle(x, y, r, FLUFF)
    for x, y, r in lobes[:3]:
        # Soft inner shading instead of outline arcs, so each puff reads
        # as cushion stuffing rather than a cartoon cloud.
        cv.circle(x - r * 0.24, y - r * 0.28, r * 0.30, (255, 253, 247))


def draw_room(cv):
    # Wall with a soft vertical gradient, then the wooden floor.
    for y in range(0, 832, 4):
        t = y / 832
        color = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                      for i in range(3))
        cv.rect(0, y, SIZE, y + 4, color)
    cv.rect(0, 832, SIZE, SIZE, FLOOR)
    for y in range(864, SIZE, 42):
        cv.line(0, y, SIZE, y, 3, FLOOR_DARK)
    for x, y in [(180, 864), (520, 906), (820, 864), (330, 948), (700, 990)]:
        cv.line(x, y, x, y + 42, 3, FLOOR_DARK)
    cv.line(0, 832, SIZE, 832, 6, (206, 176, 138))  # skirting board
    # Rug under the sofa.
    cv.ellipse(512, 950, 430, 62, RUG)
    cv.ellipse(512, 950, 382, 48, RUG_IN)


def draw_picture_frame(cv):
    """Wall picture hanging slightly crooked after the commotion."""
    cx, cy, deg = 512, 178, -4.5
    outer = [rot_point(cx, cy, lx, ly, deg)
             for lx, ly in [(-225, -128), (225, -128), (225, 128), (-225, 128)]]
    cv.poly(outer, FRAME_WOOD)
    inner = [rot_point(cx, cy, lx, ly, deg)
             for lx, ly in [(-196, -99), (196, -99), (196, 99), (-196, 99)]]
    cv.poly(inner, FRAME_IN)
    sun = rot_point(cx, cy, 112, -42, deg)
    cv.circle(sun[0], sun[1], 33, (240, 183, 92))
    hills = [(-196, 99), (-196, 28), (-90, -16), (10, 34), (96, -4),
             (196, 44), (196, 99)]
    cv.poly([rot_point(cx, cy, lx, ly, deg) for lx, ly in hills],
            (150, 178, 128))
    hills2 = [(-196, 99), (-196, 62), (-60, 22), (70, 60), (196, 74), (196, 99)]
    cv.poly([rot_point(cx, cy, lx, ly, deg) for lx, ly in hills2],
            (116, 152, 104))


def draw_sofa_back(cv):
    cv.ellipse(512, 912, 448, 34, (140, 94, 62))  # floor shadow
    cv.rrect(108, 392, 916, 706, 76, PLUM_DARK)
    cv.rrect(108, 392, 916, 688, 76, PLUM)
    # Three back cushions; the side ones are intact.
    for x0, x1 in [(176, 398), (412, 612), (626, 848)]:
        cv.rrect(x0, 424, x1, 668, 44, PLUM_LIGHT)
        cv.rrect(x0 + 14, 438, x1 - 14, 654, 36, (142, 66, 100))
        for bx in (x0 + 58, (x0 + x1) // 2, x1 - 58):
            for by in (492, 586):
                cv.circle(bx, by, 7, PLUM_DARK)  # tufting buttons
    # Base and legs.
    cv.rrect(146, 772, 878, 892, 34, PLUM_DARK)
    cv.rrect(146, 772, 878, 876, 34, PLUM)
    for x in (196, 800):
        cv.rrect(x, 884, x + 30, 926, 8, (92, 58, 40))


def draw_seat_cushions(cv):
    # Intact left and right seat cushions with stitched seams.
    for x0, x1 in [(178, 402), (622, 846)]:
        cv.rrect(x0, 662, x1, 800, 36, PLUM_LIGHT)
        cv.rrect(x0 + 12, 674, x1 - 12, 788, 30, (142, 66, 100))
        cv.dashed(x0 + 26, 688, x1 - 26, 688, 4, (196, 130, 160))
        cv.dashed(x0 + 26, 774, x1 - 26, 774, 4, (196, 130, 160))
    # The exploded middle cushion: cream lining showing through the tear.
    cv.poly([(402, 668), (622, 668), (640, 742), (606, 806), (418, 806),
             (384, 742)], LINING_SHADE)
    cv.poly([(414, 680), (610, 680), (626, 740), (596, 794), (428, 794),
             (398, 740)], LINING)


def draw_torn_flaps(cv):
    """Jagged torn fabric flaps and burst stitching around the dog."""
    # Draped fabric flaps hanging either side of the dog: a jagged torn
    # top edge, a heavy plum outer face and a smaller cream lining, so
    # they read as ripped upholstery rather than folded paper.
    flaps = [
        [(428, 688), (372, 656), (348, 700), (318, 688), (330, 752),
         (366, 806), (428, 812)],
        [(596, 688), (652, 656), (676, 700), (706, 688), (694, 752),
         (658, 806), (596, 812)],
        [(428, 800), (396, 848), (452, 858), (470, 820)],
        [(596, 800), (628, 848), (572, 858), (554, 820)],
    ]
    for flap in flaps:
        cv.poly(flap, PLUM_DARK)
    inner = [
        [(420, 700), (380, 678), (362, 708), (344, 700), (352, 748),
         (378, 788), (420, 792)],
        [(604, 700), (644, 678), (662, 708), (680, 700), (672, 748),
         (646, 788), (604, 792)],
    ]
    for flap in inner:
        cv.poly(flap, LINING)
    # Burst seams: dashed thread lines running off the tear.
    cv.dashed(404, 690, 322, 640, 5, THREAD)
    cv.dashed(620, 690, 702, 640, 5, THREAD)
    cv.dashed(430, 800, 372, 856, 5, THREAD)
    cv.dashed(594, 800, 652, 856, 5, THREAD)
    # Loose thread ends: short partial curls hugging the tear, never
    # full rings floating in mid-air.
    cv.arc(386, 838, 20, 13, 190, 380, 3, THREAD)
    cv.arc(638, 838, 20, 13, 160, 350, 3, THREAD)


def draw_foreground_tear(cv, rng):
    """Torn details in front of the seat so the exploded middle cushion
    reads at a glance, placed beside and below the dog so its legs,
    paws and face stay fully visible."""
    # Fabric flaps hanging beside each hip: mostly plum upholstery,
    # with the cream lining showing only as a thin strip along the
    # torn outer edge, and burst stitching down the inner edge.
    for sign in (-1, 1):
        cx = 512 + sign * 150
        flap = [(cx - sign * 58, 676), (cx - sign * 12, 660),
                (cx + sign * 30, 692), (cx + sign * 14, 724),
                (cx + sign * 34, 768), (cx - sign * 6, 814),
                (cx - sign * 52, 796), (cx - sign * 64, 730)]
        cv.poly(flap, PLUM_DARK)
        lining = [(cx + sign * 30, 692), (cx + sign * 14, 724),
                  (cx + sign * 34, 768), (cx - sign * 6, 814),
                  (cx - sign * 22, 800), (cx + sign * 12, 762),
                  (cx - sign * 2, 722), (cx + sign * 12, 696)]
        cv.poly(lining, LINING)
        cv.dashed(cx - sign * 48, 690, cx - sign * 44, 788, 4, THREAD)
        cv.dashed(cx - sign * 30, 676, cx + sign * 18, 700, 4, THREAD)
    # A mound of stuffing spilling out between the front legs.
    fluff_cluster(cv, rng, 512, 808, 42)
    # One torn corner of the middle cushion hanging below the paws,
    # over the sofa base, deliberately off-centre: plum outside,
    # lining showing along its lower edge.
    cv.poly([(428, 878), (500, 888), (566, 880), (548, 916), (486, 904),
             (440, 918)], PLUM_DEEP)
    cv.poly([(452, 894), (500, 900), (542, 894), (534, 908), (490, 898),
             (458, 908)], LINING)
    cv.dashed(444, 886, 548, 886, 4, THREAD)


def draw_arms(cv):
    for x0, x1 in [(86, 222), (802, 938)]:
        cv.rrect(x0, 548, x1, 872, 58, PLUM_DARK)
        cv.rrect(x0, 548, x1, 856, 58, PLUM)
        cv.ellipse((x0 + x1) / 2, 562, (x1 - x0) / 2 - 10, 30, PLUM_LIGHT)
        cv.dashed(x0 + 24, 620, x0 + 24, 820, 4, (196, 130, 160))
        cv.dashed(x1 - 24, 620, x1 - 24, 820, 4, (196, 130, 160))


def draw_dog(cv):
    # Tail sweeping out to the right along the seat, cream tip curled
    # up beside the dog, held high and proud.
    tail = [(612, 796), (700, 822), (766, 792), (786, 724)]
    for (ax, ay), (bx, by) in zip(tail, tail[1:]):
        cv.line(ax, ay, bx, by, 50, GOLD_DARK)
    for (ax, ay), (bx, by) in zip(tail, tail[1:]):
        cv.line(ax, ay - 6, bx, by - 6, 34, GOLD)
    cv.ellipse(784, 716, 20, 28, CREAM)
    # Haunches and body, chest out.
    cv.ellipse(392, 756, 96, 118, GOLD_DARK)
    cv.ellipse(632, 756, 96, 118, GOLD_DARK)
    cv.ellipse(512, 656, 176, 196, GOLD)
    cv.ellipse(512, 684, 108, 148, CREAM)
    cv.ellipse(512, 700, 84, 122, (255, 246, 228))
    # Hind paws splayed either side.
    for cx in (362, 662):
        cv.ellipse(cx, 848, 64, 32, GOLD_DARK)
        cv.ellipse(cx, 844, 60, 29, GOLD_LIGHT)
        for dx in (-26, 0, 26):
            cv.line(cx + dx, 828, cx + dx, 852, 5, GOLD_DARK)
    # Front legs planted squarely, outlined against the body so they
    # read as legs, paws neat and innocent on the torn cushion.
    for x0 in (428, 542):
        cv.rrect(x0 - 4, 664, x0 + 58, 842, 28, GOLD_DARK)
        cv.rrect(x0, 668, x0 + 54, 838, 26, GOLD_LIGHT)
        cv.ellipse(x0 + 27, 850, 48, 31, GOLD_DARK)
        cv.ellipse(x0 + 27, 846, 45, 28, GOLD_LIGHT)
        for dx in (-16, 14):
            cv.line(x0 + 27 + dx, 830, x0 + 27 + dx, 858, 5, GOLD_DARK)
    # Floppy ears framing the head.
    for cx, tilt in [(348, -1), (676, 1)]:
        cv.ellipse(cx, 402, 64, 138, EAR)
        cv.ellipse(cx + tilt * 8, 420, 42, 104, GOLD_DARK)
        cv.ellipse(cx + tilt * 16, 452, 24, 66, (170, 104, 46))
    # Head held high.
    cv.ellipse(512, 372, 180, 156, GOLD_LIGHT)
    cv.ellipse(512, 398, 158, 128, GOLD)
    cv.ellipse(420, 452, 62, 46, GOLD_LIGHT)   # cheeks
    cv.ellipse(604, 452, 62, 46, GOLD_LIGHT)
    cv.ellipse(392, 470, 30, 18, BLUSH)
    cv.ellipse(632, 470, 30, 18, BLUSH)
    # Muzzle, nose, and a perfectly straight, unbothered mouth.
    cv.ellipse(512, 452, 94, 64, CREAM)
    cv.ellipse(512, 424, 36, 25, NOSE)
    cv.ellipse(500, 416, 12, 7, (150, 112, 100))
    cv.line(512, 446, 512, 474, 6, INK)
    cv.line(476, 480, 548, 480, 7, INK)
    # Eyes glancing sideways: pupils pushed to one side.
    for cx in (444, 580):
        cv.ellipse(cx, 362, 31, 35, (255, 252, 246))
        cv.circle(cx + 14, 364, 15, INK)
        cv.circle(cx + 19, 357, 5, (255, 255, 255))
        cv.arc(cx, 356, 33, 36, 195, 345, 7, GOLD_DARK)  # upper lid
    # Raised brows: who, me?
    cv.arc(444, 330, 40, 26, 205, 335, 9, EAR)
    cv.arc(580, 330, 40, 26, 205, 335, 9, EAR)


def scatter_fluff(cv, rng):
    # Airborne puffs, kept clear of the face so the expression reads.
    placed = 0
    while placed < 34:
        x = rng.uniform(56, 968)
        y = rng.uniform(60, 700)
        if ((x - 512) / 245) ** 2 + ((y - 390) / 225) ** 2 < 1:
            continue  # never cover the face
        fluff_cluster(cv, rng, x, y, rng.uniform(15, 32))
        placed += 1
    # Puffs resting on the sofa back, arms and intact cushions.
    for x, y, s in [(150, 420, 30), (874, 420, 30), (250, 640, 34),
                    (774, 640, 34), (154, 548, 34), (870, 548, 34),
                    (150, 700, 28), (874, 700, 28), (272, 716, 34),
                    (752, 636, 32), (232, 812, 30), (792, 812, 30)]:
        fluff_cluster(cv, rng, x, y, s)
    # A generous drift on the rug and floor.
    for _ in range(26):
        x = rng.uniform(70, 954)
        y = rng.uniform(896, 982)
        fluff_cluster(cv, rng, x, y, rng.uniform(16, 36))


def draw_scene():
    rng = random.Random(SEED)
    cv = Canvas(SIZE)
    draw_room(cv)
    draw_picture_frame(cv)
    draw_sofa_back(cv)
    draw_seat_cushions(cv)
    # Stuffing mounded behind the dog before it sits down in it.
    for x, y, s in [(404, 668, 52), (620, 668, 52), (452, 630, 44),
                    (572, 630, 44), (512, 612, 40)]:
        fluff_cluster(cv, rng, x, y, s)
    # Torn flaps sit behind the dog, which is planted squarely in the
    # wreckage; drawing them over it would hide its front legs and paws.
    draw_torn_flaps(cv)
    draw_dog(cv)
    draw_arms(cv)
    draw_foreground_tear(cv, rng)
    scatter_fluff(cv, rng)
    # Foreground drifts spilling over the seat front, clear of the paws.
    for x, y, s in [(300, 838, 40), (724, 838, 40), (326, 918, 34),
                    (698, 918, 34)]:
        fluff_cluster(cv, rng, x, y, s)
    # The giveaways: a tuft balanced on the head, a dot on the nose.
    fluff_cluster(cv, rng, 494, 222, 38)
    fluff_cluster(cv, rng, 534, 216, 34)
    fluff_cluster(cv, rng, 543, 412, 19)
    return cv


def main():
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output")
    output_dir.mkdir(parents=True, exist_ok=True)
    png = draw_scene().to_png_bytes()
    (output_dir / "picture.png").write_bytes(png)
    print(f"picture.png: {SIZE}x{SIZE}, {len(png)} bytes")


if __name__ == "__main__":
    main()
