"""Every prop on the channel, modelled by code. Units: 1.0 = one metre (scatter scale adapts per scene)."""
import math
import numpy as np
from mathutils import Vector, Matrix, noise
import bpy
from .core import M, Build, plain, glow, hexc, obj

_c = {}


def mat(name):
    if name in _c:
        try: _c[name].name; return _c[name]
        except ReferenceError: _c.clear()
    P = {"bark": ("5b4330", .9, .2, .6), "bark_pale": ("8d7455", .9, .2, .5), "thatch": ("b08d4f", .95, .25, .9), "thatch_old": ("8a7350", .95, .25, .9),
         "timber": ("7a5636", .85, .25, .5), "timber_dark": ("4a3423", .85, .2, .4), "stone": ("a39a8b", .9, .18, .6), "stone_warm": ("c2ad8a", .88, .15, .4),
         "plaster": ("ddd0b8", .9, .1, .2), "tile": ("a8512f", .8, .3, .6), "tile_dark": ("7c3b27", .8, .3, .6), "slate": ("56606b", .7, .2, .4),
         "rope": ("b59a68", .95, .1, .3), "basket": ("a67a42", .95, .2, 1.0), "leather": ("6b4427", .7, .15, .2), "cloth": ("d9cbb0", .95, .1, .2),
         "fruit_r": ("c23b22", .35, .25, 0), "fruit_o": ("e08a1e", .45, .25, .1), "fruit_y": ("dcc13a", .4, .2, .1), "fruit_g": ("7ea336", .4, .2, .1), "fruit_p": ("5c2b52", .35, .2, 0),
         "fish": ("9fb0b8", .3, .15, .2), "rock": ("7d766b", .92, .2, .8), "char": ("1d1a18", .95, .1, .4), "bread": ("b97b3c", .85, .15, .4), "endgrain": ("c79b63", .9, .15, .3)}
    if name in P:
        c, r, v, b = P[name]; m = plain(name, c, r, v, b, 14)
    elif name.startswith("leaf"):
        base = {"leaf": "4c7a2c", "leaf_dark": "2f5a2c", "leaf_warm": "7d8a2e", "leaf_palm": "5f8f35", "leaf_dry": "9c8a45"}[name]
        g = M(name); c = g.n("ShaderNodeHueSaturation", {"Color": hexc(base), "Hue": g.math("ADD", .47, g.math("MULTIPLY", g.rand(), .06)), "Value": g.math("ADD", .65, g.math("MULTIPLY", g.rand(), .7))}).outputs[0]
        c = g.mix(g.ramp(g.noise(3, 2, g.obj()), .35, .7), c, hexc("8aa83c"), "SOFT_LIGHT"); m = g.done(g.bsdf(c, .6, transl=.25, spec=.25))
    elif name == "canopy":                        # aerial foliage: per-tree colour + burning state
        g = M(name); r = g.rand(); fire = g.attr("fire", "INSTANCER").outputs["Fac"]
        c = g.mix(r, hexc("2f5226"), hexc("6d8b34")); n = g.noise(9, 1, g.obj())
        c = g.mix(g.ramp(n, .3, .75), g.mix(.55, c, (0, 0, 0, 1)), c)
        c = g.mix(g.ramp(r, .93, .97), c, hexc("a8862f"))
        m = g.done(g.bsdf(c, .85, g.bump(n, .8, .12), spec=.15, transl=.12, emit=hexc("ff7d0a"), emit_s=g.math("MULTIPLY", fire, g.math("MULTIPLY", g.ramp(n, .35, .7), 4.5))))
    elif name == "window":                        # lit per house through the instancer
        g = M(name); lit = g.attr("lit", "INSTANCER").outputs["Fac"]
        m = g.done(g.bsdf(hexc("2a2620"), .3, emit=hexc("ffb35a"), emit_s=g.math("MULTIPLY", lit, 9)))
    elif name == "flame":
        g = M(name); z = g.n("ShaderNodeSeparateXYZ", {0: g.obj()}).outputs[2]
        c = g.mix(g.ramp(z, .05, .75), hexc("ffb01c"), hexc("ff7a00")); fac = g.n("ShaderNodeLayerWeight", {"Blend": .35}).outputs["Facing"]
        em = g.n("ShaderNodeEmission", {"Color": c, "Strength": 2.6}).outputs[0]; tr = g.n("ShaderNodeBsdfTransparent").outputs[0]
        a = g.math("MULTIPLY", g.math("SUBTRACT", 1, g.ramp(fac, .25, .95)), g.math("SUBTRACT", 1, g.math("MULTIPLY", g.ramp(z, .5, 1.0), .7)))
        m = g.done(g.n("ShaderNodeMixShader", {0: a, 1: tr, 2: em}).outputs[0], False)
    elif name == "ember": m = glow(name, "ff8a1c", 3)
    elif name == "eye": m = plain(name, "0d0a09", .15, 0)
    elif name == "cloud":
        g = M(name); n = g.noise(1.6, 3, g.obj()); m = g.done(g.bsdf((.93, .94, .97, 1), 1, g.bump(n, .7, .35), spec=0, transl=.45))
    elif name.startswith("#"): m = plain(name, name[1:7], .85 if len(name) == 7 else .55, .06, .15, 60)
    elif name.startswith("skin"):
        g = M(name); m = g.done(g.bsdf(hexc(name[4:]), .55, spec=.35, sss=.12))
    _c[name] = m; return m


