"""The drawings of the three characters: Touge (a Japanese mecha helmet), Akshaya (a spider
hero's mask) and Thor (a Norse winged helmet). All of them are original designs.

`python scripts/make_helmet.py` writes them out for everything that shows them: the floating robot
(desktop/src/robot/helmet.rs, amrit/robot/helmet.py), the opening and the phone (helmet.js, two
equal copies), the window's logos and backdrops (*.svg) and the Android icon. Change plates and
colours here, never in those files. tests/test_helmet.py fails when they are out of date.

Plates are drawn in a 1024 box, the left half only: `both` mirrors a plate to the right, `mid`
closes a plate over the middle line. Units in the output: 0,0 is the middle of the head, about 65
wide and 76 high. Every character fills the same parts and slots, so the robot, the opening and
the phone need no code of their own for a new one, apart from what it throws (`shot`).
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from amrit.naming import CHARACTERS  # noqa: E402

SCALE, CX, CY = 0.096, 512, 513
# groups fly in one after another in the opening; "eyes" marks where visor glass and eyes go
PARTS = ("base", "ears", "dome", "crest", "glass", "brow", "cheeks", "mask", "chin")

plates: list[tuple[str, str, float, tuple]] = []      # part, colour, line width (0 = filled), points
WHO: dict[str, dict] = {}


def pts(text):
    return [tuple(float(v) for v in xy.split(",")) for xy in text.split()]


def flip(p):
    return [(2 * CX - x, y) for x, y in p]


def both(part, col, text, width=0.0, right=None):
    p = pts(text)
    plates.append((part, col, width, p))
    plates.append((part, right or col, width, flip(p)))


def mid(part, col, text, width=0.0):
    p = pts(text)
    plates.append((part, col, width, p + flip(p)[::-1]))


def character(id_, **look):
    """Finish the character whose plates were just drawn."""
    WHO[id_] = {"plates": list(plates), **look}
    plates.clear()


# ---- Touge -------------------------------------------------------------------------------

# the dark frame everything sits on
mid("base", "K", "512,108 428,112 392,144 290,204 236,292 212,382 172,408 162,510 178,620 226,664 240,712 322,820 410,876 456,920 512,920")
# ear pods
both("ears", "W", "206,400 236,384 232,640 196,592 178,508 182,430", right="S")
both("ears", "R", "199,424 211,416 212,606 200,584 192,508")
both("ears", "C", "222,404 262,404 262,600 232,622 218,560")
both("ears", "K", "232,478 252,474", 7)
both("ears", "K", "232,502 252,498", 7)
both("ears", "K", "232,526 252,522", 7)
both("ears", "K", "233,550 252,546", 7)
# dome: carbon, white side, red shoulder, and the white forehead between carbon bands
mid("dome", "C", "512,150 400,156 300,214 250,300 224,390 238,424 300,376 420,440 512,440")
both("dome", "W", "296,222 252,300 276,388 316,374 304,300", right="S")
both("dome", "R", "250,310 228,384 236,416 268,392")
both("dome", "K", "316,276 344,258", 8)
both("dome", "K", "317,292 345,274", 8)
both("dome", "K", "319,308 346,290", 8)
mid("dome", "W", "512,270 424,270 404,160 360,182 372,300 402,424 460,450 512,450")
both("dome", "R", "360,182 404,160 414,228 364,250")
both("dome", "K", "388,352 416,366", 7)
both("dome", "K", "390,370 417,384", 7)
# crest
mid("crest", "K", "512,114 432,118 400,154 414,282 452,304 512,304")
mid("crest", "L", "512,122 436,126 408,157 420,224 450,226 460,212 512,212")
mid("crest", "C", "512,212 460,212 450,226 420,224 422,276 455,294 512,294")
mid("crest", "K", "512,234 456,234 442,270 512,270")
for x in (464, 482, 500):
    both("crest", "R", f"{x},244 {x},260", 7)
# the pass, 峠, on the forehead
STROKES = [pts(t) for t in (
    "460,336 460,402 502,402", "502,336 502,402", "481,322 481,402", "540,320 540,360", "540,340 564,340",
    "514,361 570,361", "524,384 562,384", "543,384 543,432", "546,402 566,414")]
plates += [("dome", "K", 10, t) for t in STROKES]
# brow over the visor
mid("brow", "K", "512,450 458,452 432,424 290,370 226,424 234,472 300,476 428,508 470,554 512,554")
mid("brow", "C", "512,462 454,464 426,434 292,381 238,428 243,462 302,466 434,499 474,544 512,544")
both("brow", "R", "338,400 388,420 414,490 362,477")
both("brow", "W", "314,391 328,396 352,474 338,471", right="S")
both("brow", "L", "262,424 262,438", 12)
# cheeks
both("cheeks", "W", "238,574 312,626 392,690 356,712 350,796 262,690", right="S")
both("cheeks", "R", "240,600 306,646 298,702 256,668")
both("cheeks", "S", "268,704 306,718 344,806 330,804 284,756")
both("cheeks", "R", "288,752 330,784 336,808 326,806")
both("cheeks", "C", "364,716 402,716 424,850 408,856 362,806")
for y in (738, 760, 782, 804, 826):
    both("cheeks", "K", f"{372 + (y - 738) // 6},{y} {398 + (y - 738) // 7},{y + 8}", 8)
# breathing mask
mid("mask", "K", "512,612 466,615 376,640 388,706 420,806 462,830 486,794 512,794")
mid("mask", "W", "512,622 470,625 388,648 398,704 428,796 456,816 480,780 512,780")
both("mask", "S", "388,648 398,704 428,796 440,804 424,700 410,660")
mid("mask", "K", "458,694 486,678 512,678", 10)
mid("mask", "K", "462,726 488,710 512,710", 10)
both("mask", "K", "404,676 414,686", 9)
# chin
mid("chin", "K", "512,786 482,786 424,848 430,884 460,918 512,918")
mid("chin", "C", "512,796 486,796 434,852 440,880 465,908 512,908")
mid("chin", "K", "512,832 492,832 470,894 512,894")
for y, w in ((848, 14), (864, 20), (880, 26)):
    mid("chin", "L", f"{512 - w},{y} 512,{y}", 6)

VISOR = pts("270,462 300,472 428,504 470,550 512,550")
VISOR = VISOR + flip(VISOR)[::-1] + flip(pts("270,560 310,600 396,646 466,622 512,616")) + pts("512,616 466,622 396,646 310,600 270,560")
HUD = pts("382,506 306,488 322,566 336,584 384,606")          # cyan bracket round each eye, left
EYE = pts("344,518 424,538 456,570 436,582 378,572")          # left eye



def bar(a, b, w=5.5):
    """One stroke of the character as a box with square ends, in a 1000 box."""
    n = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** .5
    ux, uy = (b[0] - a[0]) / n * w, (b[1] - a[1]) / n * w
    box = ((a[0] - ux - uy, a[1] - uy + ux), (b[0] + ux - uy, b[1] + uy + ux),
           (b[0] + ux + uy, b[1] + uy - ux), (a[0] - ux + uy, a[1] - uy - ux))
    return [(round((x - 515) * 8 + 500, 1), round((y - 376) * 8 + 500, 1)) for x, y in box]


def ngon(n, r, turn=0.0, squash=1.0):
    return [(round(r * math.cos(turn + math.tau * i / n), 2), round(r * squash * math.sin(turn + math.tau * i / n), 2))
            for i in range(n)]


def glove(plate, shade, cuff, line):
    """Back of the hand in hand units (fingers point up): plate, its darker half, cuff, lit line."""
    return [(plate, 0, [(-6.4, -3), (6.4, -3), (6.8, 3.6), (4.2, 8), (-4.2, 8), (-6.8, 3.6)]),
            (shade, 0, [(0, -3), (6.4, -3), (6.8, 3.6), (4.2, 8), (0, 8)]),
            (line, 1.3, [(-3.2, 1.8), (3.2, 1.8)]),
            (line, 0, [(-7.3, 6.7), (7.3, 6.7), (8.3, 13.9), (-8.3, 13.9)]),
            (cuff, 0, [(-6.4, 7.6), (6.4, 7.6), (7.4, 13), (-7.4, 13)]),
            ("glow", 1.4, [(-5, 10.4), (5, 10.4)])]


# Shared slots. `mark` is in a 1000 box, `sign` a unit shape, `back` lies on the disc behind the
# head and `hand` on the hand, both in robot units. `behind` is held in the hand. `glow`: idle,
# listening, thinking, working, needs_you, happy, worried, asleep.
character(
    "touge",
    colors={"W": "#F4F4F0", "S": "#D3D8DA", "C": "#333B42", "D": "#1B2227", "L": "#525C64", "R": "#D63A3F", "K": "#090D10"},
    accent="#37D5E3", warm="#FFB02E", light="#F4F4F0", slate="#141C22", steel="#8D99A1", ink="#090D10",
    hot="#FFCD78", deep="#0E5870", glass=("#061014", "#123E48"), tile="#121A20", void="#0E151A", wall=("#3A5C6A", "#20323C"),
    glow=("#FFB02E", "#5DF2C8", "#BFEFFF", "#37D5E3", "#FF8A1F", "#FFE08A", "#FF6B4A", "#66747D"),
    visor=VISOR, hud=HUD, hud_pen=("#37D5E3", .95), eye=EYE, shot="road",
    mark=[bar(a, b) for t in STROKES for a, b in zip(t, t[1:])],
    sign=[(0, -1), (1, 0), (0, 1), (-1, 0)],
    back=[("#8D99A1", 0, [(s * 42 - 3.9 + x, -3.9 + y), (s * 42 - 1.3 + x, -3.9 + y), (s * 42 - 1.3 + x, -1.3 + y), (s * 42 - 3.9 + x, -1.3 + y)])
          for s in (-1, 1) for i in range(0, 9, 2) for x, y in [(i % 3 * 2.6, i // 3 * 2.6)]],
    fingers=(8, 9.6, 9.2, 7.4), finger="#525C64", behind=[], hand=glove("#F4F4F0", "#D3D8DA", "#333B42", "#090D10"))

# ---- Akshaya -----------------------------------------------------------------------------

MASK = pts("512,122 424,130 338,166 270,232 232,322 222,430 236,538 270,636 326,736 398,822 456,868 512,882")
mid("base", "K", "512,106 418,114 326,152 254,222 214,316 204,430 218,544 254,646 312,748 388,838 450,886 512,900")
plates.append(("dome", "R", 0.0, MASK + flip(MASK)[::-1]))
plates.append(("dome", "D", 0.0, flip(MASK)))
# night-blue armour at the temples and jaw
both("ears", "K", "190,390 226,330 244,470 236,600 206,560")
both("ears", "B", "200,396 222,360 232,470 228,570 212,548", right="N")
both("dome", "B", "338,166 270,232 232,322 222,430 236,538 262,520 256,430 270,340 312,262 376,204", right="N")
# below the eyes the mask is armour, not cloth
both("dome", "B", "240,556 330,628 420,676 470,640 512,640 512,882 456,868 398,822 326,736 270,636", right="N")
both("dome", "R", "262,600 330,650 392,684 410,760 372,744 306,676", right="D")
both("dome", "K", "262,600 330,650 392,684 410,760 372,744 306,676 262,600", 6)
mid("dome", "K", "236,548 330,624 420,672 470,636 512,636", 9)
both("dome", "K", "376,204 312,262 270,340 256,430 262,520 236,538", 7)
# the web: spokes from the nose bridge to the rim, and threads that sag between them
HUB = (512, 566)


def rim(angle):
    """Where a spoke from the hub meets the red part of the mask."""
    x, y = math.cos(angle), math.sin(angle)
    edge = pts("512,122 440,128 376,204 312,262 270,340 256,430 262,520 240,556 330,624 420,672 470,636 512,636")
    for (ax, ay), (bx, by) in zip(edge, edge[1:]):
        ex, ey = bx - ax, by - ay
        det = ex * y - ey * x
        if abs(det) < 1e-9:
            continue
        t = (ex * (HUB[1] - ay) - ey * (HUB[0] - ax)) / -det
        u = (x * (HUB[1] - ay) - y * (HUB[0] - ax)) / -det
        if t > 0 and -1e-6 <= u <= 1 + 1e-6:
            return t
    return 0


SPOKES = [math.radians(v) for v in (150, 172, 196, 218, 240, 256, 270)]
RIM = [rim(v) for v in SPOKES]
for v, r in list(zip(SPOKES, RIM))[:-1]:
    both("crest", "K", f"{HUB[0]},{HUB[1]} {HUB[0] + r * math.cos(v):.0f},{HUB[1] + r * math.sin(v):.0f}", 5)
mid("crest", "K", "512,122 512,636", 5)
for f in (.2, .4, .6, .8):
    thread = []
    for i, (v, r) in enumerate(zip(SPOKES, RIM)):
        thread.append((HUB[0] + f * r * math.cos(v), HUB[1] + f * r * math.sin(v)))
        if i + 1 < len(SPOKES):
            m, q = (v + SPOKES[i + 1]) / 2, (r + RIM[i + 1]) / 2 * f * .9
            thread.append((HUB[0] + q * math.cos(m), HUB[1] + q * math.sin(m)))
    both("crest", "K", " ".join(f"{x:.0f},{y:.0f}" for x, y in thread), 4.5)
# lens frames go in the visor slot: one shape per eye, joined by a line without width
LENS = pts("262,430 340,446 430,508 494,610 474,646 396,652 318,612 274,540")
# the spider on the forehead, and a silver jaw piece
SPIDER = [pts(t) for t in ("512,214 498,232 500,256 512,268 524,256 526,232", "512,264 494,286 496,330 512,356 528,330 530,286")]
LEGS = [pts(t) for t in ("502,262 474,236 470,196", "500,274 462,262 440,226", "500,290 462,304 446,346", "502,300 480,330 478,380")]
for t in SPIDER:
    plates.append(("brow", "W", 0.0, t))
for t in LEGS:
    both("brow", "W", " ".join(f"{x:g},{y:g}" for x, y in t), 8)
mid("mask", "K", "512,690 474,694 446,730 442,810 470,868 512,880")
mid("mask", "S", "512,700 479,704 456,735 452,806 476,858 512,869")
both("mask", "W", "512,700 479,704 456,735 455,764 512,752", right="S")
for y in (776, 800, 824):
    mid("chin", "K", f"{476 + (y - 776) // 5},{y} 512,{y + 8}", 7)


def web(r0, r1, spokes, rings):
    """Lines of a round web around 0,0."""
    out = [[(round(r0 * math.cos(a), 2), round(r0 * math.sin(a), 2)), (round(r1 * math.cos(a), 2), round(r1 * math.sin(a), 2))]
           for a in (math.tau * i / spokes for i in range(spokes))]
    for r in rings:
        out.append([(round(r * q * math.cos(a), 2), round(r * q * math.sin(a), 2))
                    for i in range(spokes * 2 + 1) for a, q in [(math.pi * i / spokes, .92 if i % 2 else 1)]])
    return out


def spider_mark():
    big = lambda p: [(round((x - 512) * 5.2 + 500, 1), round((y - 288) * 5.2 + 500, 1)) for x, y in p]
    out = [big(t) for t in SPIDER]
    for leg in LEGS:
        for t in (leg, flip(leg)):
            for a, b in zip(t, t[1:]):
                box = bar(a, b, 4.2)
                out.append([(round(((x - 500) / 8 + 515 - 512) * 5.2 + 500, 1), round(((y - 500) / 8 + 376 - 288) * 5.2 + 500, 1)) for x, y in box])
    return out


character(
    "akshaya",
    colors={"W": "#F4F6FF", "S": "#C9D0E4", "R": "#E02A47", "D": "#B81C38", "B": "#2B4FC2", "N": "#1F3A94", "K": "#0C0A1C"},
    accent="#FF5C78", warm="#FFC94D", light="#F4F6FF", slate="#111733", steel="#7E8BB8", ink="#0C0A1C",
    hot="#FFD9E0", deep="#24409E", glass=("#0C0A1C", "#0C0A1C"), tile="#0F1430", void="#0B0F24", wall=("#3A55B4", "#222F6E"),
    glow=("#F4F6FF", "#FFB3C1", "#A9C1FF", "#FF5C78", "#FFC94D", "#FFFFFF", "#FF9A3D", "#6A75A0"),
    visor=LENS + flip(LENS) + LENS[:1], hud=pts("282,532 326,602 398,640 464,634"), hud_pen=("#FF5C78", .6),
    eye=pts("286,456 344,466 418,522 468,608 398,630 330,594 294,532"), shot="web",
    mark=spider_mark(), sign=ngon(8, 1, math.pi / 8),
    back=[("#F4F6FF", .55, p) for p in web(6, 44, 12, (16, 26, 35, 43))],
    fingers=(8, 9.6, 9.2, 7.4), finger="#D02640", behind=[], hand=glove("#E02A47", "#B81C38", "#2B4FC2", "#0C0A1C"))

# ---- Thor --------------------------------------------------------------------------------

# the wings: long feathers, the lowest in front
for tone, dark, t in (("W", "S", "262,372 206,330 150,226 96,60 60,150 74,262 128,362 214,426"),
                      ("S", "T", "258,398 196,372 124,300 48,206 44,296 82,378 146,440 220,452"),
                      ("W", "S", "256,424 196,414 126,372 58,316 72,392 118,450 176,480 232,476")):
    both("ears", "K", t, 16)
    both("ears", tone, t, right=dark)
both("ears", "T", "206,352 142,262 92,140", 6)
both("ears", "T", "196,396 122,340 66,268", 6)
both("ears", "T", "200,444 138,414 88,366", 6)
# head and beard lie on one dark shape
mid("base", "K", "512,86 420,96 326,140 262,208 226,300 218,420 226,520 246,640 268,760 330,868 420,940 512,972")
# dome: steel with a gold ridge
mid("dome", "C", "512,100 424,110 336,152 274,218 240,304 234,420 512,420")
plates.append(("dome", "G", 0.0, flip(pts("512,100 424,110 336,152 274,218 240,304 234,420 512,420"))))
both("dome", "H", "424,122 348,160 292,222 262,304 256,380 290,380 300,300 334,226 392,166", right="C")
both("dome", "D", "424,110 392,180 372,280 366,420", 8)
mid("crest", "K", "512,84 470,88 462,420 512,420")
mid("crest", "A", "512,94 480,97 474,420 512,420")
mid("crest", "O", "512,94 498,95 496,420 512,420")
FACE = pts("512,430 236,430 240,540 262,660 380,690 512,700")
VEYE = pts("292,506 372,512 446,548 460,572 392,578 322,558")
# red beard, moustache over it, one braid
mid("mask", "K", "512,640 420,650 330,640 248,600 256,700 276,770 338,866 424,936 512,962")
mid("mask", "B", "512,652 420,662 330,654 260,622 268,700 288,764 346,856 428,924 512,948")
both("mask", "E", "262,628 330,658 372,720 390,800 428,924 346,856 288,764 268,700", right="B")
both("mask", "F", "312,684 342,772 392,860", 8)
both("mask", "F", "366,712 396,800 440,900", 8)
both("mask", "F", "430,740 446,820 474,910", 8)
mid("chin", "K", "512,656 456,650 384,684 330,762 408,752 470,722 512,716")
mid("chin", "E", "512,666 460,661 394,692 352,748 408,740 464,712 512,706")
both("chin", "F", "492,682 440,694 392,726", 6)
mid("chin", "K", "512,846 478,850 472,896 484,966 512,984")
mid("chin", "E", "512,850 486,852 482,892 492,960 512,972")
mid("chin", "A", "512,872 478,872 478,900 512,900")
# brow band with a nose guard, cheek guards, and the bosses the wings sit on
mid("brow", "K", "512,366 236,376 222,456 330,462 430,478 476,530 482,664 512,690")
mid("brow", "A", "512,378 246,388 234,446 332,450 438,468 487,524 493,656 512,674")
mid("brow", "O", "512,378 246,388 243,404 512,396")
for x in (276, 316, 356, 396, 436):
    both("brow", "K", f"{x},412 {x + 12},424 {x},436", 5)
mid("brow", "K", "500,430 512,418", 5)
mid("brow", "K", "500,452 512,464", 5)
both("cheeks", "K", "222,440 292,452 292,560 320,660 296,740 252,660 226,560")
both("cheeks", "C", "232,452 282,460 282,562 308,660 294,714 262,654 236,558", right="G")
both("cheeks", "A", "276,462 276,562 302,658", 9)
for r, tone in ((50, "K"), (41, "A"), (26, "K"), (17, "P")):
    both("cheeks", tone, " ".join(f"{236 + r * math.cos(a):.0f},{408 + r * math.sin(a):.0f}" for a in (math.tau * i / 12 for i in range(12))))


def rune():
    """Thurisaz, the rune for "th", which is also named after him."""
    k = lambda a, b: bar(a, b, 6.5)
    return [k((492, 326), (492, 426)), k((492, 350), (530, 376)), k((530, 376), (492, 402))]


HAMMER = [("#0D1220", 0, [(-2.7, 15), (-2.7, -14), (2.7, -14), (2.7, 15)]), ("#7A4A2C", 0, [(-1.7, 14), (-1.7, -14), (1.7, -14), (1.7, 14)]),
          ("#0D1220", 0, [(-11.4, -14), (-12.6, -16.4), (-12.6, -24.6), (-11.4, -27), (11.4, -27), (12.6, -24.6), (12.6, -16.4), (11.4, -14)]),
          ("#A9B4C6", 0, [(-10.8, -15), (-11.6, -16.8), (-11.6, -24.2), (-10.8, -26), (10.8, -26), (11.6, -24.2), (11.6, -16.8), (10.8, -15)]),
          ("#7F8BA0", 0, [(-10.8, -15), (-11.6, -16.8), (-11.6, -19), (11.6, -19), (11.6, -16.8), (10.8, -15)]),
          ("#E8BC55", 1.2, [(-8.2, -15), (-8.2, -26)]), ("#E8BC55", 1.2, [(8.2, -15), (8.2, -26)]),
          ("glow", 1.1, [(-3, -18.2), (0, -23), (3, -18.2), (-3, -18.2)])]
character(
    "thor",
    colors={"W": "#F1F4FA", "S": "#CBD4E2", "T": "#97A4B8", "C": "#8E9BB0", "G": "#707D93", "H": "#B9C4D6", "D": "#465169", "A": "#E8BC55",
            "O": "#FFE29A", "B": "#A8482A", "E": "#D0683A", "F": "#74301F", "P": "#8CD0FF", "K": "#0D1220"},
    accent="#6FBCFF", warm="#F2C14E", light="#F1F4FA", slate="#161D31", steel="#8794AE", ink="#0D1220",
    hot="#E3F1FF", deep="#2A4C9C", glass=("#0A0E1A", "#1B2B52"), tile="#141B2E", void="#101628", wall=("#4A5F9C", "#2A3560"),
    glow=("#8CD0FF", "#A6F4FF", "#D9E6FF", "#5FB0FF", "#F2C14E", "#FFEFB8", "#FF8A5C", "#66718A"),
    visor=FACE + flip(FACE)[::-1], hud=pts("300,600 372,612 450,604"), hud_pen=("#6FBCFF", .6), eye=VEYE, shot="bolt",
    mark=rune(), sign=ngon(20, 1),
    back=[("#E8BC55", .9, [(round(r * math.cos(a + o), 2), round(r * math.sin(a + o), 2)) for r, o in ((37.5, -.07), (42, 0), (37.5, .07))])
          for a in (math.tau * i / 16 for i in range(16))] + [("#8794AE", .6, ngon(48, 36) + [(36, 0)])],
    fingers=(3.6, 4, 3.9, 3.4), finger="#6B4630", behind=HAMMER, hand=glove("#8E9BB0", "#707D93", "#E8BC55", "#0D1220"))


def unit(p):
    return [(round((x - CX) * SCALE, 2), round((y - CY) * SCALE, 2)) for x, y in p]


def scaled(who):
    """Every plate in output units, in drawing order."""
    order = {n: i for i, n in enumerate(PARTS)}
    return [(order[part], who["colors"][col], round(w * SCALE, 2), unit(p))
            for part, col, w, p in sorted(who["plates"], key=lambda q: order[q[0]])]


def eye_at(who):
    """The middle of the left eye: it turns, narrows and glows about this point."""
    e = unit(who["eye"])
    x, y = [a for a, _ in e], [b for _, b in e]
    return round((min(x) + max(x)) / 2, 1), round((min(y) + max(y)) / 2, 1)


# the wordmark, drawn in letters 700 high like road markings: the gap is 44
LETTERS = {
    "A": (330, "M104 0H226a104 104 0 0 1 104 104V700H214V452H116V700H0V104a104 104 0 0 1 104 -104ZM138 116a22 22 0 0 0 -22 22V336H214V138a22 22 0 0 0 -22 -22Z"),
    "E": (292, "M0 0H223L292 116H116V304H188L248 404H116V584H292L223 700H0Z"),
    "G": (330, "M104 0H226a104 104 0 0 1 104 104V212L214 143V138a22 22 0 0 0 -22 -22H138a22 22 0 0 0 -22 22V562a22 22 0 0 0 22 22H192a22 22 0 0 0 22 -22V414H167V322H330V596a104 104 0 0 1 -104 104H104a104 104 0 0 1 -104 -104V104a104 104 0 0 1 104 -104Z"),
    "H": (330, "M0 0H116V292H214V0H330V700H214V408H116V700H0Z"),
    "K": (344, "M0 0H116V264L212 0H334L218 330L344 700H220L134 424L116 474V700H0Z"),
    "O": (330, "M104 0H226a104 104 0 0 1 104 104V596a104 104 0 0 1 -104 104H104a104 104 0 0 1 -104 -104V104a104 104 0 0 1 104 -104ZM138 116a22 22 0 0 0 -22 22V562a22 22 0 0 0 22 22H192a22 22 0 0 0 22 -22V138a22 22 0 0 0 -22 -22Z"),
    "R": (336, "M0 0H226a104 104 0 0 1 104 104V316a104 104 0 0 1 -62 95L336 700H214L156 420H116V700H0ZM116 116V304H192a22 22 0 0 0 22 -22V138a22 22 0 0 0 -22 -22Z"),
    "S": (330, "M104 0H261L330 116H138a22 22 0 0 0 -22 22V270a22 22 0 0 0 22 22H226a104 104 0 0 1 104 104V596a104 104 0 0 1 -104 104H69L0 584H192a22 22 0 0 0 22 -22V430a22 22 0 0 0 -22 -22H104a104 104 0 0 1 -104 -104V104a104 104 0 0 1 104 -104Z"),
    "T": (356, "M69 0H287L356 116H236V700H120V116H0Z"),
    "U": (330, "M0 0H116V562a22 22 0 0 0 22 22H192a22 22 0 0 0 22 -22V0H330V596a104 104 0 0 1 -104 104H104a104 104 0 0 1 -104 -104Z"),
    "Y": (348, "M0 0H124L174 236L224 0H348L232 428V700H116V428Z"),
}


def word(name):
    """[[letter path, x], ...] and the width."""
    x, out = 0, []
    for ch in name.upper():
        out.append([LETTERS[ch][1], x])
        x += LETTERS[ch][0] + 44
    return out, x - 44


HEAD = "Written by scripts/make_helmet.py: change the plates there."
COLOUR_KEYS = ("accent", "warm", "light", "slate", "steel", "ink", "hot", "deep", "finger")
SHOTS = {"road": "Road", "web": "Web", "bolt": "Bolt"}


def rust():
    f = lambda v: repr(float(v))
    tup = lambda p: "&[" + ", ".join(f"({f(x)}, {f(y)})" for x, y in p) + "]"
    lines = lambda rows: "&[" + ", ".join(f'("{c}", {f(w)}, {tup(p)})' for c, w, p in rows) + "]"
    out = [f"//! {HEAD}", "", "use super::gfx::P;", "",
           "/// part (index into the drawing order), colour, line width (0 = filled), points",
           "pub type Plate = (u8, &'static str, f32, &'static [P]);",
           "/// colour (or \"glow\", the mood's), line width (0 = filled), points",
           "pub type Shape = (&'static str, f32, &'static [P]);",
           f"pub const GLASS: u8 = {PARTS.index('glass')}; // visor glass and eyes go before parts above this", "",
           "#[derive(Clone, Copy, PartialEq, Debug)]", "pub enum Shot {", *[f"    {v}," for v in SHOTS.values()], "}", "",
           "pub struct Look {", "    pub id: &'static str,", "    pub name: &'static str,", "    pub caps: &'static str,", "    pub call: &'static str,",
           *[f"    pub {k}: &'static str," for k in COLOUR_KEYS],
           "    /// idle, listening, thinking, working, needs_you, happy, worried, asleep", "    pub glow: [&'static str; 8],",
           "    pub glass: [&'static str; 2],", "    pub plates: &'static [Plate],", "    pub visor: &'static [P],", "    pub hud: &'static [P],",
           "    pub hud_pen: (&'static str, f32),", "    pub eye: &'static [P],", "    pub eye_at: P,", "    pub mark: &'static [&'static [P]],",
           "    pub sign: &'static [P],", "    pub back: &'static [Shape],", "    pub fingers: [f32; 4],", "    pub behind: &'static [Shape],",
           "    pub hand: &'static [Shape],", "    pub shot: Shot,", "}", "", "pub const LOOKS: &[Look] = &["]
    for id_, w in WHO.items():
        c, e = CHARACTERS[id_], eye_at(w)
        out += ["    Look {", f'        id: "{id_}", name: "{c.name}", caps: "{c.name.upper()}", call: "{c.call}",',
                "        " + " ".join(f'{k}: "{w[k]}",' for k in COLOUR_KEYS),
                "        glow: [" + ", ".join(f'"{g}"' for g in w["glow"]) + "],",
                f'        glass: ["{w["glass"][0]}", "{w["glass"][1]}"],',
                f"        visor: {tup(unit(w['visor']))},", f"        hud: {tup(unit(w['hud']))},",
                f'        hud_pen: ("{w["hud_pen"][0]}", {f(w["hud_pen"][1])}),',
                f"        eye: {tup(unit(w['eye']))},", f"        eye_at: ({f(e[0])}, {f(e[1])}),",
                "        mark: &[" + ", ".join(tup(p) for p in w["mark"]) + "],", f"        sign: {tup(w['sign'])},",
                f"        back: {lines(w['back'])},", f"        fingers: [{', '.join(f(v) for v in w['fingers'])}],",
                f"        behind: {lines(w['behind'])},", f"        hand: {lines(w['hand'])},", f"        shot: Shot::{SHOTS[w['shot']]},",
                "        plates: &[", *[f'            ({a}, "{col}", {f(wide)}, {tup(p)}),' for a, col, wide, p in scaled(w)], "        ],", "    },"]
    return "\n".join(out + ["];", ""])


def python():
    out = [f'"""{HEAD}"""', "", "# ruff: noqa: E501", f"GLASS = {PARTS.index('glass')}",
           "# plates: part, colour, line width (0 = filled), points. back, behind, hand: colour, width, points", "LOOKS = {"]
    t = lambda p: tuple((float(x), float(y)) for x, y in p)
    for id_, w in WHO.items():
        row = {k: w[k] for k in (*COLOUR_KEYS, "glow", "glass", "hud_pen", "shot", "fingers")}
        row |= {"visor": t(unit(w["visor"])), "hud": t(unit(w["hud"])), "eye": t(unit(w["eye"])), "eye_at": eye_at(w),
                "mark": tuple(t(p) for p in w["mark"]), "sign": t(w["sign"])}
        row |= {k: tuple((c, float(wide), t(p)) for c, wide, p in w[k]) for k in ("back", "behind", "hand")}
        out.append(f'    "{id_}": {{')
        out += [f'        "{k}": {v!r},' for k, v in row.items()]
        out += ['        "plates": (', *[f"            {(a, c, wide, t(p))!r}," for a, c, wide, p in scaled(w)], "        ),", "    },"]
    return "\n".join(out + ["}", ""])


def d(p, close):
    return "M" + "L".join(f"{x:g} {y:g}" for x, y in p) + ("Z" if close else "")


JS = """// draws the parts from..to of a character; tone(colour) may change a colour
const paths = (rows) => rows.map((r) => [...r.slice(0, -1), new Path2D(r[r.length - 1])]);
const made = {};
function get(id) {                               // paths are built when a character is first shown
  if (made[id]) return made[id];
  const w = DATA[id], h = { ...w, id, PARTS, GLASS, mark_d: w.MARK, sign_d: w.SIGN };
  for (const k of ["VISOR", "HUD", "EYE", "EDGE", "MARK", "SIGN"]) h[k] = new Path2D(w[k]);
  for (const k of ["plates", "back", "behind", "hand"]) h[k] = paths(w[k]);
  h.WORD = new Path2D();
  for (const [p, x] of w.WORD) h.WORD.addPath(new Path2D(p), new DOMMatrix([1, 0, 0, 1, x, 0]));
  h.shapes = (c, rows, tone = (x) => x) => {
    c.lineCap = "butt"; c.lineJoin = "round";
    for (const [col, wide, path] of rows) {
      if (wide) { c.strokeStyle = tone(col); c.lineWidth = wide; c.stroke(path); } else { c.fillStyle = tone(col); c.fill(path); }
    }
  };
  h.draw = (c, from, to, tone) => h.shapes(c, h.plates.filter((p) => p[0] >= from && p[0] <= to).map((p) => p.slice(1)), tone);
  return (made[id] = h);
}
let id = "";
const saved = () => { try { return localStorage.getItem("character"); } catch { return ""; } };
const api = {
  ids: Object.keys(DATA), get,
  get now() { return get(id); },
  // the whole page follows: colours by the data-character attribute, drawings by the event
  use(next) {
    if (!DATA[next] || next === id) return false;
    id = next;
    document.documentElement.dataset.character = id;
    try { localStorage.setItem("character", id); } catch { /* no storage */ }
    window.dispatchEvent(new CustomEvent("character", { detail: id }));
    return true;
  },
};
// __CHARACTER is put in by the laptop app; the opening's frame and previews say it in the address
for (const c of [window.__CHARACTER, new URLSearchParams(location.search).get("character"), saved(), "touge"]) if (!id) api.use(c);
return api;
})();
"""


def js():
    p = lambda rows: [[c, wide, d(q, not wide)] for c, wide, q in rows]
    out = [f"// {HEAD}", '"use strict";', "window.Hero = (() => {", f"const GLASS = {PARTS.index('glass')}, PARTS = {len(PARTS)};", "const DATA = {"]
    for id_, w in WHO.items():
        c, rows = CHARACTERS[id_], scaled(w)
        letters, width = word(c.name)
        row = {"name": c.name, "call": c.call, "tagline": c.tagline, **{k: w[k] for k in (*COLOUR_KEYS, "tile", "void", "wall", "glow", "glass", "hud_pen", "shot", "fingers")},
               "eye_at": eye_at(w), "VISOR": d(unit(w["visor"]), True), "HUD": d(unit(w["hud"]), False), "EYE": d(unit(w["eye"]), True),
               "EDGE": d(next(q for a, _, _, q in rows if a == 0), True), "MARK": "".join(d(q, True) for q in w["mark"]), "SIGN": d(w["sign"], True),
               "WORD": letters, "word_w": width, **{k: p(w[k]) for k in ("back", "behind", "hand")},
               "plates": [[a, col, wide, d(q, not wide)] for a, col, wide, q in rows]}
        out += [f"{id_}: {{"] + [f"  {k}: {json.dumps(v, ensure_ascii=False)}," for k, v in row.items()] + ["},"]
    return "\n".join(out + ["};", JS])


def eyes_flat(w):
    """Visor and awake eyes as plain shapes, for the still pictures."""
    v, h, e = unit(w["visor"]), unit(w["hud"]), unit(w["eye"])
    m = lambda p: [(-x, y) for x, y in p]
    inner = lambda p: [(round(sum(a for a, _ in p) / len(p) * .45 + x * .55, 2),
                        round(sum(b for _, b in p) / len(p) * .45 + y * .55, 2)) for x, y in p]
    line, wide = w["hud_pen"]
    eye, hot = w["glow"][0], "#FFF1C2" if w is WHO["touge"] else "#FFFFFF"
    return [("#0E2B33" if w is WHO["touge"] else w["glass"][1], 0, v), (line, wide, h), (line, wide, m(h)),
            (eye, 0, e), (eye, 0, m(e)), (hot, 0, inner(e)), (hot, 0, m(inner(e)))]


def flat(w):
    g, all_ = PARTS.index("glass"), scaled(w)
    return ([q[1:] for q in all_ if q[0] < g] + eyes_flat(w) + [q[1:] for q in all_ if q[0] > g])


def svg_shapes(shapes):
    return "".join(f'<path d="{d(p, not w)}" ' + (f'fill="none" stroke="{c}" stroke-width="{w:g}"/>' if w else f'fill="{c}"/>')
                   for c, w, p in shapes)


def svg(w):
    box = "-36 -41 72 82" if w["shot"] != "bolt" else "-46 -45 92 92"        # room for the wings
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" stroke-linejoin="round">'
            f"<!-- {HEAD} -->{svg_shapes(flat(w))}</svg>\n")


def badge(size=1024, corner=0.22, w=None):
    """The app icon: the helmet on a slate tile with the ring from the picture."""
    w = w or WHO["touge"]
    r = 50 * 2 * corner
    ring = ('<circle r="43" fill="#1D282F" stroke="#6F7C85" stroke-width=".8"/>'
            f'<path d="M-39.5 -14A42 42 0 0 1 -14 -39.5M39.5 14A42 42 0 0 1 14 39.5" fill="none" stroke="{w["accent"]}" stroke-width="2"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="-50 -50 100 100" stroke-linejoin="round">'
            f'<rect x="-50" y="-50" width="100" height="100" rx="{r:g}" fill="{w["tile"]}"/>{ring}{svg_shapes(w["back"])}{svg_shapes(flat(w))}</svg>')


def android(mono=False):
    """The phone's app icon stays Touge's: Android can't change it while the app runs."""
    rows, w_ = [], WHO["touge"]
    shapes, colors = flat(w_), w_["colors"]
    if mono:            # themed icon: one colour, so only the white and red armour, eyes cut out by gaps
        keep = {colors["W"], colors["S"], colors["R"], colors["L"], "#FFB02E"}
        shapes = [("#FFFFFF", w, p) for c, w, p in shapes if c in keep and not w]
    for c, w, p in shapes:
        paint = (f'android:strokeColor="{c}" android:strokeWidth="{w:g}"' if w else f'android:fillColor="{c}"')
        rows.append(f'        <path {paint} android:pathData="{d(p, not w)}" />')
    return "\n".join(['<?xml version="1.0" encoding="utf-8"?>', f"<!-- {HEAD} -->",
                      '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
                      '    android:width="108dp" android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">',
                      '    <group android:translateX="54" android:translateY="54" android:scaleX="0.8" android:scaleY="0.8">',
                      *rows, "    </group>", "</vector>", ""])


