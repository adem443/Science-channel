"""The whole-island miniature, driven frame by frame by simulation state. 1 unit = 100 m."""
import math
import numpy as np
import bpy
from scipy import ndimage as ndi
from ..sim.terrain import World, fbm
from . import assets as A
from .core import M, Scatter, asset_collection, hexc, lerp, mesh_from, obj, smooth

U = 100.0          # metres per unit
VEX = 1.55         # vertical exaggeration
PEOPLE_PER_HOUSE = 9


class History:
    def __init__(self, run):
        d = np.load(run / "snaps.npz"); self.years = d["years"]; self.F = np.stack([d[f"F{y}"] for y in self.years]); self.S = [d[f"S{y}"] for y in self.years]

    def forest(self, y):
        i = np.interp(y, self.years, np.arange(len(self.years))); a = int(i); b = min(a + 1, len(self.years) - 1); return lerp(self.F[a], self.F[b], i - a)

    def towns(self, y):
        i = np.interp(y, self.years, np.arange(len(self.years))); a = int(i); b = min(a + 1, len(self.years) - 1); f = i - a; out = {}
        A_, B_ = ({int(r[0]): r for r in self.S[k]} for k in (a, b))
        for k in A_.keys() | B_.keys():
            p, q = A_.get(k), B_.get(k); base = (p if p is not None else q).copy()
            base[3] = lerp(p[3] if p is not None else 0, q[3] if q is not None else 0, f); out[k] = base
        return out


def grid_mesh(X, Y, Z, name):
    n, m = Z.shape; me = bpy.data.meshes.new(name); v = np.stack([X, Y, Z], -1).reshape(-1, 3).astype(np.float32)
    i = np.arange(n * m).reshape(n, m); q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
    me.vertices.add(len(v)); me.vertices.foreach_set("co", v.ravel()); me.loops.add(q.size); me.loops.foreach_set("vertex_index", q.ravel().astype(np.int32))
    me.polygons.add(len(q)); me.polygons.foreach_set("loop_start", np.arange(0, q.size, 4, dtype=np.int32)); me.polygons.foreach_set("use_smooth", np.ones(len(q), bool))
    me.update(); me.validate(); return me


def add_attr(me, name, a):
    a = np.asarray(a, np.float32); at = me.attributes.new(name, "FLOAT" if a.ndim == 1 else "FLOAT_COLOR", "POINT")
    if a.ndim == 1: at.data.foreach_set("value", a)
    else: at.data.foreach_set("color", np.concatenate([a, np.ones((len(a), 1), np.float32)], 1).ravel())