# ------------------------------------------------------------------ vegetation
def tree_broad(seed, leaves=1100, h=7.0):
    b = Build(seed); r = b.rng; lean = r.normal(0, .3, 2)
    top = (lean[0], lean[1], h * .55); b.tube([(0, 0, -.3), (lean[0] * .3, lean[1] * .3, h * .3), top], [h * .045, h * .032, h * .02], 0, 8)
    blobs = []
    for i in range(7):
        a = i * 2.4 + r.uniform(0, 1); d = h * r.uniform(.1, .26) * (i > 0)
        c = np.array([top[0] + math.cos(a) * d, top[1] + math.sin(a) * d, h * r.uniform(.58, .85)]); R = h * r.uniform(.15, .22); blobs.append((c, R))
        b.tube([top, tuple(c)], [h * .016, h * .007], 0, 5); b.ico(c, R * .86, 1, 2, (1, 1, .8), .28, 2.2, seed=seed + i)
    for _ in range(leaves):
        c, R = blobs[r.integers(len(blobs))]; v = r.normal(size=3); v[2] = abs(v[2]) * .9 - .25; v /= np.linalg.norm(v)
        p = c + v * R * r.uniform(.8, 1.12) * [1, 1, .85]; s = h * r.uniform(.018, .034); t = np.cross(v, r.normal(size=3)); t /= np.linalg.norm(t) + 1e-6; u = np.cross(v, t) + v * r.uniform(-.7, .7)
        b.poly([p - t * s, p + u * s * .55, p + t * s, p - u * s * .55], [(0, 1, 2, 3)], 1)
    return b.mesh("broad", [mat("bark"), mat(["leaf", "leaf_dark", "leaf_warm"][seed % 3])])


def tree_palm(seed, h=8.0):
    b = Build(seed); r = b.rng; k = r.uniform(.6, 2.0); a = r.uniform(0, 6.28)
    pts = [(math.cos(a) * k * t * t, math.sin(a) * k * t * t, h * t - .3) for t in np.linspace(0, 1, 9)]
    b.tube(pts, [.2 - .09 * t + .02 * (i % 2) for i, t in enumerate(np.linspace(0, 1, 9))], 0, 9); top = Vector(pts[-1])
    for i in range(13):
        az = i * 2.399 + r.uniform(-.2, .2); up = r.uniform(.1, .95); L = r.uniform(2.6, 3.4); d = Vector((math.cos(az), math.sin(az), 0)); side = Vector((-d.y, d.x, 0))
        spine = [top + d * L * t + Vector((0, 0, L * (up * t - (.75 + up * .55) * t * t))) for t in np.linspace(0, 1, 15)]
        for j in range(1, 14):
            w = .62 * math.sin(math.pi * min(1, j / 14 + .12)) + .08; q0, q1 = spine[j], spine[j + 1] if j < 14 else spine[j]
            for s in (-1, 1):
                tip = q0 + side * s * w + d * .28 + Vector((0, 0, -.30 * w - .05)); m_ = q0.lerp(q1, .62)
                b.poly([q0, m_, tip], [(0, 1, 2)], 1)
    for i in range(5):
        az = i * 1.3; b.ico(top + Vector((math.cos(az) * .22, math.sin(az) * .22, -.2)), .13, 2, 1)
    return b.mesh("palm", [mat("bark_pale"), mat("leaf_palm"), mat("leather")])