def page(body, stroke):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice" '
            f'fill="none" stroke="{stroke}" stroke-linejoin="round"><!-- {HEAD} -->{body}</svg>\n')


def backdrop_akshaya():
    """Webs spun in two corners, one thread down."""
    out = []
    for cx, cy, r, a0 in ((0, 0, 620, 0), (1600, 900, 700, math.pi)):
        at = lambda k, q, cx=cx, cy=cy, a0=a0: (round(cx + q * math.cos(a0 + math.pi / 2 * k), 1), round(cy + q * math.sin(a0 + math.pi / 2 * k), 1))
        out += [f'<path stroke-opacity=".09" d="{d([(cx, cy), at(i / 6, r * 1.08)], False)}"/>' for i in range(7)]
        for ring in range(1, 8):
            q = r * (ring / 7) ** 1.25
            thread = [at(i / 12, q * (.93 if i % 2 else 1)) for i in range(13)]
            out.append(f'<path stroke-opacity="{.1 - ring * .007:.3f}" d="{d(thread, False)}"/>')
    out.append('<path stroke-opacity=".12" d="M1290 0V210"/>')
    return page("".join(out), "#DCE4FF")


def backdrop_thor():
    """Far lightning and a band of runes."""
    out = [f'<path stroke-width="{w}" stroke-opacity="{a}" d="{t}"/>' for w, a, t in (
        (3, .08, "M1240 0L1190 130L1250 150L1160 320L1215 335L1100 540"), (1.5, .07, "M1190 130L1090 220L1110 260L1010 360"),
        (1.5, .06, "M1215 335L1300 430L1280 480L1370 600"), (2, .06, "M250 900L300 760L250 740L330 600"), (1.2, .05, "M300 760L380 700L370 660L450 590"))]
    for i in range(20):
        x = 40 + i * 80
        t = ("M0 0V40M0 10L16 20L0 30", "M0 0V40M0 0L16 14M0 14L16 28", "M0 40V0L16 12V40", "M8 0V40M0 12L16 4", "M0 0V40M16 0V40M0 14L16 26")[i % 5]
        out.append(f'<path transform="translate({x} 844)" stroke-width="3" stroke-opacity=".05" d="{t}"/>')
    return page("".join(out), "#D8E6FF")


