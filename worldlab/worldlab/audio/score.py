"""Original score + sound design, synthesised from scratch (nothing sampled, nothing to license)."""
import json
from pathlib import Path
import numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt, fftconvolve

SR = 48000
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
T = lambda d: np.arange(int(d * SR)) / SR


def bp(x, lo, hi, o=2):
    if lo and hi: return sosfilt(butter(o, [lo, hi], "band", fs=SR, output="sos"), x)
    return sosfilt(butter(o, lo or hi, "high" if lo else "low", fs=SR, output="sos"), x)


class Bus:
    def __init__(self, dur): self.b = np.zeros((int(dur * SR) + SR * 6, 2), np.float64)
    def add(self, x, t, g=1.0, pan=0.0):
        i = int(t * SR); k = 0
        if i < 0: k, i = -i, 0
        x = x[k:]; n = min(len(x), len(self.b) - i)
        if n <= 0: return
        x = x[:n] if x.ndim == 2 else np.stack([x[:n] * np.cos((pan + 1) * np.pi / 4), x[:n] * np.sin((pan + 1) * np.pi / 4)], 1) * 1.2
        self.b[i:i + n] += x * g


def piano(m, d=4.0, v=1.0):
    t = T(d); f = hz(m); y = sum(np.sin(2 * np.pi * f * k * np.sqrt(1 + 4e-4 * k * k) * t) * np.exp(-t * (.7 + .55 * k) * (f / 260) ** .5) / k ** (2.1 - .5 * v) for k in range(1, 9))
    return y * np.minimum(1, t / .006) * np.minimum(1, (d - t) / .1) * .3 * v + bp(np.random.default_rng(m).normal(size=len(t)), 200, 900) * np.exp(-t * 60) * .05 * v


def strings(ms, d, bright=1400, a=1.0, r=1.2, seed=0):
    t = T(d + r); g = np.random.default_rng(seed); out = np.zeros((len(t), 2))
    for m in ms:
        for k in range(5):
            f = hz(m) * 2 ** (g.normal(0, 7) / 1200); ph = np.cumsum(f * (1 + .0028 * np.sin(2 * np.pi * g.uniform(4.6, 5.6) * t + g.uniform(0, 6)))) / SR + g.random(); saw = 2 * (ph % 1) - 1; p = g.uniform(-.8, .8)
            out += np.stack([saw * np.cos((p + 1) * np.pi / 4), saw * np.sin((p + 1) * np.pi / 4)], 1)
    env = np.minimum(1, t / a) ** 1.3 * np.clip((d + r - t) / r, 0, 1) ** 1.5
    return np.stack([bp(out[:, c], None, bright) for c in (0, 1)], 1) * env[:, None] * .05 / len(ms) ** .5


def drum(f0=52, d=1.4, hit=.5, seed=0):
    t = T(d); ph = np.cumsum(f0 * (1 + 1.6 * np.exp(-t * 32))) / SR; n = np.random.default_rng(seed).normal(size=len(t))
    return np.sin(2 * np.pi * ph) * np.exp(-t * 3.6) + bp(n, 120, 900) * np.exp(-t * 26) * hit


def pluck(m, d=.9):
    t = T(d); f = hz(m); return (np.sin(2 * np.pi * f * t) + .35 * np.sin(4 * np.pi * f * t) * np.exp(-t * 8) + .12 * np.sin(2 * np.pi * f * 3.01 * t) * np.exp(-t * 14)) * np.exp(-t * 5.5) * np.minimum(1, t / .004)


def swell(d, seed=0, lo=300, hi=5000):
    t = T(d); n = np.random.default_rng(seed).normal(size=len(t)); u = t / d; return (bp(n, lo, hi) * u ** 3 + bp(n, None, 220) * u ** 2) * np.clip((d - t) / .04, 0, 1)


def bell(m, d=6):
    t = T(d); f = hz(m); return sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t * k) for r, a, k in ((.5, .5, .5), (1, 1, .7), (1.19, .5, 1), (1.56, .35, 1.4), (2, .5, 1.6), (2.74, .25, 2.6), (3.76, .15, 4))) * np.minimum(1, t / .003) * .3