def bush(seed, fruit=None):
    b = Build(seed); r = b.rng
    for i in range(4):
        b.ico((r.normal(0, .3), r.normal(0, .3), r.uniform(.2, .45)), r.uniform(.28, .4), 0, 2, (1, 1, .8), .3, 2.5, seed=seed + i)
    for _ in range(420):
        v = r.normal(size=3); v[2] = abs(v[2]); v /= np.linalg.norm(v); p = v * r.uniform(.5, .78) * [1, 1, .95] + [0, 0, .1]; s = r.uniform(.04, .085)
        t = np.cross(v, r.normal(size=3)); t /= np.linalg.norm(t) + 1e-6; u = np.cross(v, t) + v * r.uniform(-.5, .9)
        b.poly([p - t * s * .5, p + u * s, p + t * s * .5, p - u * s], [(0, 1, 2, 3)], 0)
    if fruit:
        for _ in range(34):
            v = r.normal(size=3); v[2] = abs(v[2]); v /= np.linalg.norm(v); b.ico(v * .74 * [1, 1, .95] + [0, 0, .1], r.uniform(.035, .055), 1, 2)
    return b.mesh("bush", [mat(["leaf", "leaf_dark", "leaf_palm"][seed % 3]), mat(fruit or "fruit_r")])


def grass(seed):
    b = Build(seed); r = b.rng
    for _ in range(26):
        p = r.normal(0, .16, 2); a = r.uniform(0, 6.28); h = r.uniform(.12, .42); w = .012; d = np.array([math.cos(a), math.sin(a)]); s = np.array([-d[1], d[0]]) * w; k = r.uniform(.05, .22)
        b.poly([(*(p - s), 0), (*(p + s), 0), (*(p + d * k * .4 + s * .7), h * .6), (*(p + d * k * .4 - s * .7), h * .6), (*(p + d * k), h)], [(0, 1, 2, 3), (3, 2, 4)], 0)
    return b.mesh("grass", [mat(["leaf_warm", "leaf_palm", "leaf_dry"][seed % 3])])


def stump(seed):
    b = Build(seed); r = b.rng; h = r.uniform(.3, .6); R = r.uniform(.2, .34)
    b.tube([(0, 0, -.2), (0, 0, .06), (0, 0, h)], [R * 1.6, R * 1.1, R], 0, 11); b.tube([(0, 0, h), (0, 0, h + .012)], [R * .92, R * .9], 1, 11)
    for i in range(4):
        a = i * 1.57 + r.uniform(0, .8); b.tube([(0, 0, .1), (math.cos(a) * R * 2.4, math.sin(a) * R * 2.4, -.1)], [R * .4, R * .1], 0, 6)
    return b.mesh("stump", [mat("bark"), mat("endgrain")])


def rock(seed):
    b = Build(seed); b.ico((0, 0, .1), .5, 0, 3, (1.2, 1, .7), .45, 1.3, seed=seed); return b.mesh("rock", [mat("rock")])


# aerial (few faces, thousands of instances) ------------------------------------
def mini_tree(seed):
    b = Build(seed); r = b.rng; k = seed % 3
    if k == 0:
        for i, (z, R) in enumerate([(.32, .34), (.55, .27), (.78, .18)]):
            v = b.tube([(0, 0, z - .16), (0, 0, z + .26)], [R, .02], 0, 9)
            for p in v: p.co.x += r.normal(0, .02); p.co.y += r.normal(0, .02)
    else:
        for i in range(3 + k):
            a = i * 2.2; d = .15 * (i > 0); b.ico((math.cos(a) * d, math.sin(a) * d, .45 + r.uniform(-.1, .18)), r.uniform(.2, .27), 0, 2, (1, 1, .85), .35, 2.4, seed=seed * 5 + i)
    b.tube([(0, 0, -.1), (0, 0, .35)], [.045, .035], 1, 5)
    return b.mesh("mini_tree", [mat("canopy"), mat("bark")])