def backdrop():
    """What lies behind the pages: panel seams, rings, speed streaks and a little chequer."""
    ring = lambda x, y, r, a: f'<circle cx="{x}" cy="{y}" r="{r}" stroke-opacity="{a}"/>'
    out = [ring(1240, 330, r, a) for r, a in ((190, .07), (300, .06), (306, .04), (430, .05), (560, .03))]
    out += [ring(260, 820, r, a) for r, a in ((150, .06), (240, .05), (330, .03))]
    out += [f'<path stroke-opacity="{a}" d="{t}"/>' for a, t in (
        (.07, "M0 210H330L390 270H620M0 222H324L384 282H560"), (.06, "M1600 700H1180L1110 770H900M1600 712H1186L1116 782H960"),
        (.05, "M610 900V760L680 690V520M980 0V90L920 150V300"), (.06, "M40 40H170L200 70M1560 860H1430L1400 830"))]
    out += [f'<path stroke-width="3" stroke-opacity="{a}" d="M{x} {y}l{n} {-n}"/>' for x, y, n, a in (
        (1010, 560, 90, .05), (1040, 570, 150, .04), (1430, 180, 110, .05), (90, 690, 80, .05), (410, 770, 120, .04))]
    for x, y in ((1500, 60), (60, 780), (760, 40)):
        out += [f'<path stroke="none" fill="#DCE6EA" fill-opacity=".05" d="M{x + 14 * i} {y + 14 * j}h14v14h-14z"/>'
                for i in range(5) for j in range(3) if (i + j) % 2 == 0]
    return page("".join(out), "#DCE6EA")


