"""Touge's look and motion, drawn with QPainter (vector, sharp at any size, no image files).

A rider's full-face helmet: black shell with the Touge emblem on the brow, racing-red jaw with a
white pinstripe, two tall headlight eyes behind the visor, a red scarf in the wind and one glove.
Map contour lines lie behind it. The same drawing as desktop/src/robot/face.rs and the phone's
robot.js, so keep the numbers in step.

What each state looks like:
  * idle       sways gently, blinks, glances, a glint in the headlights
  * listening  headlights widen and turn red
  * thinking   headlights narrow, small lights run along the contour lines
  * working    leans into corners, a road with a red tail light runs round it
  * needs you  amber headlights, amber badge, waves at you every few seconds
  * happy      smiling lights, waves, a bounce
  * worried    tilted orange headlights
  * asleep     head down, scarf hanging, lights off, zzz
  * strike()   a task finished: the glove points up and a mountain road runs out to a road sign
  * shield()   guarding (asked before acting, or blocked something): an amber warning sign opens
  * hover      one headlight circles it while the pointer is on it

Motion rules (Emil Kowalski's animation philosophy, adapted to a desktop mascot):
  * state changes are springs, so a mood can change mid-transition without jumping
  * constant motion (road ring, scarf) is linear
  * idle stays quiet: a glint every few seconds, no constant flashing
  * reduced motion (Windows "Show animations" off): no flutter, glints, roads or orb; moods read
    through eye colour and shape, busy shows as a still ring
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPolygonF, QRadialGradient)

MOODS = ("idle", "listening", "thinking", "working", "needs_you", "happy", "worried", "asleep")

GOLD, RED, RED_DEEP = "#F5B82E", "#D7141A", "#8F0C11"
WHITE, LAMP, TAIL = "#F1ECE2", "#FFE7BE", "#FF2A26"
INK = QColor(6, 7, 9)
GLOW = {
    "idle": LAMP, "listening": "#FF7A6B", "thinking": "#CFE0EA", "working": "#FF5A48",
    "needs_you": GOLD, "happy": "#FFFFFF", "worried": "#FF9A3D", "asleep": "#6A6E74",
}

# target pose per mood: eye openness, eye width, look x, look y, tilt (deg, worried)
POSE = {
    "idle":      (1.00, 1.00,  0.0,  0.0,  0.0),
    "listening": (1.15, 1.05,  0.0, -0.2,  0.0),
    "thinking":  (0.55, 1.10, -0.5, -0.6,  0.0),
    "working":   (0.60, 1.10,  0.0,  0.3,  0.0),
    "needs_you": (1.05, 1.00,  0.0,  0.0,  0.0),
    "happy":     (1.00, 1.00,  0.0,  0.0,  0.0),
    "worried":   (0.85, 0.95,  0.0,  0.3, 14.0),
    "asleep":    (0.00, 1.00,  0.0,  0.4,  0.0),
}
BUSY = ("thinking", "working")
# the glove per mood: wrist x, wrist y, hand x, hand y (in the 120x128 box)
ARM = {
    "idle":      (103, 113, 101, 101),
    "listening": (108, 92, 103, 80),
    "thinking":  (94, 118, 84, 108),
    "working":   (104, 110, 94, 104),
    "needs_you": (104, 98, 106, 84),
    "happy":     (102, 96, 107, 82),
    "worried":   (98, 114, 90, 104),
    "asleep":    (96, 118, 88, 117),
}
STRIKE_S, SHIELD_S = 1.1, 1.4      # how long a strike / shield pulse is drawn

# the Touge emblem as polygons in a 1000 x 880 box: the mountain, and the road that makes the T
MOUNTAIN = (
    "507,52 498,49 355,284 645,284",
    "8,867 8,875 15,880 253,880 261,818 288,763 331,720 383,694 551,639 555,628 494,591 454,540 "
     "439,488 439,400 286,400",
    "984,880 992,875 992,866 714,400 561,400 567,484 643,529 681,584 689,622 687,662 674,699 "
     "652,732 606,766 425,835 409,853 407,880",
)
ROAD = (
    "701,300 299,300 249,384 456,384 454,481 466,529 497,572 562,611 572,632 558,653 381,711 "
     "340,733 293,784 271,850 269,880 391,880 394,847 415,823 599,751 647,713 672,659 669,599 "
     "657,571 636,544 608,523 569,507 552,490 546,469 544,384 751,384",
)


class Spring:
    """Damped spring toward a target. stiffness 170 / damping 26 ≈ bounce 0.1."""

    def __init__(self, value: float, stiffness: float = 170.0, damping: float = 26.0):
        self.value = self.target = value
        self.vel = 0.0
        self.k, self.c = stiffness, damping

    def step(self, dt: float) -> None:
        a = self.k * (self.target - self.value) - self.c * self.vel
        self.vel += a * dt
        self.value += self.vel * dt

    @property
    def settled(self) -> bool:
        return abs(self.target - self.value) < 0.002 and abs(self.vel) < 0.01


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(*(int(x + (y - x) * t) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))


def _alpha(col, a: float) -> QColor:
    c = QColor(col)
    c.setAlpha(max(0, min(255, int(255 * a))))
    return c


def _polys(shape) -> QPainterPath:
    path = QPainterPath()
    path.setFillRule(Qt.OddEvenFill)
    for text in shape:
        path.addPolygon(QPolygonF([QPointF(*map(float, xy.split(","))) for xy in text.split()]))
        path.closeSubpath()
    return path


_EMBLEM: list[QPainterPath] = []


def draw_emblem(p: QPainter, x: float, y: float, size: float, mountain, road) -> None:
    """The Touge emblem, `size` wide, centred on x, y."""
    if not _EMBLEM:
        _EMBLEM.extend((_polys(MOUNTAIN), _polys(ROAD)))
    p.save()
    p.translate(x, y)
    p.scale(size / 1000, size / 1000)
    p.translate(-500, -465)
    p.setPen(Qt.NoPen)
    for path, col in zip(_EMBLEM, (mountain, road)):
        p.fillPath(path, QColor(col))
    p.restore()


def draw_road(p: QPainter, a: QPointF, b: QPointF, grow: float, alpha: float, width: float,
              bend: float) -> None:
    """A red mountain road with a dashed centre line, winding from a towards b."""
    if alpha <= 0 or grow <= 0:
        return
    dx, dy = b.x() - a.x(), b.y() - a.y()
    n = math.hypot(dx, dy) or 1.0
    pts = []
    for i in range(49):
        u = i / 48 * min(1.0, grow)
        off = bend * math.sin(u * 3 * math.pi) * (1 - (2 * u - 1) ** 4)
        pts.append(QPointF(a.x() + dx * u - dy / n * off, a.y() + dy * u + dx / n * off))
    line = QPolygonF(pts)
    p.setBrush(Qt.NoBrush)
    for col, k, w in ((INK, 0.55, 1.35), (RED, 1.0, 1.0)):
        p.setPen(_pen(_alpha(col, k * alpha), width * w))
        p.drawPolyline(line)
    pen = QPen(_alpha(WHITE, 0.9 * alpha), width * 0.12, Qt.CustomDashLine, Qt.FlatCap)
    pen.setDashPattern([8.3, 6.7])          # in pen widths: one road width on, 0.8 off
    p.setPen(pen)
    p.drawPolyline(line)


def road_sign(p: QPainter, c: QPointF, r: float, alpha: float) -> None:
    """Where the road ends: an amber diamond road sign with the emblem on it."""
    if alpha <= 0 or r <= 0:
        return
    p.save()
    p.setOpacity(p.opacity() * alpha)
    p.setPen(_pen(INK, r * 0.22))
    p.setBrush(QColor(GOLD))
    p.drawPolygon(_diamond(c, r))
    draw_emblem(p, c.x(), c.y(), r * 0.95, INK, INK)
    p.restore()


def _diamond(c: QPointF, r: float) -> QPolygonF:
    return QPolygonF([QPointF(c.x(), c.y() - r), QPointF(c.x() + r, c.y()),
                      QPointF(c.x(), c.y() + r), QPointF(c.x() - r, c.y())])


def _pen(col, width: float) -> QPen:
    return QPen(QBrush(QColor(col)), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


@dataclass
class FaceState:
    mood: str = "idle"
    badge: int = 0
    timer_text: str = ""
    privacy: bool = False
    reduced_motion: bool = False
    offline: bool = False
    hover: bool = False
    t: float = 0.0
    springs: dict = field(default_factory=dict)
    blink: float = 0.0            # 0 open .. 1 closed
    blink_at: float = 2.5
    glance_at: float = 9.0
    glance: tuple = (0.0, 0.0)
    glance_until: float = 0.0
    nudge_at: float = 0.0
    spark_at: float = 3.0
    spark_until: float = -9.0
    strike_t: float = -9.0
    shield_t: float = -9.0
    flare_t: float = -9.0

    def __post_init__(self):
        e, w, lx, ly, tilt = POSE["idle"]
        self.springs = {
            "eye": Spring(e), "eye_w": Spring(w), "look_x": Spring(lx, 120, 22),
            "look_y": Spring(ly, 120, 22), "tilt": Spring(tilt), "bob": Spring(0.0, 260, 16),
            "busy": Spring(0.0, 90, 19),     # road ring presence, eases in and out
            "squash": Spring(0.0, 300, 18),
            "wing": Spring(0.0, 220, 14),    # 0 calm .. 1 scarf flying
            "guard": Spring(0.0, 200, 22),   # shield: eyes narrow
            "orb": Spring(0.0, 140, 20),     # hover orb presence
            "hraise": Spring(0.0, 160, 15),  # the glove points up (strike)
            "hrest": Spring(0.0, 120, 20),   # head down, asleep
            # the glove and its wrist (springs, so poses blend)
            "hx": Spring(101.0, 140, 20), "hy": Spring(101.0, 140, 20),
            "ex": Spring(103.0, 140, 20), "ey": Spring(113.0, 140, 20),
            "wave": Spring(0.0, 120, 18),    # 0 still .. 1 waving
        }
        self.glow = QColor(GLOW["idle"])

    # ---- control -------------------------------------------------------

    def set_mood(self, mood: str) -> None:
        if mood == self.mood:
            return
        self.mood = mood
        if mood == "happy" and not self.reduced_motion:
            self.springs["bob"].vel = -300.0   # hop
            self.springs["squash"].vel = 6.0
            self.springs["wing"].vel = 9.0
        if mood == "needs_you":
            self.nudge_at = self.t + 0.2

    def strike(self) -> None:
        """A task just finished: a road runs out to a road sign."""
        self.flare_t = self.t
        if self.reduced_motion:
            return
        self.strike_t = self.t
        self.springs["wing"].vel = 12.0
        self.springs["squash"].vel = -5.0
        self.springs["hraise"].vel = 16.0

    def shield(self) -> None:
        """Touge is guarding: asked before acting, or refused something."""
        self.shield_t = self.t

    # ---- simulation ----------------------------------------------------

    def step(self, dt: float) -> bool:
        """Advance time. Returns True while something is visibly moving."""
        dt = min(dt, 0.05)
        self.t += dt
        e, w, lx, ly, tilt = POSE[self.mood]
        rm = self.reduced_motion
        sp = self.springs

        if self.mood in ("idle", "needs_you") and not rm:
            if self.t >= self.glance_at:
                self.glance = (random.choice((-0.8, 0.8, -0.5, 0.6)), random.uniform(-0.3, 0.3))
                self.glance_until = self.t + random.uniform(0.9, 1.6)
                self.glance_at = self.t + random.uniform(9, 16)
            if self.t < self.glance_until:
                lx, ly = self.glance
        if self.mood in BUSY and not rm:
            lx = 0.75 * math.sin(self.t * 2.4)   # eyes scan while it grinds
        if self.mood != "asleep":
            if self.t >= self.blink_at:
                self.blink_at = self.t + random.uniform(3, 7)
                self._blink_start = self.t
            bt = self.t - getattr(self, "_blink_start", -9)
            self.blink = (bt / 0.07 if bt < 0.07 else max(0.0, 1 - (bt - 0.07) / 0.12)
                          if bt < 0.19 else 0.0)

        # idle: a tiny glint in a headlight every few seconds
        if (self.mood in ("idle", "listening", "needs_you") and not rm and not self.offline
                and self.t >= self.spark_at):
            self.spark_until = self.t + 0.22
            self.spark_at = self.t + random.uniform(2.5, 5.5)

        if self.mood == "needs_you" and not rm and self.t >= self.nudge_at:
            sp["bob"].vel = -150.0
            self.nudge_at = self.t + 6.0

        guarding = self.t - self.shield_t < SHIELD_S
        sp["eye"].target = e * (0.55 if guarding and self.mood != "asleep" else 1.0)
        sp["eye_w"].target, sp["tilt"].target = w * (1.15 if guarding else 1.0), tilt
        sp["look_x"].target, sp["look_y"].target = lx, ly
        sp["busy"].target = 1.0 if (self.mood in BUSY and not self.offline) else 0.0
        sp["wing"].target = 0.8 if self.mood == "happy" else 0.0
        sp["guard"].target = 1.0 if guarding else 0.0
        sp["orb"].target = 1.0 if (self.hover and not rm and not self.offline) else 0.0
        sp["bob"].target = sp["squash"].target = 0.0
        sp["hraise"].target = 0.0
        sp["hrest"].target = 1.0 if (self.mood == "asleep" or self.offline) else 0.0
        arm = ARM["asleep" if self.offline else self.mood]
        sp["ex"].target, sp["ey"].target, sp["hx"].target, sp["hy"].target = arm
        waving = (self.mood == "happy" or (self.mood == "needs_you" and
                                           (self.t - self.nudge_at) % 6.0 > 4.4)) and not rm
        sp["wave"].target = 1.0 if waving and not self.offline else 0.0
        for s in sp.values():
            s.step(dt)

        target = QColor(GLOW["asleep" if self.offline else self.mood])
        self.glow = _mix(self.glow, target, min(1.0, dt * 8))

        return (not all(s.settled for s in sp.values()) or self.blink > 0
                or self.mood in BUSY or self.mood == "listening"
                or self.t < self.glance_until + 0.5 or self.t < self.spark_until
                or self.t - self.strike_t < STRIKE_S or guarding
                or self.t - self.flare_t < 0.6 or sp["orb"].value > 0.01
                or sp["wave"].value > 0.02)

    # ---- drawing -------------------------------------------------------

    def paint(self, p: QPainter, w: float, h: float) -> None:
        p.setRenderHint(QPainter.Antialiasing)
        sp = self.springs
        s = min(w / 120.0, h / 128.0)
        p.save()
        p.translate((w - 120 * s) / 2, (h - 128 * s) / 2)
        p.scale(s, s)
        rm = self.reduced_motion

        breathe = 0.0 if rm else (1.0 if self.mood == "asleep" else 1.5) * math.sin(
            self.t * 2 * math.pi / (6 if self.mood == "asleep" else 4))
        bob = sp["bob"].value * 0.1
        cx, cy = 60.0, 64.0 + bob + breathe
        since_strike = self.t - self.strike_t

        # strike flash: a burst of light behind the helmet
        if 0 <= since_strike < 0.5:
            p.setPen(Qt.NoPen)
            fa = 1 - since_strike / 0.5
            rg = QRadialGradient(QPointF(cx, cy - 10), 70)
            rg.setColorAt(0.0, _alpha(LAMP, 0.5 * fa))
            rg.setColorAt(0.5, _alpha(RED, 0.2 * fa))
            rg.setColorAt(1.0, _alpha(RED, 0))
            p.setBrush(QBrush(rg))
            p.drawEllipse(QPointF(cx, cy - 10), 70, 66)

        p.setPen(Qt.NoPen)
        glow = QColor(self.glow)
        rg = QRadialGradient(QPointF(cx, cy), 56)
        rg.setColorAt(0.0, _alpha(glow, 0.24 if self.mood != "asleep" else 0.08))
        rg.setColorAt(1.0, _alpha(glow, 0))
        p.setBrush(QBrush(rg))
        p.drawEllipse(QPointF(cx, cy), 56, 52)

        busy = max(0.0, min(1.0, sp["busy"].value))
        orb = max(0.0, min(1.0, sp["orb"].value))
        rest = max(0.0, min(1.0, sp["hrest"].value))

        self._contours(p, cx, cy, busy)
        if busy > 0.01:
            self._road_ring(p, cx, cy, busy, back=True)
        if orb > 0.01:
            self._orb(p, cx, cy, orb, back=True)

        self._rider(p, bob + breathe, rest)

        if busy > 0.01:
            self._road_ring(p, cx, cy, busy, back=False)
            if self.mood == "thinking" and not rm:
                self._lights(p, cx, cy, busy)
        if orb > 0.01:
            self._orb(p, cx, cy, orb, back=False)

        if 0 <= since_strike < STRIKE_S:
            self._strike(p, since_strike)
        if self.t - self.shield_t < SHIELD_S:
            self._shield(p, cx, cy, (self.t - self.shield_t) / SHIELD_S)

        if self.privacy:  # gold dot = local-only mode
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(GOLD))
            p.drawEllipse(QPointF(16, 118), 2.6, 2.6)
        if self.mood == "asleep":
            self._zzz(p, cx, cy)
        p.restore()

        p.save()
        p.translate((w - 120 * s) / 2, (h - 128 * s) / 2)
        p.scale(s, s)
        if self.badge:
            self._badge(p, self.badge)
        if self.timer_text:
            self._pill(p, self.timer_text)
        p.restore()

    # ---- the rider -------------------------------------------------------------

    def _shade(self, col) -> QColor:
        c, d = QColor(col), 0.55 if self.offline else 1.0
        return QColor(int(c.red() * d), int(c.green() * d), int(c.blue() * d))

    def _rim(self, a: float) -> QColor:
        """Edge light, so a black helmet reads on a black wallpaper."""
        return _alpha(_mix(QColor(WHITE), QColor(self.glow), 0.45), a * (0.55 if self.offline else 1))

    def _contour(self, q: int, a: float) -> float:
        """How far contour line q lies from the centre at angle a."""
        turn = 0.0 if self.reduced_motion else self.t * 0.12
        return (30 + q * 6.5) * (1 + (0.03 + 0.012 * q) * math.sin(a * 3 + turn + q * 0.4)
                                 + 0.014 * q * math.sin(a * 2 - turn + 1.3))

    def _on_contour(self, cx, cy, q, a) -> QPointF:
        r = self._contour(q, a)
        return QPointF(cx + r * math.cos(a), cy + r * math.sin(a))

    def _contours(self, p, cx, cy, busy):
        """The mountain behind it, drawn as on a survey map."""
        a = 0.10 if self.offline else 0.20 + 0.08 * busy
        p.setBrush(Qt.NoBrush)
        for q in range(1, 5):
            p.setPen(QPen(_alpha(WHITE, a * (1.5 if q == 2 else 1)), 1.0 if q == 2 else 0.7))
            p.drawPolygon(QPolygonF([self._on_contour(cx, cy, q, i * math.pi / 18)
                                     for i in range(36)]))

    def _sway(self) -> float:
        if self.reduced_motion:
            return 0.0
        if self.mood == "working":
            return 9 * math.sin(self.t * 1.9)      # leaning into one corner after the next
        if self.mood == "asleep" or self.offline:
            return 5 + 1.2 * math.sin(self.t * 0.8)
        return 2 * math.sin(self.t * 1.25) + 2.5 * self.springs["orb"].value * math.sin(self.t * 2.6)

    def _free_hand(self) -> tuple[QPointF, QPointF]:
        """Wrist and hand of the glove, with the wave and the strike blended in."""
        sp = self.springs
        e = QPointF(sp["ex"].value, sp["ey"].value)
        h = QPointF(sp["hx"].value, sp["hy"].value)
        w = max(0.0, min(1.0, sp["wave"].value))
        if w > 0.01:
            ang = math.radians(-88 + 26 * math.sin(self.t * 9))
            wh = QPointF(e.x() + 14 * math.cos(ang), e.y() + 14 * math.sin(ang))
            h = QPointF(h.x() + (wh.x() - h.x()) * w, h.y() + (wh.y() - h.y()) * w)
        r = max(0.0, min(1.0, sp["hraise"].value))
        if r > 0.01:   # points up: here comes the road
            e = QPointF(e.x() + (102 - e.x()) * r, e.y() + (72 - e.y()) * r)
            h = QPointF(h.x() + (108 - h.x()) * r, h.y() + (58 - h.y()) * r)
        return e, h

    def _rider(self, p, oy, rest):
        sq = self.springs["squash"].value * 0.03
        p.save()
        p.translate(60, 98 + oy + 3 * rest)
        p.rotate(self._sway())
        p.scale(1 + sq, 1 - sq)
        p.translate(0, -36)
        self._scarf(p, rest)
        self._helmet(p)
        p.restore()
        p.save()
        p.translate(0, oy)
        self._glove(p)
        p.restore()

    def _scarf(self, p, rest):
        """Streams back when busy, hangs when asleep."""
        sp, rm = self.springs, self.reduced_motion
        wind = (0.3 if rm else 0.35 + 0.65 * max(0.0, min(1.0, sp["busy"].value))
                + 0.4 * max(0.0, sp["wing"].value)) * (1 - 0.8 * rest)
        for k, length, w, tone in ((1, 34, 7.5, RED_DEEP), (0, 40, 8.5, RED)):
            dx, dy = -(0.35 + 0.65 * wind), 0.75 - 0.6 * wind + k * 0.16
            n = math.hypot(dx, dy)
            dx, dy = dx / n, dy / n
            up, low = [], []
            for i in range(9):
                u = i / 8
                wave = 0.0 if rm else math.sin(u * 5 - self.t * (4 + 7 * wind) + k * 1.7) * 4.5 * u
                x = -12 + dx * length * u - dy * wave
                y = 33 + dy * length * u + dx * wave
                half = w * (0.42 + 0.2 * u)
                up.append(QPointF(x + dy * half, y - dx * half))
                low.insert(0, QPointF(x - dy * half, y + dx * half))
            self._inked(p, QPolygonF(up + low), 2.4, tone)
        band = QPainterPath()
        band.addRoundedRect(QRectF(-23, 27, 46, 13), 6.5, 6.5)
        self._inked(p, band, 2.6, RED)
        fold = QPainterPath(QPointF(-17, 36))
        fold.quadTo(2, 39.5, 18, 34.5)
        p.strokePath(fold, _pen(self._shade(RED_DEEP), 1.4))

    def _inked(self, p, shape, width, col):
        path = shape
        if isinstance(shape, QPolygonF):
            path = QPainterPath()
            path.addPolygon(shape)
            path.closeSubpath()
        p.strokePath(path, _pen(INK, width))
        p.fillPath(path, QBrush(self._shade(col)))

    def _helmet(self, p):
        lx, ly = self.springs["look_x"].value, self.springs["look_y"].value
        shell = QPainterPath(QPointF(0, -37))
        shell.cubicTo(23, -37, 37, -22, 37, 0)
        shell.cubicTo(37, 14, 34, 24, 24, 31)
        shell.quadTo(14, 36, 0, 36)
        shell.quadTo(-14, 36, -24, 31)
        shell.cubicTo(-34, 24, -37, 14, -37, 0)
        shell.cubicTo(-37, -22, -23, -37, 0, -37)
        p.strokePath(shell, _pen(self._rim(0.55), 5))
        p.strokePath(shell, _pen(INK, 3.2))
        g = QRadialGradient(QPointF(-13 + lx * 3, -24), 72)
        for at, col in ((0.0, "#5C626A"), (0.3, "#2C3036"), (1.0, "#0E1013")):
            g.setColorAt(at, self._shade(col))
        p.fillPath(shell, QBrush(g))
        p.save()
        p.setClipPath(shell, Qt.IntersectClip)
        for s in (-1, 1):                       # racing-red jaw, white pinstripe over it
            p.setPen(Qt.NoPen)
            p.setBrush(self._shade(RED))
            p.drawPolygon(QPolygonF([QPointF(s * x, y) for x, y in
                                     ((40, 4), (27, 17), (11, 21), (7, 38), (40, 38))]))
            p.setPen(_pen(self._shade(WHITE), 1.3))
            p.drawPolyline(QPolygonF([QPointF(s * x, y) for x, y in
                                      ((40, 1), (27, 14.5), (9, 18.8))]))
        p.setPen(_pen(INK, 1.9))
        for y in (25, 29):                      # chin vents
            p.drawLine(QPointF(-4.5, y), QPointF(4.5, y))
        p.restore()
        draw_emblem(p, lx * 2.4, -26 + ly, 19, self._shade(WHITE), self._shade(RED))
        visor = QPainterPath(QPointF(-28, -12))
        visor.quadTo(0, -18, 28, -12)
        visor.cubicTo(33, -6, 33, 4, 28, 10)
        visor.quadTo(17, 15, 0, 15)
        visor.quadTo(-17, 15, -28, 10)
        visor.cubicTo(-33, 4, -33, -6, -28, -12)
        p.strokePath(visor, _pen(self._shade("#5A5F66"), 3))
        v = QLinearGradient(0, -16, 0, 15)
        v.setColorAt(0.0, QColor(24, 27, 32))
        v.setColorAt(0.5, QColor(7, 8, 10))
        v.setColorAt(1.0, QColor(30, 10, 12))
        p.fillPath(visor, QBrush(v))
        p.save()
        p.setClipPath(visor, Qt.IntersectClip)
        p.setPen(Qt.NoPen)
        for a, xs in ((15, (-27, -15, -25, -37)), (13, (-11, -8, -18, -21))):   # reflections
            p.setBrush(QColor(255, 255, 255, a))
            p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in zip(xs, (-20, -20, 18, 18))]))
        self._eyes(p, lx * 6, -1 + ly * 3)
        p.restore()
        p.setPen(_pen(INK, 0.9))
        p.setBrush(self._shade("#7D838B"))
        for s in (-1, 1):
            p.drawEllipse(QPointF(s * 33.5, -1), 2.6, 2.6)

    def _eyes(self, p, cx, cy):
        """Two headlights."""
        sp = self.springs
        opened = max(0.0, sp["eye"].value * (1 - self.blink))
        ew = 8.6 * sp["eye_w"].value
        col = (QColor(120, 124, 130) if self.offline else
               QColor("#FFFFFF") if self.t - self.flare_t < 0.6 else QColor(self.glow))
        for side in (-1, 1):
            p.save()
            p.translate(cx + side * 11.5, cy)
            p.rotate(side * (sp["tilt"].value + 12 * sp["guard"].value + 9 * sp["busy"].value))
            if self.mood == "happy" and not self.offline:
                smile = QPainterPath(QPointF(-5.5, 3))
                smile.quadTo(0, -6.5, 5.5, 3)
                p.strokePath(smile, _pen(_alpha(col, 0.35), 6))
                p.strokePath(smile, _pen(col, 3))
            elif opened < 0.12:
                p.setPen(_pen(_alpha(col, 0.85), 2))
                p.drawLine(QPointF(-5, 2), QPointF(5, 2))
            else:
                h = 15 * opened
                halo = QRadialGradient(QPointF(0, 0), ew * 1.5)
                halo.setColorAt(0.0, _alpha(col, 0.45))
                halo.setColorAt(1.0, _alpha(col, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(halo))
                p.drawEllipse(QPointF(0, 0), ew * 1.5, h * 0.95)
                g = QLinearGradient(0, -h / 2, 0, h / 2)
                g.setColorAt(0.0, QColor("#FFFFFF"))
                g.setColorAt(1.0, col)
                p.setBrush(QBrush(g))
                r = min(4.0, ew / 2, h / 2)
                p.drawRoundedRect(QRectF(-ew / 2, -h / 2, ew, h), r, r)
            if side > 0 and self.t < self.spark_until:
                k = 1 - abs((self.spark_until - self.t) / 0.22 * 2 - 1)
                gx = ew / 2 - 1
                p.setPen(_pen(_alpha("#FFFFFF", k), 1))
                p.drawLine(QPointF(gx - 4 * k, -5), QPointF(gx + 4 * k, -5))
                p.drawLine(QPointF(gx, -5 - 4 * k), QPointF(gx, -5 + 4 * k))
            p.restore()

    def _glove(self, p):
        e, h = self._free_hand()
        p.save()
        p.translate(h)
        p.rotate(math.degrees(math.atan2(h.y() - e.y(), h.x() - e.x())) + 90)   # fingers point up
        point = self.springs["hraise"].value > 0.35
        fingers = [(QPointF(x, -1), QPointF(x * 1.25, -(3.5 if point and i > 1 else ln)))
                   for i, (x, ln) in enumerate(((-4.2, 8), (-1.4, 9.6), (1.4, 9.2), (4.2, 7.4)))]
        fingers.append((QPointF(-4, 3), QPointF(-8.6, -0.6)))
        palm = QPainterPath()
        palm.addRoundedRect(QRectF(-6.2, -3.5, 12.4, 11.5), 4.5, 4.5)
        skin = self._shade("#343940")
        for col, wide, edge in ((self._rim(0.5), 6, 3.4), (INK, 4.4, 1.8), (skin, 2.9, 0)):
            p.setPen(_pen(col, wide))
            for a, b in fingers:
                p.drawLine(a, b)
            if edge:
                p.strokePath(palm, _pen(col, edge))
        p.fillPath(palm, QBrush(skin))
        p.setPen(Qt.NoPen)
        p.setBrush(self._shade(WHITE))          # knuckle guard
        p.drawRoundedRect(QRectF(-4, -1.8, 8, 3.4), 1.6, 1.6)
        cuff = QPainterPath()
        cuff.addRoundedRect(QRectF(-7, 7, 14, 6), 2.2, 2.2)
        self._inked(p, cuff, 1.8, RED)
        p.restore()

    def _road_ring(self, p, cx, cy, busy, back: bool):
        """Busy: a road round it with a car on it. Far side first, near side over the helmet."""
        rx, ry, rm = 54.0, 15.0, self.reduced_motion
        ang = 35.0 if rm else (self.t * (300 if self.mood == "working" else 160)) % 360
        p.save()
        p.translate(cx, cy + 22)
        p.rotate(-8)
        p.setBrush(Qt.NoBrush)
        box, start = QRectF(-rx, -ry, 2 * rx, 2 * ry), 0 if back else 180 * 16
        p.setPen(QPen(QColor(44, 48, 53, int(242 * busy)), 6.4, Qt.SolidLine, Qt.FlatCap))
        p.drawArc(box, start, 180 * 16)
        dash = QPen(_alpha(WHITE, 0.7 * busy), 0.9, Qt.CustomDashLine, Qt.FlatCap)
        dash.setDashPattern([5.5, 4.5])
        dash.setDashOffset(0 if rm else self.t * 44)
        p.setPen(dash)
        p.drawArc(box, start, 180 * 16)

        def at(d):
            return QPointF(rx * math.cos(math.radians(d)), ry * math.sin(math.radians(d)))

        for i in range(22):
            a, b = at(ang - i * 6), at(ang - (i + 1) * 6)
            if (a.y() + b.y() < 0) == back:
                p.setPen(_pen(_alpha(TAIL, busy * (1 - i / 22)), 2.6))
                p.drawLine(a, b)
        head = at(ang)
        if (head.y() < 0) == back:
            self._lamp(p, head, 6.5, 0.35 * busy, 2.6, busy)
        p.restore()

    @staticmethod
    def _lamp(p, at, halo, halo_a, r, a):
        p.setPen(Qt.NoPen)
        p.setBrush(_alpha(LAMP, halo_a))
        p.drawEllipse(at, halo, halo)
        p.setBrush(_alpha("#FFFFFF", a))
        p.drawEllipse(at, r, r)

    def _lights(self, p, cx, cy, busy):
        """Thinking: headlights run along the contour lines."""
        for q in range(1, 5):
            way = 1 if q % 2 else -1
            head = way * self.t * (2 - q * 0.2) + q * 2.1
            for i in range(7):
                a = head - way * i * 0.07
                p.setPen(_pen(_alpha(RED, busy * (1 - i / 7)), 1.8))
                p.drawLine(self._on_contour(cx, cy, q, a), self._on_contour(cx, cy, q, a - way * 0.07))
            p.setPen(Qt.NoPen)
            p.setBrush(_alpha(LAMP, busy))
            p.drawEllipse(self._on_contour(cx, cy, q, head), 1.9, 1.9)

    def _orb(self, p, cx, cy, orb, back: bool):
        """Pointed at: one headlight circles it."""
        for i in range(6, -1, -1):
            a = self.t * 5 - i * 0.14
            x, y = 50 * math.cos(a), 12 * math.sin(a)
            if (y < 0) != back:
                continue
            at = QPointF(cx + x, cy + 24 + y)
            if i:
                p.setPen(Qt.NoPen)
                p.setBrush(_alpha(TAIL, (1 - i / 7) * orb))
                p.drawEllipse(at, 2.2 - i * 0.22, 2.2 - i * 0.22)
            else:
                self._lamp(p, at, 7, 0.3 * orb, 2.6, orb)

    def _strike(self, p, since):
        """A task finished: a road runs out from the glove and plants a road sign."""
        end = QPointF(112, 12)
        fade = 1.0 if since < 0.7 else max(0.0, 1 - (since - 0.7) / (STRIKE_S - 0.7))
        draw_road(p, self._free_hand()[1], end, since / 0.22, fade, 5, 6)
        road_sign(p, end, 11 * max(0.0, min(1.0, (since - 0.2) / 0.16)), fade)

    def _shield(self, p, cx, cy, f):
        """An amber warning sign that opens round it and fades."""
        if self.reduced_motion:
            r, a = 58.0, 0.6 * (1 - f)
        else:
            r, a = 46 + 16 * (1 - (1 - f) ** 3), (1 - f) ** 1.5
        c = QPointF(cx, cy)
        p.setBrush(_alpha(GOLD, 0.1 * a))
        p.setPen(_pen(_alpha(GOLD, 0.95 * a), 3))
        p.drawPolygon(_diamond(c, r))
        p.setBrush(Qt.NoBrush)
        p.setPen(_pen(_alpha(GOLD, 0.5 * a), 1))
        p.drawPolygon(_diamond(c, r * 0.9))

    def _zzz(self, p, cx, cy):
        for i in range(3):
            phase = (self.t * (0 if self.reduced_motion else 0.3) + i / 3) % 1.0
            f = QFont("Segoe UI Variable Display", int(7 + 4 * phase))
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.setPen(QColor(176, 172, 163, int(230 * (1 - phase))))
            p.drawText(QPointF(cx + 32 + 10 * phase, cy - 32 - 22 * phase), "z")

    def _badge(self, p, n):
        txt = str(n) if n < 100 else "99"
        f = QFont("Segoe UI Variable Text", 8)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        wdt = 18 if len(txt) == 1 else 24
        r = QRectF(98 - wdt / 2, 18, wdt, 18)
        p.setPen(QPen(QColor(18, 20, 23), 2))
        p.setBrush(QColor(GOLD))
        p.drawRoundedRect(r, 9, 9)
        p.setPen(QColor(40, 26, 0))
        p.drawText(r, Qt.AlignCenter, txt)

    def _pill(self, p, text):
        f = QFont("Segoe UI Variable Text", 8)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        r = QRectF(2, 108, 42, 18)
        p.setPen(QPen(_alpha(WHITE, 0.25), 1))
        p.setBrush(QColor(18, 20, 23, 240))
        p.drawRoundedRect(r, 9, 9)
        p.setPen(QColor(WHITE))
        p.drawText(r, Qt.AlignCenter, text)


def reduced_motion_enabled() -> bool:
    """Windows 'Show animations in Windows' off -> reduced motion."""
    try:
        import ctypes

        val = ctypes.c_bool(True)
        SPI_GETCLIENTAREAANIMATION = 0x1042
        ctypes.windll.user32.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0,
                                                   ctypes.byref(val), 0)
        return not val.value
    except Exception:
        return False
