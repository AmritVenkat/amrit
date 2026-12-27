"""Two claps wake Akshaya. The claps are made up: short bursts of noise."""

import numpy as np
import pytest

from amrit.clap import Claps

SR = 16000


def sound(*claps, tone=False, secs=3.0, tau=0.01):
    rng = np.random.default_rng(3)
    x = rng.normal(0, 0.001, int(SR * secs))
    t = np.arange(int(SR * 0.3)) / SR
    for at, loud in claps:
        burst = np.sin(2 * np.pi * 180 * t) if tone else rng.uniform(-1, 1, len(t))
        i = int(at * SR)
        x[i:i + len(t)] += (loud * burst * np.exp(-t / tau))[:len(x) - i]
    return x.astype("float32")


def heard(x):
    c = Claps()
    return [i / 10 for i in range(len(x) // 1600) if c.feed(x[i * 1600:(i + 1) * 1600])]


@pytest.mark.parametrize("gap", [0.2, 0.35, 0.55])
def test_two_claps_are_heard_once_soon_after(gap):
    got = heard(sound((1.0, 0.8), (1.0 + gap, 0.6)))
    assert len(got) == 1 and 1.2 + gap <= got[0] <= 1.8 + gap


@pytest.mark.parametrize("claps", [
    [(1.0, 0.8)],                                       # one
    [(0.6, 0.8), (0.95, 0.8), (1.3, 0.8)],              # three
    [(0.5 + 0.13 * i, 0.7) for i in range(15)],         # applause
    [(1.0, 0.9), (1.4, 0.1)],                           # very uneven
    [(0.5, 0.8), (1.6, 0.8)],                           # too far apart
])
def test_other_clapping_is_not_a_call(claps):
    assert heard(sound(*claps)) == []


def test_knocks_and_long_noise_are_not_claps():
    assert heard(sound((1.0, 0.8), (1.35, 0.8), tone=True, tau=0.02)) == []
    assert heard(sound((1.0, 0.8), (1.35, 0.8), tau=0.12)) == []
