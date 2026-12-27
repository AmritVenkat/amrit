"""Two claps wake Akshaya (part of hands-free, see wake.py). Plain arithmetic, no model.

A clap is a jump out of near silence that is loud, noisy (not a tone or a vowel) and gone again
within a tenth of a second. Exactly two of them, evenly loud, with quiet before, between and
after, are the call. Applause, music, typing and talk break one of those rules. Nothing is kept
but a few numbers about the last second.
"""

from __future__ import annotations

import numpy as np

FRAME = 80                 # 5 ms at 16 kHz
LOUD = 0.06                # a clap's peak loudness (rms of 5 ms)
JUMP = 8.0                 # times louder than the moment before
NOISY = 0.35               # share of the energy that is hiss; vowels and knocks are far below
GONE_MS, GONE = 90, 0.12   # how much is left of it after this long
GAP_MS = (140, 700)        # between the two
QUIET_MS = 300             # before the first and after the second (longer after a slow pair, so
                           # that a third clap in the same rhythm is noticed)
EVEN = 4.0                 # the louder one is at most this many times the other


class Claps:
    """feed(block) -> True when two claps are complete (`QUIET_MS` after the second)."""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self._t = 0                                  # frames so far
        self._floor = 0.01
        self._before = np.zeros(4)                   # the last 20 ms
        self._open: tuple | None = None              # (frame, peak) of a jump still ringing out
        self._claps: list[tuple[int, float]] = []
        self._noise = -10 ** 6                       # frame of the last sound that was no clap

    def feed(self, block) -> bool:
        x = np.asarray(block, dtype="float32")
        x = x[:len(x) // FRAME * FRAME].reshape(-1, FRAME)
        rms = np.sqrt((x * x).mean(axis=1))
        if self._open is None and not self._claps and rms.max(initial=0.0) < LOUD:
            self._t += len(rms)                      # the usual case: nothing loud at all
            if len(rms) >= 4:
                self._before = rms[-4:]
            self._floor += 0.1 * (float(np.median(rms)) - self._floor)
            if rms.max(initial=0.0) > max(0.03, 6 * self._floor):
                self._noise = self._t
            return False
        hiss = (np.diff(x, axis=1) ** 2).mean(axis=1) / (2 * (x * x).mean(axis=1) + 1e-9)
        return any([self._frame(float(r), float(h)) for r, h in zip(rms, hiss)])

    def _frame(self, rms: float, hiss: float) -> bool:
        self._t += 1
        t, before = self._t, float(self._before[:3].mean())    # not the last 5 ms: a clap may start in it
        self._before = np.append(self._before[1:], rms)
        ms = 1000 * FRAME // 16000
        if self._open is not None:
            start, peak, hissy = self._open
            if (t - start) * ms <= 15:               # still rising
                self._open = (start, max(peak, rms), max(hissy, hiss))
            elif (t - start) * ms >= GONE_MS:
                self._open = None
                if rms < max(GONE * peak, 0.02) and hissy >= NOISY:
                    self._clap(start, peak)
                else:
                    self._no(t)
            return False
        if rms >= LOUD and rms >= JUMP * max(before, 0.002):
            self._open = (t, rms, hiss)
            return False
        if rms >= max(LOUD * 0.6, 0.25 * max([p for _, p in self._claps], default=0.0)):
            self._no(t)                              # some other loud sound
            return False
        if len(self._claps) == 1 and (t - self._claps[0][0]) * ms > GAP_MS[1]:
            self._claps = []
        if len(self._claps) == 2:
            gap = (self._claps[1][0] - self._claps[0][0]) * ms
            if (t - self._claps[1][0]) * ms >= max(QUIET_MS, 1.3 * gap):
                self._claps = []
                return True
        return False

    def _no(self, t: int) -> None:
        self._claps, self._noise = [], t

    def _clap(self, t: int, peak: float) -> None:
        ms = 1000 * FRAME // 16000
        if not self._claps:
            if (t - self._noise) * ms >= QUIET_MS:
                self._claps = [(t, peak)]
            else:
                self._noise = t
            return
        first, loud = self._claps[-1]
        gap = (t - first) * ms
        if len(self._claps) == 1 and GAP_MS[0] <= gap <= GAP_MS[1] and max(peak, loud) <= EVEN * min(peak, loud):
            self._claps.append((t, peak))
        else:                                        # a third one, or an uneven pair: applause, a door
            self._no(t)
