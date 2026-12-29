"""How the characters look and move, drawn with QPainter (vector, sharp at any size, no images).

Touge (a white mecha helmet), Akshaya (a masked spider hero) and Thor (a winged helmet) share one
body of motion. What differs is data in helmet.py, written by scripts/make_helmet.py: plates,
colours, the ring behind, the hand, the shot. The same drawing as desktop/src/robot/face.rs and
the phone's robot.js, so keep the numbers in step.

What each state looks like:
  * idle       sways gently, blinks, glances, a glint in one eye
  * listening  eyes widen and change colour
  * thinking   eyes narrow, a wave of ticks runs round the ring
  * working    leans from side to side, a light races round the ring
  * needs you  warm eyes, a badge, waves at you every few seconds
  * happy      smiling eyes, waves, a bounce
  * worried    tilted eyes
  * asleep     head down, display dim, zzz
  * strike()   a task finished: the hand points up and its shot (road, thread or lightning) runs out to a sign
  * shield()   guarding (asked before acting, or blocked something): a warning sign opens
  * hover      one light circles it while the pointer is on it

Motion rules (Emil Kowalski's animation philosophy, adapted to a desktop mascot):
  * state changes are springs, so a mood can change mid-transition without jumping
  * constant motion (the ring) is linear
  * idle stays quiet: a glint every few seconds, no constant flashing
  * reduced motion (Windows "Show animations" off): no glints, shots or orb; moods read
    through eye colour and shape, busy shows as a still ring
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QPainter,
                           QPen, QPolygonF, QRadialGradient)

from amrit.robot.helmet import GLASS, LOOKS

MOODS = ("idle", "listening", "thinking", "working", "needs_you", "happy", "worried", "asleep")

_now = LOOKS["touge"]


def look() -> dict:
    """The drawing data of the character on screen."""
    return _now


def set_look(who: str) -> bool:
    """True if that changed the character."""
    global _now
    new = LOOKS.get(who)
    if new is None or new is _now:
        return False
    _now = new
    return True


def glow_of(mood: str) -> str:
    return _now["glow"][MOODS.index(mood)]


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
# the hand per mood: wrist x, wrist y, hand x, hand y (in the 120x128 box)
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


def _poly(points, sx: float = 1.0, sy: float = 1.0) -> QPolygonF:
    return QPolygonF([QPointF(x * sx, y * sy) for x, y in points])


def _mark(p: QPainter, size: float, col) -> None:
    """The character's sign, `size` wide, centred on 0, 0."""
    p.save()
    p.scale(size / 1000, size / 1000)
    p.translate(-500, -500)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(col))
    for shape in _now["mark"]:
        p.drawPolygon(_poly(shape))
    p.restore()


def throw(p: QPainter, a: QPointF, b: QPointF, grow: float, alpha: float, width: float,
          bend: float, t: float) -> None:
    """What runs from the hand toward b when a task is done: a road, a thread or lightning."""
    if alpha <= 0 or grow <= 0:
        return
    grow = min(1.0, grow)
    dx, dy = b.x() - a.x(), b.y() - a.y()
    n = math.hypot(dx, dy) or 1.0
    ink, accent, light = _now["ink"], _now["accent"], _now["light"]

    def at(u, off):             # `u` of the way along, `off` to the side
        return QPointF(a.x() + dx * u - dy / n * off, a.y() + dy * u + dx / n * off)

    def draw(points, col, k, w):
        p.setPen(_pen(_alpha(col, k * alpha), width * w))
        p.drawPolyline(QPolygonF(points))

    p.setBrush(Qt.NoBrush)
    if _now["shot"] == "road":
        us = [i / 48 * grow for i in range(49)]
        line = [at(u, bend * math.sin(u * 3 * math.pi) * (1 - (2 * u - 1) ** 4)) for u in us]
        draw(line, ink, 0.55, 1.35)
        draw(line, accent, 1, 1)
        draw(line, "#1B262D", 1, 0.7)
        pen = QPen(_alpha(light, 0.9 * alpha), width * 0.12, Qt.CustomDashLine, Qt.FlatCap)
        pen.setDashPattern([8.3, 6.7])          # in pen widths: one road width on, 0.8 off
        p.setPen(pen)
        p.drawPolyline(QPolygonF(line))
    elif _now["shot"] == "web":
        def strand(amp, turns):
            return [at(i / 32 * grow, bend * (1 - grow) * math.sin(i / 32 * math.pi)
                       + amp * math.sin(i / 32 * math.pi * turns)) for i in range(33)]

        core = strand(0, 1)
        draw(core, ink, 0.4, 0.75)
        draw(core, accent, 0.55, 0.5)
        draw(core, light, 1, 0.24)
        for side in (-1, 1):
            draw(strand(side * width * 0.42, 9), light, 0.75, 0.1)
    else:                       # lightning: a new crooked path a few times a second
        rnd, steps, line = random.Random(int(t * 9)), 9, [a]
        for i in range(1, steps + 1):
            if i / steps > grow + 0.001:
                break
            line.append(b if i == steps else at(i / steps, rnd.uniform(-0.55, 0.55) * bend))
        forks = []
        for k in (3, 6):
            if k + 1 < len(line):
                side, u = rnd.choice((-1, 1)), k / steps
                forks.append([line[k], at(u + 0.08, side * bend * 0.6), at(u + 0.13, side * bend * 0.95)])
        for col, k, w in ((ink, 0.35, 1), (accent, 0.45, 0.72), (accent, 1, 0.36), ("#FFFFFF", 1, 0.16)):
            draw(line, col, k, w)
            for f in forks:
                draw(f, col, k, w * 0.55)


