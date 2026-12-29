"""The one drawing of Touge: a Japanese mecha helmet in white armour.

`python scripts/make_helmet.py` writes it out for everything that shows it: the floating robot
(desktop/src/robot/helmet.rs, amrit/robot/helmet.py), the opening and the phone (helmet.js, two
equal copies), the window's logo (logo.svg) and the Android icon. Change the plates here, never in
those files. tests/test_helmet.py fails when they are out of date.

Plates are drawn in a 1024 box, the left half only: `both` mirrors a plate to the right, `mid`
closes a plate over the middle line. Units in the output: 0,0 is the middle of the head, about 65
wide and 76 high.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCALE, CX, CY = 0.096, 512, 513
COLORS = {
    "W": "#F4F4F0", "S": "#D3D8DA", "C": "#333B42", "D": "#1B2227", "L": "#525C64",
    "R": "#D63A3F", "K": "#090D10",
}
# groups fly in one after another in the opening; "eyes" marks where visor glass and eyes go
PARTS = ("base", "ears", "dome", "crest", "glass", "brow", "cheeks", "mask", "chin")

plates: list[tuple[str, str, float, tuple]] = []      # part, colour, line width (0 = filled), points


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


KANJI = [bar(a, b) for t in STROKES for a, b in zip(t, t[1:])]      # on road signs and by the name


def unit(p):
    return [(round((x - CX) * SCALE, 2), round((y - CY) * SCALE, 2)) for x, y in p]


def scaled():
    """Every plate in output units, in drawing order."""
    order = {n: i for i, n in enumerate(PARTS)}
    return [(part, col, round(w * SCALE, 2), unit(p))
            for part, col, w, p in sorted(plates, key=lambda q: order[q[0]])]


HEAD = "Written by scripts/make_helmet.py: change the plates there."


def rust():
    out = [f"//! {HEAD}", "", "use super::gfx::P;", "",
           "/// part (index into the drawing order), colour, line width (0 = filled), points",
           "pub type Plate = (u8, &'static str, f32, &'static [P]);",
           f"pub const GLASS: u8 = {PARTS.index('glass')}; // visor glass and eyes go before parts above this"]
    tup = lambda p: ", ".join(f"({x!r}, {y!r})" for x, y in p)
    for name, p in (("VISOR", VISOR), ("HUD", HUD), ("EYE", EYE)):
        out.append(f"pub const {name}: &[P] = &[{tup(unit(p))}];")
    out.append("pub const KANJI: &[&[P]] = &[" + ", ".join(f"&[{tup(p)}]" for p in KANJI) + "];")
    out.append("pub const PLATES: &[Plate] = &[")
    out += [f'    ({PARTS.index(a)}, "{COLORS[c]}", {w!r}, &[{tup(p)}]),' for a, c, w, p in scaled()]
    return "\n".join(out + ["];", ""])


def python():
    out = [f'"""{HEAD}"""', "", "# ruff: noqa: E501", f"GLASS = {PARTS.index('glass')}"]
    out += [f"{n} = {tuple(unit(p))!r}" for n, p in (("VISOR", VISOR), ("HUD", HUD), ("EYE", EYE))]
    out.append(f"KANJI = {tuple(tuple(p) for p in KANJI)!r}")
    out.append("# part, colour, line width (0 = filled), points")
    out.append("PLATES = (")
    out += [f'    ({PARTS.index(a)}, "{COLORS[c]}", {w!r}, {tuple(p)!r}),' for a, c, w, p in scaled()]
    return "\n".join(out + [")", ""])


def d(p, close):
    return "M" + "L".join(f"{x:g} {y:g}" for x, y in p) + ("Z" if close else "")


def js():
    rows = [f'  [{PARTS.index(a)}, "{COLORS[c]}", {w:g}, "{d(p, not w)}"],' for a, c, w, p in scaled()]
    return "\n".join([
        f"// {HEAD}", '"use strict";', "window.Helmet = (() => {",
        f"const GLASS = {PARTS.index('glass')}, PARTS = {len(PARTS)};",
        f'const VISOR = new Path2D("{d(unit(VISOR), True)}"), HUD = new Path2D("{d(unit(HUD), False)}"), EYE = new Path2D("{d(unit(EYE), True)}");',
        f'const EDGE = new Path2D("{d(scaled()[0][3], True)}");',
        f'const KANJI = new Path2D("{"".join(d(p, True) for p in KANJI)}");',
        "// part, colour, line width (0 = filled), path", "const PLATES = [", *rows,
        "].map(([part, col, w, path]) => [part, col, w, new Path2D(path)]);",
        "// draws the parts from..to; tone(colour) may change a colour",
        "function draw(c, from, to, tone = (x) => x) {",
        '  c.lineCap = "butt"; c.lineJoin = "round";',
        "  for (const [part, col, w, path] of PLATES) {",
        "    if (part < from || part > to) continue;",
        "    if (w) { c.strokeStyle = tone(col); c.lineWidth = w; c.stroke(path); }",
        "    else { c.fillStyle = tone(col); c.fill(path); }", "  }", "}",
        "return { GLASS, PARTS, VISOR, HUD, EYE, EDGE, KANJI, draw };", "})();", ""])


def eyes_flat():
    """Visor and awake eyes as plain shapes, for the still pictures."""
    v, h, e = unit(VISOR), unit(HUD), unit(EYE)
    m = lambda p: [(-x, y) for x, y in p]
    inner = lambda p: [(round(sum(a for a, _ in p) / len(p) * .45 + x * .55, 2),
                        round(sum(b for _, b in p) / len(p) * .45 + y * .55, 2)) for x, y in p]
    return [("#0E2B33", 0, v), ("#37D5E3", .9, h), ("#37D5E3", .9, m(h)), ("#FFB02E", 0, e), ("#FFB02E", 0, m(e)),
            ("#FFF1C2", 0, inner(e)), ("#FFF1C2", 0, m(inner(e)))]


def flat():
    g = PARTS.index("glass")
    all_ = [(PARTS.index(a), COLORS[c], w, p) for a, c, w, p in scaled()]
    return ([q[1:] for q in all_ if q[0] < g] + eyes_flat() + [q[1:] for q in all_ if q[0] > g])


def svg_shapes(shapes):
    return "".join(f'<path d="{d(p, not w)}" ' + (f'fill="none" stroke="{c}" stroke-width="{w:g}"/>' if w else f'fill="{c}"/>')
                   for c, w, p in shapes)


def svg():
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-36 -41 72 82" stroke-linejoin="round">'
            f"<!-- {HEAD} -->{svg_shapes(flat())}</svg>\n")


def badge(size=1024, corner=0.22):
    """The app icon: the helmet on a slate tile with the ring from the picture."""
    r = 50 * 2 * corner
    ring = ('<circle r="43" fill="#1D282F" stroke="#6F7C85" stroke-width=".8"/>'
            '<path d="M-39.5 -14A42 42 0 0 1 -14 -39.5M39.5 14A42 42 0 0 1 14 39.5" fill="none" stroke="#37D5E3" stroke-width="2"/>')
    chk = "".join(f'<path d="M{s * (35.5 + 2.6 * i) - 1.3:g} {-3.9 + 2.6 * j:g}h2.6v2.6h-2.6z" fill="#8D99A1"/>'
                  for s in (-1, 1) for i in range(3) for j in range(3) if (i + j) % 2 == 0)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="-50 -50 100 100" stroke-linejoin="round">'
            f'<rect x="-50" y="-50" width="100" height="100" rx="{r:g}" fill="#121A20"/>{ring}{chk}{svg_shapes(flat())}</svg>')


def android(mono=False):
    rows = []
    shapes = flat()
    if mono:            # themed icon: one colour, so only the white and red armour, eyes cut out by gaps
        keep = {COLORS["W"], COLORS["S"], COLORS["R"], COLORS["L"], "#FFB02E"}
        shapes = [("#FFFFFF", w, p) for c, w, p in shapes if c in keep and not w]
    for c, w, p in shapes:
        paint = (f'android:strokeColor="{c}" android:strokeWidth="{w:g}"' if w else f'android:fillColor="{c}"')
        rows.append(f'        <path {paint} android:pathData="{d(p, not w)}" />')
    return "\n".join(['<?xml version="1.0" encoding="utf-8"?>', f"<!-- {HEAD} -->",
                      '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
                      '    android:width="108dp" android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">',
                      '    <group android:translateX="54" android:translateY="54" android:scaleX="0.8" android:scaleY="0.8">',
                      *rows, "    </group>", "</vector>", ""])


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
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice" '
            f'fill="none" stroke="#DCE6EA" stroke-linejoin="round"><!-- {HEAD} -->{"".join(out)}</svg>\n')


def files():
    www, ui = ROOT / "android/app/src/main/assets/www", ROOT / "amrit/robot/ui"
    res = ROOT / "android/app/src/main/res/drawable"
    return {ROOT / "desktop/src/robot/helmet.rs": rust(), ROOT / "amrit/robot/helmet.py": python(),
            ui / "helmet.js": js(), www / "helmet.js": js(), ui / "logo.svg": svg(), www / "logo.svg": svg(),
            ui / "backdrop.svg": backdrop(), www / "backdrop.svg": backdrop(),
            res / "ic_launcher_foreground.xml": android(), res / "ic_launcher_monochrome.xml": android(True)}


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