# ------------------------------------------------------------------ environments
def noise_bed(d, seed): return np.random.default_rng(seed).normal(size=(int(d * SR), 2))
def fades(x, a=.5, r=.5):
    n = len(x); e = np.minimum(1, np.minimum(np.arange(n) / (a * SR), (n - np.arange(n)) / (r * SR))); return x * (e[:, None] if x.ndim == 2 else e)
def filt(x, lo, hi): return np.stack([bp(x[:, c], lo, hi) for c in (0, 1)], 1)
def sea(d, seed=1):
    t = T(d); m = .45 + .55 * np.sin(2 * np.pi * t / 4.7 + seed) ** 2; return fades(filt(noise_bed(d, seed), 120, 1500) * m[:, None]) * .5
def wind(d, seed=2, f=420):
    t = T(d); m = .5 + .3 * np.sin(2 * np.pi * t / 3.9) + .2 * np.sin(2 * np.pi * t / 1.7 + 1); return fades(filt(noise_bed(d, seed), 150, f) * m[:, None])
def fire(d, seed=3, rate=16):
    g = np.random.default_rng(seed); x = filt(noise_bed(d, seed), 80, 500) * .18
    for _ in range(int(d * rate)):
        i = int(g.uniform(0, d - .05) * SR); n = int(g.uniform(.002, .014) * SR); x[i:i + n] += (g.normal(size=n) * np.exp(-np.arange(n) / n * 5) * g.uniform(.2, 1.3))[:, None] * [g.uniform(.4, 1), g.uniform(.4, 1)]
    return fades(filt(x, 60, 7000))
def birds(d, seed=4, n=9):
    g = np.random.default_rng(seed); x = np.zeros((int(d * SR), 2))
    for _ in range(n):
        f, t0, p = g.uniform(2300, 4600), g.uniform(0, max(d - 1, .1)), g.uniform(.15, .85)
        for k in range(g.integers(2, 6)):
            t = T(g.uniform(.05, .11)); y = np.sin(2 * np.pi * np.cumsum(f * (1 + g.uniform(-.25, .25) * t / t[-1] + .03 * np.sin(2 * np.pi * 45 * t))) / SR) * np.sin(np.pi * t / t[-1]) ** 2; i = int((t0 + k * .14) * SR); m = max(0, min(len(y), len(x) - i)); x[i:i + m] += y[:m, None] * [p, 1 - p]
    return x * .12
def crickets(d, seed=5):
    t = T(d); y = sum(np.sin(2 * np.pi * f * t) * (np.sin(2 * np.pi * r * t + p) > .2) * (np.sin(2 * np.pi * .9 * t + p) > -.2) for f, r, p in ((4300, 31, 0), (4750, 27, 2), (3900, 24, 4))); return fades(np.stack([y, np.roll(y, 700)], 1) * .02)
def murmur(d, seed=6, n=26, f=(110, 260), loud=1.0):
    """Wordless crowd: formant-filtered buzzes."""
    g = np.random.default_rng(seed); t = T(d); x = np.zeros((len(t), 2))
    for _ in range(n):
        f0 = g.uniform(*f); s = np.interp(t, np.linspace(0, d, int(d * 4) + 2), g.uniform(.86, 1.2, int(d * 4) + 2)); b = 2 * ((np.cumsum(f0 * s) / SR) % 1) - 1; e = np.clip(np.interp(t, np.linspace(0, d, int(d * 5) + 2), g.uniform(-.6, 1, int(d * 5) + 2)), 0, 1)
        y = bp(b, *(lambda c: (c * .8, c * 1.25))(g.uniform(420, 800))) + .5 * bp(b, *(lambda c: (c * .85, c * 1.2))(g.uniform(1000, 2100))); p = g.uniform(.1, .9); x += (y * e)[:, None] * [p, 1 - p]
    return fades(x / n ** .5 * loud)


