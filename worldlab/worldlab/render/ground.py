"""Eye-level sets in metres. The skyline is the real simulated island seen from the settlement."""
import math
import numpy as np
from mathutils import Vector
from scipy import ndimage as ndi
import bpy
from ..sim.terrain import fbm
from . import assets as A
from .core import M, Scatter, asset_collection, hexc, lerp, mesh_from, obj, smooth
from .island import grid_mesh, add_attr


class Ground:
    def __init__(self, world, cell, mode="beach", seed=5, grass=9000, clear=26.0):
        self.w, self.mode, self.rng = world, mode, np.random.default_rng(seed)
        self.r0, self.c0 = (cell[0] + .5) * 4, (cell[1] + .5) * 4; self.clear = clear
        n = 520; g = np.sinh(np.linspace(-1, 1, n) * 4.2) / math.sinh(4.2) * 420; X, Y = np.meshgrid(g, g + 10)      # dense in the middle
        self.nz = fbm(512, np.random.default_rng(seed), 7, 6); Z = self.h(X, Y)
        me = grid_mesh(X, Y, Z, "near"); m = M("near"); lin = lambda h: np.array(hexc(h)[:3])
        e = Z[..., None]; k = self._n(X, Y, 60)[..., None]; k2 = self._n(X, Y, 9)[..., None]
        c = lerp(lin("6f7f3c"), lin("93884c"), np.clip(.5 + k * 1.2, 0, 1)); path = np.exp(-(np.hypot(X, Y - 8) / (clear * .62)) ** 4)[..., None]
        c = lerp(c, lin("a98a5c" if mode == "beach" else "77603f"), np.clip(path * 1.15 + k2 * .5, 0, 1) * .9)
        if mode == "beach": c = lerp(c, lin("e0c792"), 1 - smooth(1.1, 1.9, e + k2 * .5)); c = lerp(c, lin("a58a5e"), 1 - smooth(.05, .35, e))
        add_attr(me, "col", c.reshape(-1, 3)); f = m.noise(1.3, 4); f2 = m.noise(22, 2); col = m.mix(.6, m.attr("col").outputs["Color"], m.mix(m.ramp(f, .3, .7), (.25, .25, .25, 1), (.75, .75, .75, 1)), "SOFT_LIGHT")
        me.materials.append(m.done(m.bsdf(col, .95, m.bump(m.math("ADD", f, m.math("MULTIPLY", f2, .35)), .6, .12), spec=.2))); obj(me, "near")
        # distant island (true heightmap)
        g = np.linspace(-9000, 9000, 420); FX, FY = np.meshgrid(g, g); FZ = self.world_h(FX, FY); d = np.hypot(FX, FY); FZ = np.where(d < 330, -6, FZ - 4)
        me = grid_mesh(FX, FY, FZ, "far"); m = M("far"); q = m.noise(.012, 4); z = m.n("ShaderNodeSeparateXYZ", {0: m.pos()}).outputs[2]
        col = m.mix(m.ramp(q, .35, .65), hexc("31502a"), hexc("5c7238")); col = m.mix(m.ramp(z, 560, 800), col, hexc("807a72")); col = m.mix(m.ramp(z, 960, 1040), col, hexc("eef1f5"))
        me.materials.append(m.done(m.bsdf(col, .95, m.bump(q, .8, 25)))); obj(me, "farland")
        if mode == "beach": self._sea()
        self._flora(grass)

    def _n(self, x, y, wl):
        return ndi.map_coordinates(self.nz, [np.asarray(y) / wl * 80 % 511, np.asarray(x) / wl * 80 % 511], order=1, mode="wrap")

    def world_h(self, x, y):
        cm = self.w.cell_m; return ndi.map_coordinates(self.w.height, [self.r0 - np.asarray(y) / cm, self.c0 + np.asarray(x) / cm], order=1, mode="nearest")

    def h(self, x, y):
        x, y = np.atleast_1d(x).astype(float), np.atleast_1d(y).astype(float); b = 6 * np.sin(x / 47) + 3 * np.sin(x / 19 + 1)
        if self.mode == "beach": z = np.interp(y + b, [-200, -46, -26, -14, 0, 40, 100, 420], [-9, -3, -.05, 1.15, 1.9, 2.6, 7, 34])
        else: z = 2.2 + .00012 * np.maximum(np.hypot(x, y) - 22, 0) ** 2.1 + np.maximum(y - 45, 0) * .10
        off = smooth(4, 30, np.hypot(x, y - 6)); return z + self._n(x, y, 260) * 1.6 * off * (z > .5) + self._n(x, y, 30) * .12

    def z(self, x, y): return float(self.h(x, y)[0])

    def _sea(self):
        n = 260; g = np.sinh(np.linspace(-1, 1, n) * 5) / math.sinh(5) * 9000; X, Y = np.meshgrid(g, g); Y = np.minimum(Y - 30, 20.0 + 0 * Y); me = grid_mesh(X, Y, np.zeros_like(X), "sea")
        y0 = Y + 6 * np.sin(X / 47) + 3 * np.sin(X / 19 + 1); add_attr(me, "shore", np.clip(-26 - y0, 0, 300).ravel())
        m = M("gsea"); s = m.attr("shore").outputs["Fac"]; w = m.value("wt"); a = m.noise(.35, 3, w=w); b = m.noise(2.2, 2, w=w)
        c = m.mix(m.ramp(s, 0, 22), hexc("5fb0a4"), hexc("125a70")); c = m.mix(m.ramp(s, 20, 180), c, hexc("0b3a55"))
        band = m.math("SINE", m.math("ADD", m.math("MULTIPLY", s, .9), m.math("ADD", m.math("MULTIPLY", w, 4), m.math("MULTIPLY", a, 7)))); foam = m.math("MULTIPLY", m.math("MULTIPLY", m.ramp(band, .7, 1), m.math("SUBTRACT", 1, m.ramp(s, 1, 14))), m.ramp(b, .35, .6))
        c = m.mix(foam, c, (.95, .97, .95, 1)); mt = m.done(m.bsdf(c, m.math("ADD", .08, m.math("MULTIPLY", foam, .6)), m.bump(m.math("ADD", a, m.math("MULTIPLY", b, .3)), .5, .5), spec=.5)); me.materials.append(mt); obj(me, "sea"); self.smat = mt

    def _flora(self, ng):
        r = self.rng; beach = self.mode == "beach"
        def ring(n, r0, r1, ymin=-1e9):
            a = r.uniform(0, 6.283, n * 4); d = np.sqrt(r.uniform(r0 ** 2, r1 ** 2, n * 4)); p = np.c_[np.cos(a) * d, np.sin(a) * d + 8]; z = self.h(p[:, 0], p[:, 1]); return p[(z > 1.55) & (p[:, 1] > ymin)][:n], None
        # forest belt; in the "stumps" set the near forest has been felled
        trees = [A.tree_broad(i) for i in range(5)] + [A.tree_palm(i) for i in range(5)]; inner = self.clear if beach else self.clear * 2.1
        p, _ = ring(1100, inner, 230); d = np.hypot(p[:, 0], p[:, 1] - 8); near = p[:, 1] + 6 * np.sin(p[:, 0] / 47) < 22
        kind = np.where(near & beach & (r.random(len(p)) < .85), r.integers(5, 10, len(p)), r.integers(0, 5, len(p))); keep = r.random(len(p)) < np.clip((d - inner) / 30 + .35, 0, 1); p, kind = p[keep], kind[keep]
        z = self.h(p[:, 0], p[:, 1]); self.trees = Scatter("gtrees", np.c_[p, z], kind, asset_collection("gt", trees), r.uniform(.8, 1.45, len(p)), r.uniform(0, 6.28, len(p)))
        q = r.uniform(-3200, 3200, (26000, 2)); d = np.hypot(q[:, 0], q[:, 1]); z = self.world_h(q[:, 0], q[:, 1]); ok = (d > 225) & (z > 8) & (z < 560); q, z, d = q[ok], z[ok], d[ok]; z = np.where(d < 400, np.maximum(self.h(q[:, 0], q[:, 1]) * (d < 400), z - 4), z - 4)
        Scatter("ftrees", np.c_[q, z], r.integers(0, 9, len(q)), asset_collection("ft", [A.mini_tree(i) for i in range(9)]), r.uniform(11, 20, len(q)), r.uniform(0, 6.28, len(q)), ["fire"])
        p, _ = ring(ng, 5, 60); path = np.exp(-(np.hypot(p[:, 0], p[:, 1] - 8) / (self.clear * .62)) ** 4); p = p[r.random(len(p)) > path * (1.3 if beach else .8)]
        Scatter("grass", np.c_[p, self.h(p[:, 0], p[:, 1])], r.integers(0, 6, len(p)), asset_collection("gr", [A.grass(i) for i in range(6)]), r.uniform(.8, 1.9, len(p)), r.uniform(0, 6.28, len(p)))
        fr = ["fruit_r", "fruit_o", None, "fruit_y", "fruit_p", None]; p, _ = ring(240, self.clear * .72, 80); Scatter("bush", np.c_[p, self.h(p[:, 0], p[:, 1])], r.integers(0, 6, len(p)), asset_collection("bu", [A.bush(i, f) for i, f in enumerate(fr)]), r.uniform(.8, 1.7, len(p)), r.uniform(0, 6.28, len(p)))
        p, _ = ring(90, 9, 90); Scatter("rock", np.c_[p, self.h(p[:, 0], p[:, 1])], r.integers(0, 4, len(p)), asset_collection("rk", [A.rock(i) for i in range(4)]), r.uniform(.25, 1.4, len(p)), r.uniform(0, 6.28, len(p)))
        if not beach:
            p, _ = ring(420, 6, self.clear * 2.4); p = p[np.abs(p[:, 0]) + r.normal(0, 1, len(p)) > 3.0]; Scatter("stump", np.c_[p, self.h(p[:, 0], p[:, 1])], r.integers(0, 5, len(p)), asset_collection("st", [A.stump(i) for i in range(5)]), r.uniform(.8, 1.5, len(p)), r.uniform(0, 6.28, len(p)))

    def put(self, me, x, y, rot=0, s=1.0, dz=0):
        o = obj(me, me.name, (x, y, self.z(x, y) + dz)); o.rotation_euler = (0, 0, rot); o.scale = (s,) * 3; return o
