"""Pilot cold-open shot list. Each shot returns update(t) with t in seconds; all numbers come from the run."""
import math
import numpy as np
from mathutils import Vector
from worldlab.render import assets as A, core as C, ground as G, island as I
from worldlab.render.core import Cam, hexc, lerp, smooth, sky
from worldlab.sim.engine import Rules, Simulation

W = None; H = None; EV = None


def _aerial(y0, y1, **k): return I.Island(W, H, y0, y1, **k)


def _haze(col, dens, s=1.0): C.Haze.color, C.Haze.density, C.Haze.strength = hexc(col), dens, s


def s1_hundred(D):
    """Year 0. Exactly the 100 founders of the run (their real ages and sexes) on their beach."""
    _haze("efc79a", .00022, .9); f = Simulation(Rules(seed=1), W); r = np.random.default_rng(11)
    g = G.Ground(W, (74, 35), "beach"); sky(17, 205, .95, 5.6, (1, .68, .38), 1.2, hexc("3f7fd0"), hexc("ffc489"))
    P = []; ages = list(zip(f.age.tolist(), f.fem.tolist())); r.shuffle(ages)
    kids = [a for a in ages if a[0] < 12]; ad = [a for a in ages if a[0] >= 12]
    fires = [(0, 0), (-7.5, 7.5), (8.0, 8.5), (.5, 16)]; fl = []
    def add(x, y, face, act, who, **k): p = A.Person(r, (x, y, g.z(x, y)), face, who[1], who[0], act, **k); P.append(p); return p
    for i, (x, y) in enumerate(fires):
        g.put(A.firepit(i), x, y); fl.append(A.Flame((x, y, g.z(x, y) + .12), 1.0, 90, i)); n = 9 if i == 0 else 8
        for k in range(n):
            a = k / n * 6.283 + (.9 if i == 0 else r.uniform(0, 1))
            if i == 0 and (abs(math.sin((a + 1.571) / 2)) < .36 or abs(math.sin((a - 1.571) / 2)) < .17): continue                # leave the camera a gap to look through
            who = ad.pop() if (k % 4 or not kids) else kids.pop(); R = 1.95 + r.uniform(0, .35); add(x + math.cos(a) * R, y + math.sin(a) * R, a + math.pi, "sit", who)
    fruit = [["fruit_r", "fruit_o"], ["fruit_y", "fruit_g"], ["fruit_o", "fruit_p"], ["fruit_r", "fruit_y"]]; bas = [A.basket(i, c) for i, c in enumerate(fruit)]
    for i in range(16):
        a = r.uniform(0, 6.28); c = fires[i % 4]; R = r.uniform(2.9, 4.2); g.put(bas[i % 4], c[0] + math.cos(a) * R, c[1] + math.sin(a) * R, a, r.uniform(1, 1.35))
    for x, y, s, k in ((-1.05, -2.75, 1.0, 0), (-.35, -2.95, .9, 1), (.95, -2.7, 1.05, 2), (1.7, -2.9, .9, 3), (-1.8, -2.9, .95, 2)): g.put(bas[k], x, y, k, s)
    for x, y, q in ((-5, 1.6, .5), (5.2, 2.6, -.4), (12.5, 3, .2)): g.put(A.fish_rack(int(x) % 7), x, y, q)
    for i, (x, y) in enumerate([(-13, 13), (-6.5, 21), (3, 25), (11, 20), (16.5, 13), (-16, 4), (-14, 23), (19, 24)]): g.put(A.hut_real(i % 4), x, y, math.atan2(4 - y, -x), r.uniform(.95, 1.1))
    for i, x in enumerate((-15, -9, 10, 17)): b = g.put(A.boat(i), x, -19 + i % 2, 1.3 + i * .2, 1.35)
    movers = []
    while ad or kids:
        who = kids.pop() if (kids and r.random() < .4) or not ad else ad.pop(); a = r.uniform(0, 6.28); R = r.uniform(5, 15); x, y = math.cos(a) * R, 6 + math.sin(a) * R * .8
        if abs(x) < 4.6 and y < 3 or min(math.hypot(x - u, y - v) for u, v in fires) < 3: ad.append(who) if who[0] >= 12 else kids.append(who); continue
        if who[0] < 12: movers.append((add(x, y, a, "run", who), r.uniform(.9, 1.6), 1.9))
        elif r.random() < .45: movers.append((add(x, y, r.uniform(0, 6.28), "carry", who, carry=bas[len(P) % 4]), 0, 1.05))
        elif r.random() < .35: movers.append((add(x, y, r.uniform(0, 6.28), "walk", who), 0, 1.15))
        else: add(x, y, math.atan2(6 - y, -x) + r.normal(0, .5), r.choice(["idle", "cheer", "tend"], p=[.6, .15, .25]), who)
    assert len(P) == 100, len(P); base = [(m, m[0].loc.copy(), m[0].face) for m in movers]; z = g.z(0, 0)
    cam = Cam([(0, (.25, -4.0, z + .86), (.1, 1.6, z + .86), 45, 1.6), (D * .42, (-.1, -5.0, z + 1.35), (0, 2, z + 1.0), 37, 2.2), (D, (-3.4, -16.5, z + 6.4), (.5, 9, z + 1.2), 29, 5)], .05)
    def up(t):
        for (p, R, v), l, fc in base:
            if R: a = fc + v * t / R; q = l + Vector((math.cos(a) * R, math.sin(a) * R, 0)); p.face = a + math.pi / 2
            else:
                q = l + Vector((math.cos(fc), math.sin(fc), 0)) * v * (t - D / 2)
            q.z = g.z(q.x, q.y); p.loc = q
        for p in P: p.pose(t)
        for x in fl: x.update(t)
        g.smat.node_tree.nodes["wt"].outputs[0].default_value = t * .35; cam.apply(t)
    return up