def sign(p: QPainter, c: QPointF, r: float, alpha: float) -> None:
    """Where the shot lands: a sign with the character's mark."""
    if alpha <= 0 or r <= 0:
        return
    p.save()
    p.setOpacity(p.opacity() * alpha)
    p.translate(c)
    p.setPen(_pen(_now["ink"], r * 0.22))
    p.setBrush(QColor(_now["light"] if _now["shot"] == "web" else _now["warm"]))
    p.drawPolygon(_poly(_now["sign"], r, r))
    p.setBrush(Qt.NoBrush)
    p.setPen(_pen(_now["ink"], r * 0.05))
    p.drawPolygon(_poly(_now["sign"], r * 0.84, r * 0.84))
    _mark(p, r * (0.95 if len(_now["sign"]) == 4 else 1.15), _now["ink"])
    p.restore()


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
            "busy": Spring(0.0, 90, 19),     # how fast the ring turns, eases in and out
            "squash": Spring(0.0, 300, 18),
            "guard": Spring(0.0, 200, 22),   # shield: eyes narrow
            "orb": Spring(0.0, 140, 20),     # hover orb presence
            "hraise": Spring(0.0, 160, 15),  # the hand points up (strike)
            "hrest": Spring(0.0, 120, 20),   # head down, asleep
            # the hand and its wrist (springs, so poses blend)
            "hx": Spring(101.0, 140, 20), "hy": Spring(101.0, 140, 20),
            "ex": Spring(103.0, 140, 20), "ey": Spring(113.0, 140, 20),
            "wave": Spring(0.0, 120, 18),    # 0 still .. 1 waving
        }
        self.glow = QColor(glow_of("idle"))

    # ---- control -------------------------------------------------------

    def set_mood(self, mood: str) -> None:
        if mood == self.mood:
            return
        self.mood = mood
        if mood == "happy" and not self.reduced_motion:
            self.springs["bob"].vel = -300.0   # hop
            self.springs["squash"].vel = 6.0
        if mood == "needs_you":
            self.nudge_at = self.t + 0.2

    def strike(self) -> None:
        """A task just finished: its shot runs out to a sign."""
        self.flare_t = self.t
        if self.reduced_motion:
            return
        self.strike_t = self.t
        self.springs["squash"].vel = -5.0
        self.springs["hraise"].vel = 16.0

    def shield(self) -> None:
        """Guarding: asked before acting, or refused something."""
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

        # idle: a tiny glint in one eye every few seconds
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

        target = QColor(glow_of("asleep" if self.offline else self.mood))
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
            rg.setColorAt(0.0, _alpha(_now["light"], 0.45 * fa))
            rg.setColorAt(0.5, _alpha(_now["accent"], 0.2 * fa))
            rg.setColorAt(1.0, _alpha(_now["accent"], 0))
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

        self._ring(p, cx, cy, busy)
        if orb > 0.01:
            self._orb(p, cx, cy, orb, back=True)

        self._pilot(p, bob + breathe, rest)

        if orb > 0.01:
            self._orb(p, cx, cy, orb, back=False)

        if 0 <= since_strike < STRIKE_S:
            self._strike(p, since_strike)
        if self.t - self.shield_t < SHIELD_S:
            self._shield(p, cx, cy, (self.t - self.shield_t) / SHIELD_S)

        if self.privacy:  # gold dot = local-only mode
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(_now["warm"]))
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

    # ---- the helmet ------------------------------------------------------------

    def _shade(self, col) -> QColor:
        c, d = QColor(col), 0.55 if self.offline else 1.0
        return QColor(int(c.red() * d), int(c.green() * d), int(c.blue() * d))

    def _rim(self, a: float) -> QColor:
        """Edge light, so the dark parts read on a dark wallpaper."""
        return _alpha(_mix(QColor(_now["light"]), QColor(self.glow), 0.5), a * (0.55 if self.offline else 1))

    def _ring(self, p, cx, cy, busy):
        """Two arcs that turn faster the busier it is. Thinking runs a wave of ticks round the
        ring, working sends a light round the rim."""
        d, t = 0.55 if self.offline else 1.0, 0.0 if self.reduced_motion else self.t

        def pen(col, a, w):
            p.setPen(QPen(_alpha(col, a), w, Qt.SolidLine, Qt.FlatCap))

        def arc(r, start, sweep):           # degrees, clockwise like the other two drawings
            p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), int(-start * 16), int(-sweep * 16))

        p.setBrush(_alpha(_now["slate"], 0.62))
        pen(_now["steel"], 0.6 * d, 0.8)
        p.drawEllipse(QPointF(cx, cy), 44, 44)
        p.save()
        p.translate(cx, cy)
        p.setOpacity(p.opacity() * 0.7 * d)
        self._shapes(p, _now["back"])
        p.restore()
        p.setBrush(Qt.NoBrush)
        turn = (t * (10 + 80 * busy)) % 360
        pen(self.glow, (0.55 + 0.4 * busy) * d, 1.8)
        for k in (0, 180):
            arc(47.5, turn + k + 200, 50 + 30 * busy)
        if busy < 0.01:
            return
        if self.mood == "thinking":
            for i in range(36):
                a = math.radians(i * 10)
                wave = 0.5 + 0.5 * math.sin(a * 3 - t * 5)
                pen(self.glow, busy * (0.2 + 0.7 * wave), 1.3)
                p.drawLine(*(QPointF(cx + r * math.cos(a), cy + r * math.sin(a)) for r in (50.5, 51 + 4 * wave)))
        else:
            head = 35.0 if self.reduced_motion else (self.t * 300) % 360
            for i in range(8):
                pen(_now["warm"], busy * (1 - i / 8), 2.4)
                arc(52.5, head - i * 12, -12.5)
            a = math.radians(head)
            p.setPen(Qt.NoPen)
            p.setBrush(_alpha("#FFFFFF", busy))
            p.drawEllipse(QPointF(cx + 52.5 * math.cos(a), cy + 52.5 * math.sin(a)), 2.4, 2.4)

    def _sway(self) -> float:
        if self.reduced_motion:
            return 0.0
        if self.mood == "working":
            return 9 * math.sin(self.t * 1.9)      # leaning into one corner after the next
        if self.mood == "asleep" or self.offline:
            return 5 + 1.2 * math.sin(self.t * 0.8)
        return 2 * math.sin(self.t * 1.25) + 2.5 * self.springs["orb"].value * math.sin(self.t * 2.6)

    def _free_hand(self) -> tuple[QPointF, QPointF]:
        """Wrist and hand of the hand, with the wave and the strike blended in."""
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

    def _pilot(self, p, oy, rest):
        sq = self.springs["squash"].value * 0.03
        p.save()
        p.translate(60, 98 + oy + 3 * rest)
        p.rotate(self._sway())
        p.scale(1 + sq, 1 - sq)
        p.translate(0, -35)
        self._helmet(p)
        p.restore()
        p.save()
        p.translate(0, oy)
        self._gauntlet(p)
        p.restore()

    def _shapes(self, p, rows):
        """Filled shapes and lines (width > 0); the colour "glow" is the mood's."""
        for col, width, points in rows:
            tone = self._shade(self.glow if col == "glow" else col)
            if width:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(tone, width, Qt.SolidLine, Qt.FlatCap, Qt.RoundJoin))
                p.drawPolyline(_poly(points))
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(tone)
                p.drawPolygon(_poly(points))

    def _plates(self, p, first, last):
        self._shapes(p, (row[1:] for row in _now["plates"] if first <= row[0] <= last))

    def _helmet(self, p):
        lx, ly = self.springs["look_x"].value, self.springs["look_y"].value
        p.setBrush(Qt.NoBrush)
        p.setPen(_pen(self._rim(0.5), 3))
        p.drawPolygon(_poly(next(r[3] for r in _now["plates"] if r[0] == 0)))      # edge light
        self._plates(p, 0, GLASS - 1)
        v = QLinearGradient(0, -5, 0, 13)
        v.setColorAt(0.0, QColor(_now["glass"][0]))
        v.setColorAt(1.0, self._shade(_now["glass"][1]))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(v))
        p.drawPolygon(_poly(_now["visor"]))
        self._eyes(p, lx * 2.4, ly * 1.6)
        self._plates(p, GLASS + 1, 99)

    def _eyes(self, p, dx, dy):
        """Two eyes behind the glass, with a line of display round them."""
        sp = self.springs
        opened = max(0.0, sp["eye"].value * (1 - self.blink))
        col = (QColor(120, 130, 137) if self.offline else
               QColor("#FFFFFF") if self.t - self.flare_t < 0.6 else QColor(self.glow))
        awake = not self.offline and self.mood != "asleep"
        (ex, ey), (pen, width) = _now["eye_at"], _now["hud_pen"]
        for side in (-1, 1):
            p.save()
            p.scale(-side, 1)                   # the shapes are drawn for the left eye
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(_alpha(pen, 0.95) if awake else _alpha(_now["steel"], 0.35), width,
                          Qt.SolidLine, Qt.FlatCap))
            p.drawPolyline(_poly(_now["hud"]))
            p.translate(ex - side * dx, ey + dy)
            p.rotate(-sp["tilt"].value + 6 * sp["guard"].value)
            if self.mood == "happy" and not self.offline:
                for a, w in ((0.35, 5), (1, 2.4)):
                    p.setPen(_pen(_alpha(col, a), w))
                    p.drawPolyline(_poly(((-5, 2.2), (0, -2.8), (5, 2.2))))
            elif opened < 0.12:
                p.setPen(_pen(_alpha(col, 0.85), 1.5))
                p.drawLine(QPointF(-4.6, 0), QPointF(4.6, 1.6))
            else:
                halo = QRadialGradient(QPointF(0, 0), 9)
                halo.setColorAt(0.0, _alpha(col, 0.55))
                halo.setColorAt(1.0, _alpha(col, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(halo))
                p.drawEllipse(QPointF(0, 0), 9, 6.5)
                for k, tone in ((1, col), (0.55, _mix(col, QColor("#FFFFFF"), 0.75))):
                    p.setBrush(tone)
                    p.drawPolygon(_poly([(x - ex, y - ey) for x, y in _now["eye"]],
                                        k * sp["eye_w"].value, k * opened * 1.12))
            if side > 0 and self.t < self.spark_until:
                k = 1 - abs((self.spark_until - self.t) / 0.22 * 2 - 1)
                p.setPen(_pen(_alpha("#FFFFFF", k), 0.9))
                p.drawLine(QPointF(-4 - 4 * k, -2), QPointF(-4 + 4 * k, -2))
                p.drawLine(QPointF(-4, -2 - 4 * k), QPointF(-4, -2 + 4 * k))
            p.restore()

    def _gauntlet(self, p):
        """Fingers, then the back of the hand and the cuff (and what it holds) from the data."""
        e, h = self._free_hand()
        p.save()
        p.translate(h)
        p.rotate(math.degrees(math.atan2(h.y() - e.y(), h.x() - e.x())) + 90)   # fingers point up
        point = self.springs["hraise"].value > 0.35
        fingers = [(QPointF(x, -1), QPointF(x * 1.25, -(3.5 if point and i > 1 else ln)))
                   for i, (x, ln) in enumerate(zip((-4.2, -1.4, 1.4, 4.2), _now["fingers"]))]
        fingers.append((QPointF(-4, 3), QPointF(-8.6, -0.6)))
        palm = _poly(((-6.4, -3), (6.4, -3), (6.8, 3.6), (4.2, 8), (-4.2, 8), (-6.8, 3.6)))
        self._shapes(p, _now["behind"])
        p.setBrush(Qt.NoBrush)
        for col, wide, edge in ((self._rim(0.5), 5.8, 3.2), (_now["ink"], 4.4, 1.9),
                                (self._shade(_now["finger"]), 2.8, 0)):
            p.setPen(_pen(col, wide))
            for a, b in fingers:
                p.drawLine(a, b)
            if edge:
                p.setPen(_pen(col, edge))
                p.drawPolygon(palm)
        self._shapes(p, _now["hand"])
        p.restore()

    @staticmethod
    def _lamp(p, at, halo, halo_a, r, a):
        p.setPen(Qt.NoPen)
        p.setBrush(_alpha(_now["accent"], halo_a))
        p.drawEllipse(at, halo, halo)
        p.setBrush(_alpha("#FFFFFF", a))
        p.drawEllipse(at, r, r)

    def _orb(self, p, cx, cy, orb, back: bool):
        """Pointed at: one light circles it."""
        for i in range(6, -1, -1):
            a = self.t * 5 - i * 0.14
            x, y = 50 * math.cos(a), 12 * math.sin(a)
            if (y < 0) != back:
                continue
            at = QPointF(cx + x, cy + 24 + y)
            if i:
                p.setPen(Qt.NoPen)
                p.setBrush(_alpha(_now["accent"], (1 - i / 7) * orb))
                p.drawEllipse(at, 2.2 - i * 0.22, 2.2 - i * 0.22)
            else:
                self._lamp(p, at, 7, 0.35 * orb, 2.6, orb)

    def _strike(self, p, since):
        """A task finished: its shot runs out from the hand and plants a sign."""
        end = QPointF(112, 12)
        fade = 1.0 if since < 0.7 else max(0.0, 1 - (since - 0.7) / (STRIKE_S - 0.7))
        throw(p, self._free_hand()[1], end, since / 0.22, fade, 5, 6, since)
        sign(p, end, 11 * max(0.0, min(1.0, (since - 0.2) / 0.16)), fade)

    def _shield(self, p, cx, cy, f):
        """A warning sign that opens round it and fades."""
        if self.reduced_motion:
            r, a = 58.0, 0.6 * (1 - f)
        else:
            r, a = 46 + 16 * (1 - (1 - f) ** 3), (1 - f) ** 1.5
        def plate(k):
            return QPolygonF([QPointF(cx + r * k * x, cy + r * k * y) for x, y in _now["sign"]])

        p.setBrush(_alpha(_now["warm"], 0.1 * a))
        p.setPen(_pen(_alpha(_now["warm"], 0.95 * a), 3))
        p.drawPolygon(plate(1))
        p.setBrush(Qt.NoBrush)
        p.setPen(_pen(_alpha(_now["warm"], 0.5 * a), 1))
        p.drawPolygon(plate(0.9))

    def _zzz(self, p, cx, cy):
        for i in range(3):
            phase = (self.t * (0 if self.reduced_motion else 0.3) + i / 3) % 1.0
            f = QFont("Segoe UI Variable Display", int(7 + 4 * phase))
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.setPen(QColor(170, 184, 192, int(230 * (1 - phase))))
            p.drawText(QPointF(cx + 32 + 10 * phase, cy - 32 - 22 * phase), "z")

    def _badge(self, p, n):
        txt = str(n) if n < 100 else "99"
        f = QFont("Segoe UI Variable Text", 8)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        wdt = 18 if len(txt) == 1 else 24
        r = QRectF(98 - wdt / 2, 18, wdt, 18)
        p.setPen(QPen(QColor(20, 28, 34), 2))
        p.setBrush(QColor(_now["warm"]))
        p.drawRoundedRect(r, 9, 9)
        p.setPen(QColor(40, 26, 0))
        p.drawText(r, Qt.AlignCenter, txt)

    def _pill(self, p, text):
        f = QFont("Segoe UI Variable Text", 8)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        r = QRectF(2, 108, 42, 18)
        p.setPen(QPen(_alpha(_now["light"], 0.25), 1))
        p.setBrush(QColor(20, 28, 34, 240))
        p.drawRoundedRect(r, 9, 9)
        p.setPen(QColor(_now["light"]))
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