def _gable(b, w, d, h, rise, wall, roof, ov=.12, floors=1, z0=0.0):
    b.box((0, 0, z0 + h / 2 - .15), (w, d, h + .3), wall); H = z0 + h; W, D = w / 2 + ov, d / 2 + ov; drop = rise * ov / (w / 2); t = .07
    b.poly([(-W, -D, H - drop), (0, -D, H + rise), (W, -D, H - drop), (-W, D, H - drop), (0, D, H + rise), (W, D, H - drop),
            (-W, -D, H - drop + t), (0, -D, H + rise + t), (W, -D, H - drop + t), (-W, D, H - drop + t), (0, D, H + rise + t), (W, D, H - drop + t)],
           [(6, 7, 10, 9), (7, 8, 11, 10), (0, 3, 4, 1), (1, 4, 5, 2), (0, 1, 7, 6), (1, 2, 8, 7), (3, 9, 10, 4), (4, 10, 11, 5), (0, 6, 9, 3), (2, 5, 11, 8)], roof)
    b.poly([(-w / 2, -d / 2, H), (w / 2, -d / 2, H), (0, -d / 2, H + rise)], [(0, 1, 2)], wall); b.poly([(-w / 2, d / 2, H), (w / 2, d / 2, H), (0, d / 2, H + rise)], [(0, 1, 2)], wall)


def house(kind, seed):
    """kind 0 hut, 1 timber hall, 2 stone house, 3 tower house, 4 civic hall. Footprint ~1 unit."""
    b = Build(seed); r = b.rng; mats = [mat(m) for m in [("timber", "thatch"), ("timber", "thatch_old"), (["stone_warm", "plaster", "stone"][seed % 3], ["tile", "tile_dark", "slate"][seed % 3]), (["plaster", "stone_warm"][seed % 2], ["tile", "slate"][seed % 2]), ("stone", "tile")][kind]] + [mat("window"), mat("timber_dark"), mat("stone")]
    def win(x, y, z, side, s=.075):
        b.box((x, y, z), (.02, s, s * 1.5) if side else (s, .02, s * 1.5), 2)
    if kind == 0:
        b.tube([(0, 0, -.1), (0, 0, .3)], [.36, .36], 0, 12, False); v = b.tube([(0, 0, .24), (0, 0, .5), (0, 0, .82)], [.52, .3, .03], 1, 14)
        for p in v: p.co.z += r.normal(0, .012)
        b.box((.36, 0, .14), (.03, .16, .26), 2)
    elif kind == 1:
        _gable(b, .62, .95, .32, .36, 0, 1); b.box((0, -.485, .14), (.16, .02, .26), 3); win(.315, .2, .2, 1); win(.315, -.2, .2, 1); win(-.315, .1, .2, 1)
    elif kind == 2:
        _gable(b, .6, .85, .46, .28, 0, 1); b.box((.2, .2, .72), (.1, .1, .34), 4); b.box((0, -.435, .14), (.14, .02, .26), 3)
        for y in (-.25, 0, .25): win(.305, y, .3, 1); win(-.305, y, .3, 1)
        for x in (-.19, .19): win(x, -.43, .33, 0)
    elif kind == 3:
        h = r.uniform(.85, 1.35); _gable(b, .56, .7, h, .3, 0, 1); b.box((-.15, .2, h + .22), (.1, .1, .36), 4)
        for z in np.arange(.22, h - .05, .26):
            for y in (-.2, 0, .2): win(.285, y, z, 1); win(-.285, y, z, 1)
            for x in (-.15, .15): win(x, -.355, z, 0); win(x, .355, z, 0)
    else:
        _gable(b, 1.0, 1.7, .8, .5, 0, 1); b.box((0, -.95, .75), (.5, .5, 1.6), 0); b.tube([(0, -.95, 1.5), (0, -.95, 2.35)], [.42, .02], 1, 4, False)
        for y in np.linspace(-.6, .6, 5): win(.505, y, .45, 1, .12); win(-.505, y, .45, 1, .12)
        for z in (.6, 1.15): win(0, -1.205, z, 0, .12); win(.255, -.95, z, 1, .12); win(-.255, -.95, z, 1, .12)
    return b.mesh(f"house{kind}", mats)


def cloud(seed):
    b = Build(seed); r = b.rng
    for i in range(9):
        x = (i - 4) * .42; R = r.uniform(.4, .8) * (1.15 - abs(x) / 2.4); b.ico((x, r.normal(0, .3), R * .35), R, 0, 4, (1.15, 1, .62), .32, 1.8, seed=seed * 3 + i)
    return b.mesh("cloud", [mat("cloud")])