def reverb(x, d=2.8, seed=9, damp=4200):
    t = T(d); ir = np.random.default_rng(seed).normal(size=(len(t), 2)) * np.exp(-t * 6.9 / d)[:, None]; ir = filt(ir, 180, damp); ir /= np.sqrt((ir ** 2).sum(0)); return np.stack([fftconvolve(x[:, c], ir[:, c])[:len(x)] for c in (0, 1)], 1)


# ------------------------------------------------------------------ pilot score: cues follow the shot timeline
def pilot(tl, lines):
    S = {s["id"]: (s["start"], s["end"] - s["start"]) for s in tl["shots"]}; D = tl["duration"]; mu, fx = Bus(D), Bus(D); L = lambda k: next(l["start"] for l in lines if k in l["text"])
    # 1-2 warmth, wonder
    t, d = S["s1"]; fx.add(fire(d + .6), t, .55); fx.add(murmur(d + .6, 6, 24), t, .16); fx.add(sea(d + 1), t, .20); fx.add(birds(d, 4, 6), t, .5)
    for i, (dt, m) in enumerate(((0, 62), (.0, 50), (1.25, 69), (1.9, 66), (2.55, 74), (3.2, 73), (3.85, 69))): mu.add(piano(m, 5, .8), t + .05 + dt, .5, (-.2, .1, .25)[i % 3])
    mu.add(strings([50, 57, 62, 66], d, 900, 2.2), t, .9); fx.add(swell(1.5, 1), t + d - 1.5, .10)
    t, d = S["s2"]; mu.add(strings([43, 55, 62, 67, 71], d * .5, 1700, .5), t, 1.15); mu.add(strings([45, 57, 61, 64, 69, 76], d * .5, 2000, .4), t + d * .5, 1.15); mu.add(drum(48, 2), t, .55); fx.add(sea(d + 1, 7), t, .32); fx.add(wind(d + .6), t, .22)
    for i, m in enumerate((67, 71, 74, 79, 78, 74, 76, 81)): mu.add(piano(m, 3, .8), t + i * d / 8, .36, (-1) ** i * .3)
    # 3 growth: ostinato
    t, d = S["s3"]; b = d / 16
    for i in range(16): c = [50, 57, 62, 66, 69, 66, 62, 57] if i < 8 else [47, 54, 59, 62, 66, 62, 59, 54]; mu.add(pluck(c[i % 8] + 12), t + i * b, .26, (-1) ** i * .4); mu.add(drum(60, .5, .9, i), t + i * b, .20 if i % 4 else .42)
    mu.add(strings([50, 57, 62, 66], d / 2, 1500, .4), t, .8); mu.add(strings([47, 54, 59, 62], d / 2, 1500, .4), t + d / 2, .8); fx.add(birds(d, 9, 9), t, .4); fx.add(wind(d), t, .15); fx.add(swell(1.1, 5), t + d - 1.1, .18)
    for i in range(6): fx.add(bp(np.random.default_rng(i).normal(size=int(.09 * SR)), 500, 2600) * np.exp(-T(.09) * 60), t + .5 + i * .68, .5, (-1) ** i * .5)      # axes
    # 4 war
    t, d = S["s4"]; mu.add(drum(40, 2.6, .4), t, 1.2); mu.add(strings([38, 45, 50, 53], d - .6, 700, .8), t, 1.2); mu.add(strings([62, 63], d - 1.2, 1500, 3.2, .3, 4), t + .4, .55); fx.add(crickets(d * .55), t, .7); fx.add(fire(d, 13, 20), t, .5); fx.add(wind(d, 8, 300), t, .35)
    for k, g in (("Not over food", .75), ("Over wood", 1.25)): mu.add(drum(42, 2.2, .7), L(k) - .06, g)
    q = np.cumsum(np.r_[0, np.linspace(.42, .17, 11)]); q = q[q < d * .34]
    for i, x in enumerate(q): mu.add(drum(56, .6, 1, i), t + d * .66 + x, .30 + .05 * i, (-1) ** i * .3)
    fx.add(murmur(d * .36, 16, 34, (120, 330), 1.6), t + d * .66, .55); fx.add(swell(1.3, 3), t + d - 1.3, .35)
    # 5 forest
    t, d = S["s5"]; b = d / 12; mu.add(drum(38, 3, .5), t, 1.3)
    for i in range(12): mu.add(pluck([50, 53, 57, 58][i % 4] + 12), t + i * b, .22, (-1) ** i * .5); mu.add(strings([38 if i < 6 else 34], b * .5, 900, .02, .1, i), t + i * b, 1.0)
    mu.add(strings([50, 53, 57, 65], d / 2, 1600, .5), t, .85); mu.add(strings([46, 53, 58, 65], d / 2, 1900, .5), t + d / 2, .9); fx.add(fire(d * .5, 23, 30), t + d * .5, .8); fx.add(wind(d + .5, 9), t, .3)
    # 6 plague
    t, d = S["s6"]; mu.add(bell(50), t + .05, .75); mu.add(bell(50), t + d * .52, .5); mu.add(strings([46, 53, 57, 61], d, 650, 1.8), t, .9); fx.add(wind(d + .4, 11, 380), t, .5); fx.add(sea(d, 12), t, .2)
    for i, m in enumerate((69, 65, 64, 57)): mu.add(piano(m, 4, .5), t + .9 + i * 1.15, .42, .2)
    # 7 dawn, unresolved
    t, d = S["s7"]; w = L("And war came"); fx.add(birds(w - t, 31, 8), t, .4); fx.add(sea(d, 14), t, .25); fx.add(wind(d, 15), t, .2); mu.add(strings([43, 50, 59, 62], (w - t) / 2, 1200, 1.0), t, 1.0); mu.add(strings([45, 52, 61, 64, 69], (w - t) / 2, 1700, .8), t + (w - t) / 2, 1.05)
    for i, m in enumerate((74, 71, 67, 69, 73, 76)): mu.add(piano(m, 4, .7), t + .2 + i * (w - t) / 6, .40, (-1) ** i * .25)
    fx.add(swell(1.2, 8), w - 1.25, .25); mu.add(drum(36, 4, .6), w - .05, 1.5); mu.add(strings([38, 45, 50, 53, 57], D - w - 1.0, 1100, .15, 1.4), w, 1.3); mu.add(piano(50, 6), w, .6); mu.add(piano(81, 6, .6), w + 1.45, .35); mu.add(drum(34, 3, .3), D - 1.5, 1.1)
    return mu, fx