def s2_reveal(D):
    """Whole untouched island, year 0."""
    _haze("cdd6e2", .0008, .85); isl = _aerial(0, 0); sky(22, 215, .6, 7.0, (1, .76, .5), .7, hexc("356fb5"), hexc("ffdcb4")); cl = I.clouds(12, isl.L, 25, 4, (6, 11), (0, -30, 105)); isl.update(0, 0)
    x, y, z = isl.cent[0]; cam = Cam([(0, (x - 3, y - 17, 5.5), (x + 1, y + 4, 1.2), 34, 2.8), (D * .5, (x + 2, y - 52, 24), (x + 12, y + 28, 2), 34, 4), (D, (14, -150, 72), (2, -4, 0), 40, 6)], dof_scale=60)
    def up(t): isl.smat.node_tree.nodes["wt"].outputs[0].default_value = t * .35; cl(t); cam.apply(t)
    return up


def s3_growth(D):
    """Year 1 -> 200, villages of the south-west coast appear where agents founded them."""
    _haze("cfdbe6", .0013, .8); isl = _aerial(0, 200); s = sky(38, 215, .55, 5.6, (1, .88, .7), .6, hexc("2f6fbb"), hexc("e6e4dc")); cl = I.clouds(9, isl.L, 26, 8, (7, 11), (-30, -45, 55))
    x, y, z = isl.cent[0]; cam = Cam([(0, (x - 13, y - 19, 9), (x + 1, y + 4, .8), 38, 3.5), (D * .5, (x - 8, y - 30, 17), (x + 4, y + 7, .5), 37, 4), (D, (x + 3, y - 40, 27), (x + 4, y + 11, 0), 37, 5)], dof_scale=60)
    def up(t): yr = float(np.clip((t - .3) / (D - 2.1), 0, 1)) * 200; isl.update(yr, t, yr / 200); cl(t * 3); s.rotation_euler.z = math.radians(-18 + 36 * t / D) + s0; cam.apply(t)
    s0 = s.rotation_euler.z
    return up


def s4_war(D):
    """Year 219: villages 2 and 5 on a felled clearing. Cuts before contact -- no gore."""
    _haze("4a6594", .0070, .62); g = G.Ground(W, (75, 47), "stumps", 8, 9000, 24); r = np.random.default_rng(5); sky(24, 75, .75, 1.9, (.50, .66, 1), 3, hexc("1b2f5c"), hexc("8194bf"))
    P = []; sp, to = A.spear(), A.torch_mesh(); lights = []
    for side, n in ((-1, 26), (1, 17)):
        for i in range(n):
            row = i // 9; x = side * (4.4 + row * 1.5 + r.uniform(-.35, .35)); y = 1.2 + (i % 9) * 1.25 + r.uniform(-.3, .3); torch = i % 4 == 1; fem = r.random() < .22
            p = A.Person(r, (x, y, g.z(x, y)), 0 if side < 0 else math.pi, fem, int(r.integers(17, 48)), "spear", carry=to if torch else sp, stern=True); p.side = side; p.stop = 2.25 + row * .95 + r.uniform(-.2, .2); p.sp0 = r.uniform(.8, 1.15); P.append(p)
            if torch and len(lights) < 9: lights.append((C.point((0, 0, 0), (1, .47, .16), 75, .10), p))
    logs = A.log_pile(); g.put(logs, 0, 6.2, .12)
    fl = [A.Flame((l[1].loc.x, l[1].loc.y, -5), .30, 0, 20 + i) for i, l in enumerate(lights)]
    for q, (x, y) in enumerate(((-11.5, 15), (12.5, 13))): g.put(A.hut_real(q), x, y, math.atan2(-y, -x), 1); fl.append(A.Flame((x + (2.2 if q else -2.4), y - 2.8, g.z(x, y)), 1.3, 170, q))
    z = g.z(0, 0); cam = Cam([(0, (-6.6, -2.6, z + 1.25), (-2.6, 4.2, z + 1.35), 38, 1.6), (D * .55, (-1.2, -5.4, z + 1.25), (.4, 5, z + 1.25), 32, 2.5), (D, (.4, -6.6, z + 1.15), (0, 5, z + 1.2), 32, 2.8)], .05); T0 = D * .66
    def up(t):
        for p in P:
            room = max(0, abs(p.loc0.x) - p.stop); adv = room * (1 - math.exp(-(max(0, t - T0) ** 1.6) * 1.1 * p.sp0)); p.act = "charge" if t > T0 + .12 * p.sp0 else "spear"; q = p.loc0 - Vector((p.side * adv, 0, 0)); q.z = g.z(q.x, q.y); p.loc = q; p.pose(t)
        for (l, p), fm in zip(lights, fl): tip = p.tip(); fm.move(tip); l.location = tip + Vector((-p.side * .12, -.1, .22)); l.data.energy = 130 * (1 + .3 * math.sin(t * 17 + p.ph) * math.sin(t * 7.3 + p.ph * 2))
        for x in fl: x.update(t)
        cam.apply(t)
    for p in P: p.loc0 = p.loc.copy()
    return up