def boat(seed=0):
    b = Build(seed); n = 11; L = []
    for i in range(n):
        t = i / (n - 1) * 2 - 1; w = .42 * (1 - abs(t) ** 2.6); z = .28 * abs(t) ** 2.4
        L.append([(t * 2.1, -w, .42 + z), (t * 2.0, -w * .72, .1 + z), (t * 1.9, 0, z - .02), (t * 2.0, w * .72, .1 + z), (t * 2.1, w, .42 + z)])
    b.poly([p for s in L for p in s], [(i * 5 + j, i * 5 + j + 1, i * 5 + j + 6, i * 5 + j + 5) for i in range(n - 1) for j in range(4)], 0, True)
    for x in (-.8, 0, .8): b.box((x, 0, .36), (.2, .72, .04), 1)
    return b.mesh("boat", [mat("timber"), mat("timber_dark")])


# ------------------------------------------------------------------ ground props
def hut_real(seed):
    """Close-up hut (metres): layered thatch, log frame, doorway."""
    b = Build(seed); r = b.rng; R = 2.3
    for i in range(30):
        a = i / 30 * 2 * math.pi
        if abs(((a + math.pi) % (2 * math.pi)) - math.pi) < .28: continue
        x, y = math.cos(a) * R, math.sin(a) * R; b.tube([(x, y, -.3), (x * .99, y * .99, 1.75 + r.uniform(-.08, .08))], [.13, .11], 0, 7)
    b.tube([(0, 0, -.2), (0, 0, 1.7)], [R * .93] * 2, 3, 24)
    for k, (z0, z1, r0, r1) in enumerate([(1.35, 2.35, 3.1, 2.1), (2.05, 3.0, 2.35, 1.35), (2.75, 3.75, 1.6, .25)]):
        b.tube([(0, 0, z0 + .1), (0, 0, z1)], [r0 * .97, r1], 1, 28)
        for i in range(150):
            a = r.uniform(0, 6.283); w = .1; rr = r0 * 1.02; q = r.uniform(-.14, .05); c, s = math.cos(a), math.sin(a); c2, s2 = math.cos(a + w / rr), math.sin(a + w / rr); m = lambda t: r0 + (r1 - r0) * t
            b.poly([(c * rr, s * rr, z0 + q), (c2 * rr, s2 * rr, z0 + q + r.uniform(-.06, .06)), (c2 * (m(.55) + .06), s2 * (m(.55) + .06), z0 + .1 + (z1 - z0) * .55), (c * (m(.55) + .06), s * (m(.55) + .06), z0 + .1 + (z1 - z0) * .55)], [(0, 1, 2, 3)], 1 + (i % 4 == 0))
    b.tube([(0, 0, 3.6), (0, 0, 4.0)], [.16, .1], 0, 7)
    return b.mesh("hut_real", [mat("timber"), mat("thatch"), mat("thatch_old"), mat("timber_dark")])


def basket(seed, content):
    b = Build(seed); r = b.rng
    b.tube([(0, 0, 0), (0, 0, .12), (0, 0, .3), (0, 0, .34)], [.2, .27, .31, .33], 0, 18)
    for z, R in ((.08, .25), (.16, .29), (.24, .31), (.33, .34)):
        b.tube([(math.cos(a) * R, math.sin(a) * R, z + .008 * (i % 2)) for i, a in enumerate(np.linspace(0, 6.283, 25))], [.018] * 25, 0, 5)
    for i in range(42):
        a = r.uniform(0, 6.283); d = .27 * math.sqrt(r.uniform(0, 1)); z = .36 + .17 * (1 - (d / .27) ** 2) * r.uniform(.5, 1); R = r.uniform(.045, .062); b.ico((math.cos(a) * d, math.sin(a) * d, z), R, 1 + int(r.integers(len(content))), 2, (1, 1, r.uniform(.85, 1.15)))
    return b.mesh("basket", [mat("basket")] + [mat(c) for c in content])


def fish_rack(seed=0):
    b = Build(seed); r = b.rng
    for x in (-1.1, 1.1):
        b.tube([(x, -.35, -.1), (x, .02, 1.55)], [.04, .03], 0, 6); b.tube([(x, .35, -.1), (x, -.02, 1.55)], [.04, .03], 0, 6)
    for z in (1.48, .95):
        b.tube([(-1.3, 0, z), (1.3, 0, z)], [.028] * 2, 0, 6)
        for x in np.linspace(-.95, .95, 10):
            x += r.normal(0, .02); L = r.uniform(.14, .19); b.ico((x, 0, z - .05 - L), .05, 1, 2, (.45, 1.0, L / .05))
            b.poly([(x, -.07, z - 2.3 * L - .06), (x, .07, z - 2.3 * L - .06), (x, 0, z - 2 * L)], [(0, 1, 2)], 1)
    return b.mesh("rack", [mat("timber"), mat("fish")])