def mix(audio: Path, cue=pilot):
    tl = json.loads((audio / "timeline.json").read_text()); v, _ = sf.read(audio / "voice.wav"); mu, fx = cue(tl, tl["lines"]); n = int(tl["duration"] * SR)
    m = mu.b + .32 * reverb(mu.b); e = fx.b + .12 * reverb(fx.b, 1.6, 10); m, e = m[:n], e[:n]; v = np.pad(v, (0, max(0, n - len(v))))[:n]
    v = bp(v, 75, None); v = v + .22 * bp(v, 2600, 6500, 1); env = np.sqrt(np.convolve(v ** 2, np.ones(2400) / 2400, "same")); v = v * (np.maximum(env, 1e-4) / .11).clip(.3, 4) ** -.28
    on = np.convolve((env > .012).astype(float), np.hanning(int(.45 * SR)) / np.hanning(int(.45 * SR)).sum(), "same").clip(0, 1); duck = 1 - .52 * on      # music breathes around the voice
    m *= .115 / (np.sqrt((m ** 2).mean()) + 1e-9); e *= .030 / (np.sqrt((e ** 2).mean()) + 1e-9)
    y = np.stack([v, v], 1) * 1.05 + .035 * reverb(np.stack([v, v], 1), 1.1, 12)[:n] + (m * .62 + e) * duck[:, None]; k = int(.7 * SR); y[-k:] *= np.linspace(1, 0, k)[:, None] ** 1.5; y = np.tanh(y * 1.1) / 1.1
    sf.write(audio / "mix_raw.wav", y, SR); return tl