def s5_forest(D):
    """Year 219 -> 549: felling plus the two wildfires the run recorded (452, 497)."""
    _haze("d8c6b6", .0011, .8); isl = _aerial(219, 549); sky(24, 235, .5, 6.6, (1, .72, .46), .8, hexc("3f6fae"), hexc("f6cfa6")); cl = I.clouds(6, isl.L, 27, 3, (7, 11), (55, -50, 75))
    cam = Cam([(0, (86, -78, 24), (44, -22, 1), 38, 4.5), (D, (66, -104, 40), (34, -18, 1), 38, 5)], dof_scale=70); wf = [e for e in EV if e["kind"] == "wildfire" and 219 < e["year"] < 549]
    def up(t):
        yr = 219 + 330 * float(np.clip((t - .1) / (D - 1.5), 0, 1)); f = [(e["y"], e["x"], e["radius"], a) for e in wf if 0 < (a := (yr - e["year"] + 22) / 40) < 1]; isl.update(yr, t, (yr - 219) / 330, fires=f); cl(t * 3); cam.apply(t)
    return up


def s6_plague(D):
    """Year 906: night. One window in six goes dark -- the run lost 17.5 % of everyone alive."""
    e = next(e for e in EV if e["kind"] == "epidemic" and e["year"] == 906); frac = e["killed"] / e["before"]
    _haze("37528a", .0045, .5); isl = _aerial(905, 905); sky(34, 60, .55, 1.7, (.52, .68, 1), 1.5, hexc("12254f"), hexc("4a679c")); src = isl.cent[e["source"]]; d = np.hypot(isl.hp[:, 0] - src[0], isl.hp[:, 1] - src[1]); hit = np.random.default_rng(3).random(len(d)) < frac * 1.0
    cl = I.clouds(6, isl.L, 23, 14, (8, 12), (src[0], src[1], 45)); cam = Cam([(0, (src[0] + 5, src[1] - 23, 11), (src[0], src[1] + 1, .8), 40, 2.8), (D, (src[0] - 9, src[1] - 42, 24), (src[0], src[1] + 12, 0), 38, 4)], dof_scale=60)
    pl = [C.point((x, y, z + 1.3), (1, .62, .28), 60, 1.0) for x, y, z in isl.cent.values() if math.hypot(x - src[0], y - src[1]) < 60]
    def up(t): fr = smooth(.5, D * .8, t) * 75; k = np.where(hit, 1 - np.clip((fr - d) / 4, 0, 1), 1); isl.update(905, t, 0, lights=2.4, dark=lambda _: k); cl(t); cam.apply(t)
    return up


def s7_final(D):
    """Year 1000, first light over the finished world."""
    _haze("b9c6dc", .0006, .85); isl = _aerial(1000, 1000); sky(15, 40, .75, 6.6, (1, .66, .38), 1.0, hexc("2f6cc0"), hexc("ffc894")); big = max(H.S[-1], key=lambda r: r[3]); x, y, z = isl.cent[int(big[0])]
    cl = I.clouds(14, isl.L, 25, 21, (7, 13), (x, y, 50)); cx, cy = x / (math.hypot(x, y) + 1e-6), y / (math.hypot(x, y) + 1e-6); isl.update(1000, 0, 0, lights=.55)
    cam = Cam([(0, (x + cx * 9 - cy * 5, y + cy * 9 + cx * 5, z + 2.6), (x, y, z + .5), 32, 2.0), (D * .45, (x + cx * 30, y + cy * 30, z + 12), (x - cx * 4, y - cy * 4, z + .6), 34, 3.5), (D, (cx * 132, cy * 132, 52), (0, 0, 2), 36, 6)], dof_scale=60)
    def up(t): isl.smat.node_tree.nodes["wt"].outputs[0].default_value = t * .35; cl(t); cam.apply(t)
    return up


SHOTS = dict(s1=s1_hundred, s2=s2_reveal, s3=s3_growth, s4=s4_war, s5=s5_forest, s6=s6_plague, s7=s7_final)