def firepit(seed=0):
    b = Build(seed); r = b.rng
    for i in range(11):
        a = i / 11 * 6.283; b.ico((math.cos(a) * .62, math.sin(a) * .62, .05), r.uniform(.12, .17), 0, 2, (1.1, 1, .8), .3, 1.5, seed=i)
    for i in range(6):
        a = i * 1.05; b.tube([(math.cos(a) * .48, math.sin(a) * .48, .04), (-math.cos(a) * .06, -math.sin(a) * .06, .42)], [.055, .045], 1, 7)
    b.ico((0, 0, .04), .34, 2, 2, (1, 1, .22), .4, 3)
    return b.mesh("firepit", [mat("rock"), mat("char"), mat("ember")])


class Flame:
    """Flickering flame tongues, re-shaped every frame (no volumes, no cached sim)."""
    def __init__(self, loc, size=1.0, energy=60, seed=0):
        self.t, self.s, self.seed = [], size, seed
        b = Build(1); v = b.ico((0, 0, .5), .5, 0, 3, (.42, .42, 1))
        for p in v: k = max(0, 1 - p.co.z) ** .55; p.co.x *= k * 1.5; p.co.y *= k * 1.5
        me = b.mesh("flame", [mat("flame")])
        for i in range(11):
            o = obj(me, "flame"); o.visible_shadow = False; a = i * 2.4; o.location = Vector(loc) + Vector((math.cos(a), math.sin(a), 0)) * (.10 + .016 * i) * size * (i > 0); self.t.append(o)
        from .core import point
        self.e = energy; self.l = point(Vector(loc) + Vector((0, 0, .7 * size)), (1, .48, .16), energy, .3 * size)

    def move(self, loc):
        d = Vector(loc) - self.t[0].location
        for o in self.t: o.location += d

    def update(self, t):
        for i, o in enumerate(self.t):
            n = noise.noise(Vector((t * 5.5, i * 3.7, self.seed))); h = (1.0 if i == 0 else .82 - .05 * i) * (1 + .75 * n) * self.s; w = (.55 if i == 0 else .40) * self.s * (1 - .2 * n)
            o.scale = (w, w, h * .95)
            o.rotation_euler = (.32 * noise.noise(Vector((t * 4, i, 3 + self.seed))), .32 * noise.noise(Vector((t * 4, i, 9 + self.seed))), i)
        self.l.data.energy = self.e * (1 + .35 * noise.noise(Vector((t * 6, self.seed, 1))))


# ------------------------------------------------------------------ people
SKIN = ["skin8d5a3b", "skina86f48", "skin6f4229", "skinc08a5e", "skin7d4c30"]
HAIR = ["#1c1410", "#2b1b12", "#3b2415", "#141010"]
TUNIC = ["#b5532f", "#c98b2e", "#3f6b6a", "#e0cfa8", "#7b3b3f", "#5d7a45", "#d9a566", "#4c5a7d"]
_pm = {}