def files():
    www, ui = ROOT / "android/app/src/main/assets/www", ROOT / "amrit/robot/ui"
    res = ROOT / "android/app/src/main/res/drawable"
    out = {ROOT / "desktop/src/robot/helmet.rs": rust(), ROOT / "amrit/robot/helmet.py": python(),
           ui / "helmet.js": js(), www / "helmet.js": js(),
           res / "ic_launcher_foreground.xml": android(), res / "ic_launcher_monochrome.xml": android(True)}
    behind = {"touge": backdrop, "akshaya": backdrop_akshaya, "thor": backdrop_thor}
    for id_, w in WHO.items():
        for folder in (ui, www):
            out[folder / f"logo-{id_}.svg"] = svg(w)
            out[folder / f"backdrop-{id_}.svg"] = behind[id_]()
    return out


def icons():
    """desktop/icons: needs PySide6 and Pillow."""
    from io import BytesIO

    from PIL import Image
    from PySide6.QtCore import QBuffer, QByteArray
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    app = QGuiApplication.instance() or QGuiApplication([])
    img = QImage(1024, 1024, QImage.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(badge().encode())).render(p)
    p.end()
    buf = QBuffer()
    buf.open(QBuffer.ReadWrite)
    img.save(buf, "PNG")
    big = Image.open(BytesIO(bytes(buf.data())))
    out = ROOT / "desktop/icons"
    big.resize((512, 512), Image.LANCZOS).save(out / "icon.png")
    big.resize((32, 32), Image.LANCZOS).save(out / "32x32.png")
    big.resize((256, 256), Image.LANCZOS).save(out / "icon.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
    del app


if __name__ == "__main__":
    for path, text in files().items():
        path.write_text(text, encoding="utf-8", newline="\n")
    if "--icons" in sys.argv:
        icons()
