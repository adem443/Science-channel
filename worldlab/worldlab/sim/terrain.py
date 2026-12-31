"""Procedural island: fractal relief, priority-flood hydrology, moisture and biomes.

Everything downstream (simulation AND renderer) reads the same `World`, so what
the viewer sees is the terrain the agents actually lived on.
"""
from __future__ import annotations
import heapq
from dataclasses import dataclass
import numpy as np
from scipy import ndimage as ndi


def fbm(n, rng, octaves=7, base=3, gain=0.5, ridged=False):
    out = np.zeros((n, n)); amp = 1.0; tot = 0.0
    for o in range(octaves):
        f = base * 2 ** o
        if f > n // 2:
            break
        g = rng.normal(size=(f + 3, f + 3))
        yy, xx = np.mgrid[0:n, 0:n] / n * f + 1
        v = ndi.map_coordinates(g, [yy, xx], order=3, mode="nearest")
        if ridged:
            v = 1 - np.abs(v) * 1.4
        out += amp * v; tot += amp; amp *= gain
    return out / tot


@dataclass
class World:
    size_km: float
    height: np.ndarray      # metres, sea level = 0
    flow: np.ndarray        # upstream catchment, cells
    river: np.ndarray       # bool
    moisture: np.ndarray    # 0..1
    slope: np.ndarray       # rise / run
    forest0: np.ndarray     # initial tree cover 0..1
    fresh: np.ndarray       # freshwater access 0..1

    @property
    def n(self):
        return self.height.shape[0]

    @property
    def cell_m(self):
        return self.size_km * 1000 / self.n

    @property
    def land(self):
        return self.height > 0

    def save(self, path):
        np.savez_compressed(path, **self.__dict__)

    @classmethod
    def load(cls, path):
        d = np.load(path)
        return cls(**{k: (float(d[k]) if d[k].ndim == 0 else d[k]) for k in d.files})


N8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def _hydrology(h):
    """Priority-flood depression filling + D8 flow accumulation."""
    n = h.shape[0]
    filled = h.copy(); parent = np.full(n * n, -1, np.int64)
    done = h <= 0
    edge = done & ndi.binary_dilation(~done)
    q = [(float(h[i, j]), int(i), int(j)) for i, j in zip(*np.where(edge))]
    heapq.heapify(q); order = []
    while q:
        z, i, j = heapq.heappop(q)
        for di, dj in N8:
            a, b = i + di, j + dj
            if 0 <= a < n and 0 <= b < n and not done[a, b]:
                done[a, b] = True
                filled[a, b] = max(filled[a, b], z + 1e-3)
                parent[a * n + b] = i * n + j
                order.append(a * n + b)
                heapq.heappush(q, (filled[a, b], a, b))
    acc = np.ones(n * n)
    for c in reversed(order):
        if parent[c] >= 0:
            acc[parent[c]] += acc[c]
    return filled, acc.reshape(n, n)


def make_island(seed: int, n=384, size_km=16.0, peak_m=1150.0) -> World:
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[-1:1:n * 1j, -1:1:n * 1j]
    wx, wy = fbm(n, rng, 5, 2) * .38, fbm(n, rng, 5, 2) * .38
    r = np.hypot(x + wx, (y + wy) * 1.15)
    mask = np.clip(1 - (r / .80) ** 2.4, -1, 1)
    rough, ridge = fbm(n, rng, 7, 3), fbm(n, rng, 6, 3, ridged=True)
    px, py = rng.uniform(-.25, .25, 2)
    massif = np.exp(-((x - px + wx * .5) ** 2 + (y - py + wy * .5) ** 2) / .075)
    h = mask * .30 + rough * .13 * np.clip(mask + .35, 0, 1) + massif * (.45 + .55 * ridge)
    h = h - .055
    h = np.where(h > 0, np.maximum(h, 0) ** 1.25, h)
    edge = np.clip((1 - np.maximum(np.abs(x), np.abs(y))) / .10, 0, 1)
    h = np.where(edge < 1, np.minimum(h, -.05 + .05 * edge), h)
    h = np.where(h > 0, h / h.max() * peak_m, h * 700)
    lab, k = ndi.label(h > 0)
    if k > 1:                                  # keep main island + sizeable islets
        sz = ndi.sum(h > 0, lab, range(1, k + 1))
        for i, s in enumerate(sz):
            if s < 25:
                h[lab == i + 1] = -2.0
    # carve valleys: two passes of stream-power style incision
    for _ in range(3):
        filled, acc = _hydrology(h)
        cut = np.clip(np.log1p(acc) - 3.2, 0, None) * 11
        cut = ndi.gaussian_filter(cut, 1.1)
        h = np.where(h > 0, np.maximum(filled - cut * np.clip(filled / 120, 0, 1), .6), h)
    h, acc = _hydrology(h)
    river = (acc > n * n / 700) & (h > 0)
    cell = size_km * 1000 / n
    gy, gx = np.gradient(ndi.gaussian_filter(h, 1), cell)
    slope = np.hypot(gx, gy)
    d_river = ndi.distance_transform_edt(~river) * cell
    moisture = np.clip(.45 + fbm(n, rng, 4, 2) * .35 + .35 * np.exp(-d_river / 500) + .15 * (h / peak_m), 0, 1)
    land = h > 0
    forest = np.clip(moisture * 1.5 - .25, 0, 1) * np.clip(1.25 - slope * 1.3, 0, 1)
    forest *= np.clip(1.5 - h / (peak_m * .55), 0, 1) * np.clip((h - 3) / 12, 0, 1) * land
    forest *= np.clip(.75 + fbm(n, rng, 6, 6) * 1.1, 0, 1)
    fresh = np.exp(-d_river / 700) * land
    return World(size_km, h, acc, river, moisture, slope, forest, fresh)