def _parts():
    try:
        if _pm and _pm["body00"].name: return _pm
    except ReferenceError: pass
    _pm.clear(); ph = [mat("skina86f48"), mat("#1c1410"), mat("#b5532f"), mat("eye"), mat("leather")]
    for g, stern in ((0, 0), (1, 0), (0, 1), (1, 1)):    # male / female silhouettes, calm / stern faces
        b = Build(g); w = .20 if g == 0 else .175
        b.tube([(0, 0, z) for z in ((.60, .72, .95, 1.15, 1.30, 1.38) if g == 0 else (.42, .62, .95, 1.13, 1.28, 1.36))], [.235, .225, .175, w, w * .92, .075] if g == 0 else [.29, .25, .155, w, w * .88, .07], 2, 20)
        b.tube([(0, 0, .925), (0, 0, .975)], [.187, .187] if g == 0 else [.172, .172], 4, 20)
        b.tube([(0, 0, 1.33), (0, 0, 1.47)], [.062, .06], 0, 12)
        b.ico((0, 0, 1.62), .175, 0, 4, (.95, .92, 1.08)); b.ico((.168, 0, 1.60), .026, 0, 2, (1, .9, 1))
        for s in (-1, 1):
            b.ico((.151, s * .064, 1.645), .0215, 3, 3, (.6, 1, 1.25)); b.ico((-.0, s * .165, 1.61), .034, 0, 2, (.8, .5, 1.1))
            b.tube([(.161, s * .034, 1.700 - .016 * stern), (.157, s * .066, 1.709 - .012 * stern), (.143, s * .098, 1.698 + .006 * stern)], [.006, .008, .005], 1, 6)
        b.tube([(.155, -.045, 1.556 - .020 * stern), (.164, -.022, 1.545 - .003 * stern), (.166, 0, 1.541 + .003 * stern), (.164, .022, 1.545 - .003 * stern), (.155, .045, 1.556 - .020 * stern)], [.003, .006, .007, .006, .003], 4, 5)
        v = b.ico((-.018, 0, 1.655), .196, 1, 4, (.97, .96, 1.05), .07, 6, seed=g)      # hair cap, cut open for the face
        kill = [p for p in v if p.co.x > .055 and p.co.z < 1.735 + .10 * (abs(p.co.y) / .19) ** 2 * -1 or p.co.z < (1.52 if g == 0 else 1.44)]
        import bmesh; bmesh.ops.delete(b.bm, geom=kill, context="VERTS")
        if g: b.tube([(-.13, 0, 1.70), (-.215, 0, 1.55), (-.20, 0, 1.30), (-.185, 0, 1.12)], [.12, .115, .075, .02], 1, 12)
        _pm[f"body{g}{stern}"] = b.mesh("body", ph)
    b = Build(2); b.tube([(0, 0, 0), (0, 0, -.10), (0, 0, -.22)], [.066, .072, .069], 2, 10); b.tube([(0, 0, -.2), (.015, 0, -.32), (.05, 0, -.53)], [.046, .042, .034], 0, 10); b.ico((.058, 0, -.58), .05, 0, 2, (1, .7, 1.2)); _pm["arm"] = b.mesh("arm", ph)
    b = Build(3); b.tube([(0, 0, .02), (0, 0, -.38), (0, 0, -.70)], [.088, .062, .048], 0, 10); b.ico((.045, 0, -.735), .068, 4, 2, (1.6, .85, .6)); _pm["leg"] = b.mesh("leg", ph)
    b = Build(4); b.ico((0, 0, 1.40), .13, 1, 3, (.8, 1, 1.3), .2, 4); _pm["beard"] = b.mesh("beard", ph)
    return _pm