class Island:
    def __init__(self, world: World, hist: History, y0, y1, res=1100, trees=30000, night=False, seed=3):
        self.w, self.h = world, hist; self.L = world.size_km * 1000 / U; self.rng = np.random.default_rng(seed); n = world.n
        z = ndi.zoom(world.height, res / n, order=3, mode="nearest", grid_mode=True); z0 = z.copy()
        det = fbm(res, np.random.default_rng(9), 7, 24, .6) * 22 + fbm(res, np.random.default_rng(10), 5, 60, .6, True) * 14 * np.clip(z / 500, 0, 1)
        z = np.where(z > 0, z + det * np.clip(z / 60, 0, 1), z)
        riv = ndi.gaussian_filter(ndi.zoom(world.river.astype(float) * np.clip(np.log10(world.flow + 1) - 1.8, .3, 2), res / n, order=1, mode="nearest", grid_mode=True), 1.3)
        riv = np.clip(riv * 1.9, 0, 1) * (z > 0)
        z = z - riv * 9
        self.Z = z / U * VEX; self.res = res; s = self.L
        yy, xx = np.mgrid[0:res, 0:res] / (res - 1); X, Y = (xx - .5) * s, (.5 - yy) * s
        me = grid_mesh(X, Y, self.Z, "terrain"); add_attr(me, "colA", self._ground(y0, z, riv)); add_attr(me, "colB", self._ground(y1, z, riv)); add_attr(me, "riv", riv.ravel())
        m = M("terrain"); self.mix = "mix"; c = m.mix(m.value("mix"), m.attr("colA").outputs["Color"], m.attr("colB").outputs["Color"])
        d = m.noise(2.2, 4); d2 = m.noise(14, 1); c = m.mix(.55, c, m.mix(m.ramp(d, .3, .7), (.28, .28, .28, 1), (.72, .72, .72, 1)), "SOFT_LIGHT")
        r = m.attr("riv").outputs["Fac"]; wet = m.ramp(r, .32, .5); c = m.mix(wet, c, hexc("2f6f7d"))
        rough = m.math("SUBTRACT", .95, m.math("MULTIPLY", wet, .8))
        me.materials.append(m.done(m.bsdf(c, rough, m.bump(m.math("ADD", d, m.math("MULTIPLY", d2, .4)), .45, .25), spec=.3))); self.ter = obj(me, "terrain"); self.tmat = m.m
        self._water(z0); self._trees(trees); self._towns(night)

    def height(self, x, y):
        i = np.clip((.5 - np.asarray(y) / self.L) * (self.res - 1), 0, self.res - 1); j = np.clip((np.asarray(x) / self.L + .5) * (self.res - 1), 0, self.res - 1)
        r = ndi.map_coordinates(self.Z, [np.atleast_1d(i), np.atleast_1d(j)], order=1); return r if np.ndim(x) else float(r[0])

    def xy(self, cy, cx):                      # simulation cell -> scene
        n = self.h.F.shape[1]; return ((cx + .5) / n - .5) * self.L, (.5 - (cy + .5) / n) * self.L

    def sample(self, F, x, y):
        n = F.shape[0]; return ndi.map_coordinates(F, [(.5 - y / self.L) * n - .5, (x / self.L + .5) * n - .5], order=1, mode="nearest")

    def _ground(self, year, z, riv):
        res = self.res; up = lambda a: ndi.zoom(a, res / a.shape[0], order=1, mode="nearest", grid_mode=True); lin = lambda h: np.array(hexc(h)[:3])
        F = np.clip(up(self.h.forest(year)), 0, 1)[..., None]; K = np.clip(up(self.h.F[0]), 0, 1)[..., None]; moist = np.clip(up(self.w.moisture), 0, 1)[..., None]
        gy, gx = np.gradient(z, self.w.size_km * 1000 / res); sl = np.hypot(gx, gy)[..., None]; e = z[..., None]
        nz = fbm(res, np.random.default_rng(4), 6, 20)[..., None]
        c = lerp(lin("a59a55"), lin("76904a"), np.clip(moist * 1.5 - .35 + nz * .25, 0, 1)); c = lerp(c, lin("35502a"), np.clip(F * 1.7, 0, .9))
        c = lerp(c, lin("9a7b4f"), np.clip((K - F) * 1.7 - .1 + nz * .15, 0, .85))                    # cleared land goes dry
        c = lerp(c, lin("7f776c"), smooth(.55, .95, sl + nz * .06)); c = lerp(c, lin("8f8a84"), smooth(560, 820, e + nz * 90)); c = lerp(c, lin("e9edf2"), smooth(985, 1050, e + nz * 60) * (1 - smooth(1.0, 1.6, sl)))
        c = lerp(c, lin("e3cd9b"), 1 - smooth(5, 13, e + nz * 3)); c = lerp(c, lin("c9b98a"), 1 - smooth(-14, 2, e)); c = lerp(c, lin("2c6f7a"), 1 - smooth(-60, -8, e))
        for r in self.h.towns(year).values():                                                       # trodden earth around towns
            i, j = (r[1] + .5) / self.h.F.shape[1] * res, (r[2] + .5) / self.h.F.shape[1] * res; R = 6 + 1.35 * math.sqrt(max(r[3], 0)) ** .9
            a, b = np.ogrid[:res, :res]; d = np.hypot(a - i, b - j)[..., None]; c = lerp(c, lin("b0966b"), np.clip(1.25 - d / R + nz * .25, 0, .75) * (e > 4))
        return c.reshape(-1, 3)

    def _water(self, z):
        n = 500; ext = self.L * 1.0; g = np.linspace(-.5, .5, n) * ext; X, Y = np.meshgrid(g, -g)
        dep = ndi.zoom(z, n / self.res, order=1, mode="nearest", grid_mode=True); shore = ndi.distance_transform_edt(dep < 0) * ext / n
        far = np.maximum(np.abs(X), np.abs(Y)) / (ext / 2); me = grid_mesh(X, Y, np.zeros_like(X), "sea"); shore = np.maximum(shore, smooth(.955, 1, far) * 40); add_attr(me, "shore", shore.ravel())
        m = M("sea"); s = m.attr("shore").outputs["Fac"]; w = m.value("wt"); n1 = m.noise(1.1, 2, w=w); n2 = m.noise(.05, 1)
        c = m.mix(m.ramp(s, 0, 5), hexc("49b3ad"), hexc("14647a")); c = m.mix(m.ramp(s, 4, 26), c, hexc("0a3350")); c = m.mix(m.math("MULTIPLY", m.ramp(n2, .4, .7), .35), c, hexc("0e4a66"))
        band = m.math("SINE", m.math("ADD", m.math("MULTIPLY", s, 3.6), m.math("ADD", m.math("MULTIPLY", w, 5.0), m.math("MULTIPLY", n1, 5))))
        foam = m.math("MULTIPLY", m.math("MULTIPLY", m.ramp(band, .55, .95), m.math("SUBTRACT", 1, m.ramp(s, .3, 2.6))), m.ramp(n1, .3, .6)); foam = m.math("MAXIMUM", foam, m.math("SUBTRACT", 1, m.ramp(s, .0, .45)))
        c = m.mix(m.math("MULTIPLY", foam, .85), c, (.93, .96, .95, 1)); sh = m.bsdf(c, m.math("ADD", .13, m.math("MULTIPLY", foam, .6)), m.bump(n1, .32, .16), spec=.5)
        mt = m.done(sh); me.materials.append(mt); obj(me, "sea"); self.smat = mt; o = 900
        f = mesh_from([(-o, -o, -.02), (o, -o, -.02), (o, o, -.02), (-o, o, -.02)], [(0, 1, 2, 3)], "far", [mt]); add_attr(f, "shore", np.full(4, 40.)); obj(f, "far")

    def _trees(self, n):
        r = self.rng; K = self.h.F[0]; P = []
        while sum(map(len, P)) < n:
            q = r.uniform(-.5, .5, (n * 3, 2)) * self.L; k = self.sample(K, q[:, 0], q[:, 1]); P.append(q[r.random(len(q)) < np.clip(k * 1.6, 0, 1)])
        p = np.concatenate(P)[:n]; z = self.height(p[:, 0], p[:, 1]); ok = z > .12; p, z = p[ok], z[ok]; self.tp = p; self.tk = self.sample(K, p[:, 0], p[:, 1]); self.tu = r.random(len(p))
        self.ts = r.uniform(.62, 1.15, len(p)); kind = np.where(z > 7, r.integers(0, 3, len(p)) * 3, r.integers(0, 9, len(p)))
        self.tree = Scatter("trees", np.c_[p, z - .03], kind, asset_collection("mt", [A.mini_tree(i) for i in range(9)]), self.ts, r.uniform(0, 6.28, len(p)), ["fire"])

    def _towns(self, night):
        r = np.random.default_rng(77); last = {}
        for y in range(0, 1001, 20):
            for k, t in self.h.towns(y).items():
                if k not in last or t[3] > last[k][3]: last[k] = t
        P, own, idx, kind, rot = [], [], [], [], []; self.cent = {}
        for k, t in last.items():
            cx, cy = self.xy(t[1], t[2]); z = self.height(cx, cy); self.cent[k] = (cx, cy, float(z)); need = int(t[3] / PEOPLE_PER_HOUSE * 1.15) + 6; got = []; i = 0; a0 = r.uniform(0, 6.28)
            while len(got) < need and i < need * 12:
                R = .66 * math.sqrt(i + .4); a = a0 + i * 2.39996; i += 1; x, y = cx + math.cos(a) * R + r.normal(0, .07), cy + math.sin(a) * R + r.normal(0, .07); zz = float(self.height(x, y)); e = .45
                if zz < .10: continue
                sl = max(abs(float(self.height(x + e, y)) - zz), abs(float(self.height(x, y + e)) - zz)) / e
                if sl > .75: continue
                g = abs(((math.atan2(y - cy, x - cx) - a0) / (math.pi / 2)) % 1 - .5)                 # radial streets
                if R > 1 and g > .5 - .16 / R: continue
                j = len(got); got.append(1); P.append((x, y, zz - .02)); own.append(k); idx.append(j); rot.append(math.atan2(cy - y, cx - x) + r.normal(0, .12) + (math.pi / 2) * r.integers(0, 2)); kind.append(j)
        self.hp = np.array(P); self.own = np.array(own); self.idx = np.array(idx); self.hu = r.random(len(P)); self.hs = r.uniform(.66, .90, len(P))
        meshes = [A.house(k, i) for k in range(4) for i in range(6)] + [A.house(4, 0)]
        self.house = Scatter("houses", self.hp, np.zeros(len(P)), asset_collection("hs", meshes), 0, np.array(rot), ["lit"])
        # clear trees that a town stands on
        self.td = np.full(len(self.tp), 99.); self.tw = np.zeros(len(self.tp), int)
        for k, (cx, cy, _) in self.cent.items():
            d = np.hypot(self.tp[:, 0] - cx, self.tp[:, 1] - cy); b = d < self.td; self.td[b] = d[b]; self.tw[b] = k

    def update(self, year, t, mix=0.0, lights=0.0, fires=(), dark=None):
        F = self.h.forest(year); f = self.sample(F, self.tp[:, 0], self.tp[:, 1]) / np.maximum(self.tk, .02); T = self.h.towns(year)
        alive = smooth(-.07, .07, f - self.tu * .97); rad = np.array([.78 * math.sqrt(T[k][3] / PEOPLE_PER_HOUSE + 1.5) if k in T and T[k][3] > 0 else 0 for k in range(max(self.cent) + 1)])
        alive = alive * smooth(0, .5, self.td - rad[self.tw]); fire = np.zeros(len(self.tp))
        for (cy, cx, R, a) in fires:                                                                     # (sim cell, radius, 0..1 progress)
            x, y = self.xy(cy, cx); dx, dy = self.tp[:, 0] - x, self.tp[:, 1] - y; an = np.arctan2(dy, dx); d = np.hypot(dx, dy) * (1 + .22 * np.sin(an * 3 + 1) + .13 * np.sin(an * 7 + 2)) + (self.tu * 13 % 1 - .5) * 4; RR = R * self.L / F.shape[0]; e = a * 1.5 * RR
            fire = np.maximum(fire, np.clip(1 - np.abs(d - e + 1.8) / 2.6, 0, 1) * (d < RR) * (self.tu < .85) * (1 - smooth(.85, 1, a)))
        self.tree.set("scl", self.ts * alive * (1 + .0 * fire)); self.tree.set("fire", fire)
        n = np.zeros(max(self.cent) + 1); lv = np.zeros(len(n))
        for k, r in T.items(): n[k] = r[3] / PEOPLE_PER_HOUSE; lv[k] = r[5]
        n = np.where(n > 0, np.maximum(n, 3), 0); g = np.clip(n[self.own] - self.idx, 0, 1); L = lv[self.own]; big = n[self.own] > 45
        style = np.where(L >= 1.4, np.where(self.hu < .6 * np.exp(-self.idx / 70) + .1, 3, 2), np.where(L >= .4, np.where(self.hu < .65, 2, 1), np.where((year > 164) & (self.hu < .55), 1, 0)))
        kind = style * 6 + (self.hu * 997).astype(int) % 6; civic = (self.idx == 0) & big & (L >= .4); kind = np.where(civic, 24, kind)
        self.house.set("kind", kind); self.house.set("scl", self.hs * np.where(civic, 1.5, 1) * (1 - (1 - g) ** 3) * np.where(style == 0, .85, 1))
        on = (self.hu * 7.13 % 1 < .78) * lights * (.75 + .5 * (self.hu * 31 % 1))
        if dark is not None: on = on * dark(self)
        self.house.set("lit", on); self.tmat.node_tree.nodes["mix"].outputs[0].default_value = float(mix); self.smat.node_tree.nodes["wt"].outputs[0].default_value = t * .35


def clouds(n, L, z, seed=0, size=(6, 12), avoid=None):
    r = np.random.default_rng(seed); ms = [A.cloud(i) for i in range(4)]; out = []
    for i in range(n):
        o = obj(ms[i % 4], "cloud"); p = r.uniform(-.75, .75, 2) * L
        if avoid is not None and np.hypot(*(p - avoid[:2])) < avoid[2]: p = p + (p - avoid[:2]) / (np.hypot(*(p - avoid[:2])) + 1e-6) * avoid[2]
        o.location = (*p, z + r.uniform(-1, 3)); s = r.uniform(*size) * .5; o.scale = (s, s * .9, s * .7); o.rotation_euler = (0, 0, r.uniform(0, 6.28)); out.append((o, o.location.copy()))
    def upd(t):
        for o, p in out: o.location = (p.x + t * .55, p.y + t * .15, p.z)
    return upd