class Person:
    """Toy-figurine human. pose(t) drives procedural walk / idle / sit / cheer / fight cycles."""
    def __init__(self, rng, loc, face, fem=False, age=25, act="idle", carry=None, stern=False):
        P = _parts(); self.loc, self.face, self.act, self.ph = Vector(loc), face, act, rng.uniform(0, 6.28)
        k = np.interp(age, [0, 3, 10, 16, 60, 80], [.42, .55, .78, .98, 1, .95]) * rng.uniform(.95, 1.05); self.k = k; self.sp = rng.uniform(.85, 1.15)
        grey = age > 48; ms = [mat(SKIN[rng.integers(5)]), mat("#8b8580" if grey else HAIR[rng.integers(4)]), mat(TUNIC[rng.integers(8)]), mat("eye"), mat("leather")]
        self.root = obj(None, "person"); self.root.scale = (k,) * 3
        def part(me, at):
            o = obj(me, "part", at); o.parent = self.root
            for s, m in zip(o.material_slots, ms): s.link = "OBJECT"; s.material = m
            return o
        self.body = part(P[f"body{int(fem)}{int(stern)}"], (0, 0, 0)); w = .215 if not fem else .19
        self.arm = [part(P["arm"], (0, s * w, 1.27)) for s in (-1, 1)]; self.leg = [part(P["leg"], (0, s * .095, .76)) for s in (-1, 1)]
        if not fem and age > 22 and rng.random() < .55:
            bd = part(P["beard"], (.085, 0, .12)); bd.scale = (1, 1, 1)
        self.item = None
        if carry is not None: self.item = obj(carry, "item"); self.item.parent = self.root

    def tip(self):                       # world position of a carried torch head
        rm = Matrix.Translation(self.root.location) @ Matrix.Rotation(self.root.rotation_euler.z, 4, "Z") @ Matrix.Scale(self.k, 4)
        return rm @ (self.item.location + self.item.rotation_euler.to_matrix() @ Vector((0, 0, .50)))

    def pose(self, t, speed=1.0):
        w = t * 6.2 * self.sp + self.ph; s, L, x = math.sin, self.leg, self.act; z = 0; lean = 0
        a = [0, 0]; g = [0, 0]; out = [.10, -.10]
        if x == "walk": g = [.55 * s(w), -.55 * s(w)]; a = [-.45 * s(w), .45 * s(w)]; z = .03 * abs(math.cos(w)); lean = .06
        elif x == "carry": g = [.45 * s(w), -.45 * s(w)]; a = [-1.05, -1.05]; z = .025 * abs(math.cos(w)); lean = -.05
        elif x == "sit": g = [-1.45, -1.40]; a = [-.75 + .12 * s(w * .2), -.7]; z = -.60; lean = .10 + .03 * s(w * .15)
        elif x == "cheer": a = [-2.6 + .3 * s(w * 1.3), -2.7 + .3 * s(w * 1.3 + 1)]; z = .10 * abs(s(w * .65))
        elif x == "tend": a = [-1.0 + .22 * s(w * .5), -1.1 + .22 * s(w * .5 + 1.4)]; lean = .38 + .05 * s(w * .25)
        elif x == "run": g = [.95 * s(w * 1.6), -.95 * s(w * 1.6)]; a = [-.95 * s(w * 1.6), .95 * s(w * 1.6)]; z = .07 * abs(math.cos(w * 1.6)); lean = .20
        elif x == "spear": a = [-.95 + .10 * s(w * .45), -.35]; g = [-.22, .22]; lean = .10 + .04 * s(w * .3)
        elif x == "charge": a = [-1.45 + .2 * s(w), -.5 * s(w * 1.5)]; g = [.9 * s(w * 1.5), -.9 * s(w * 1.5)]; z = .06 * abs(math.cos(w * 1.5)); lean = .26
        else: a = [.05 * s(w * .18), -.05 * s(w * .18)]; lean = .015 * s(w * .2)
        self.root.location = self.loc + Vector((0, 0, z * self.k)); self.root.rotation_euler = (0, 0, self.face + (.10 * s(w * .11) if x in ("idle", "sit") else 0))
        self.body.rotation_euler = (0, lean, 0); sh = Vector((1.27 * s(lean), 0, 1.27 * math.cos(lean)))
        for i in (0, 1):
            self.arm[i].location = (sh.x, self.arm[i].location.y, sh.z); self.arm[i].rotation_euler = (out[i], a[i] + lean, 0); L[i].rotation_euler = (0, g[i], 0)
        if self.item:
            if x == "carry": self.item.location = (.44, 0, .92); self.item.rotation_euler = (0, 0, 0)
            else:
                q = Matrix.Rotation(a[0] + lean, 4, "Y") @ Vector((.055, 0, -.56)); self.item.location = Vector((sh.x, self.arm[0].location.y - .03, sh.z)) + q
                self.item.rotation_euler = (0, .10 if x == "spear" else .75, 0)


def log_pile(seed=0):
    b = Build(seed); r = b.rng
    for row, n in enumerate((6, 5, 4, 3)):
        for i in range(n):
            y = (i - (n - 1) / 2) * .46; z = .22 + row * .39; R = r.uniform(.19, .23); L = r.uniform(1.5, 1.8); b.tube([(-L, y, z), (L, y, z)], [R, R * .92], 0, 11); b.tube([(-L - .01, y, z), (L + .01, y, z)], [R * .86, R * .8], 1, 11)
    return b.mesh("logs", [mat("bark"), mat("endgrain")])


def spear():
    b = Build(0); b.tube([(0, 0, -.95), (0, 0, 1.25)], [.017, .015], 0, 7); b.tube([(0, 0, 1.22), (0, 0, 1.31), (0, 0, 1.52)], [.02, .042, .003], 1, 4, False); return b.mesh("spear", [mat("timber"), mat("stone")])


def torch_mesh():
    b = Build(0); b.tube([(0, 0, -.35), (0, 0, .45)], [.02, .03], 0, 7); b.ico((0, 0, .50), .065, 1, 2, (1, 1, 1.2), .3); return b.mesh("torch", [mat("timber"), mat("ember")])
