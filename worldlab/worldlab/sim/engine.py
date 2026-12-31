"""Agent-based civilisation engine (yearly step, every human is an individual agent).

Design rule: this file contains mechanisms and rates, never outcomes. Assumptions
are listed in docs/MODEL.md. All randomness flows from one seed.
"""
from __future__ import annotations
import json
from collections import defaultdict
from dataclasses import dataclass, asdict, field
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
from .terrain import World, make_island
from .tech import TECHS, BY_KEY

LOCI = 24


@dataclass
class Rules:
    """Experiment knobs. An episode = a seed + a changed rule set."""
    name: str = "unlimited_food"
    seed: int = 1
    years: int = 1000
    founders: int = 100
    food_per_person: float = float("inf")   # rations grown per head at full land; inf = never hungry
    base_fertility: float = .30             # yearly birth chance, partnered woman at peak age
    epidemic_rate: float = 1.0
    war: bool = True
    disasters: bool = True
    timber_per_head: float = .45            # units / person / year at tech 0
    innovation: float = 1.0
    comfort_density: float = 110.0          # people a village cell-cluster absorbs before crowding
    max_agents: int = 120_000


@dataclass
class Settlement:
    id: int
    y: int
    x: int
    founded: int
    parent: int
    techs: set = field(default_factory=set)
    houses: float = 0.0          # living places
    grievance: float = 0.0
    disease: float = 0.0         # experienced burden, drives the search for medicine
    timber_short: float = 0.0
    peak: int = 0
    dead: int | None = None

    def fx(self, k):
        return sum(BY_KEY[t].fx.get(k, 0) for t in self.techs)


class Simulation:
    def __init__(self, rules: Rules, world: World | None = None):
        self.r = rules
        self.rng = np.random.default_rng(rules.seed * 7919 + 13)
        self.w = world or make_island(rules.seed)
        self.k = 4                                     # sim cell = 4x4 terrain cells
        b = lambda a, f=np.mean: f(a.reshape(self.w.n // self.k, self.k, -1, self.k), axis=(1, 3))
        self.H, self.S = b(self.w.height), b(self.w.slope)
        self.land = b(self.w.land.astype(float)) > .5
        self.K = b(self.w.forest0) * self.land         # forest carrying capacity
        self.F = self.K.copy()
        self.fresh = b(self.w.fresh)
        self.coast = np.exp(-ndi.distance_transform_edt(self.land) / 3) * self.land
        self.cell_km = self.w.size_km / self.H.shape[0]
        self.flat = np.clip(1 - self.S * 2.2, 0, 1) * self.land * (self.H < 420)
        self.sett: list[Settlement] = []
        self.events, self.stats, self.snaps = [], [], []
        self.flags = {}
        self._gen = 0
        self._founders()

    # ---------------------------------------------------------------- setup
    def log(self, year, kind, weight, **d):
        self.events.append(dict(year=int(year), kind=kind, weight=round(float(weight), 3), **d))

    def _founders(self):
        n, g = self.r.founders, self.rng
        self.age = g.integers(2, 45, n).astype(np.int16)
        self.fem = np.arange(n) % 2 == 0
        self.home = np.zeros(n, np.int32)
        self.gen = np.zeros(n, np.int32)
        self.gene = np.arange(2 * n, dtype=np.int32).reshape(n, 2)[:, :, None].repeat(LOCI, 2)
        self.F_in = np.zeros(n)                       # inbreeding coefficient (marker based)
        self.curio = g.normal(1, .25, n).clip(.2, 2)  # heritable curiosity
        self.immune = np.full(n, -999, np.int32)      # year of last epidemic survived
        i = np.unravel_index(np.argmax(self.suit() + g.normal(0, .02, self.H.shape)), self.H.shape)
        self.sett = [Settlement(0, int(i[0]), int(i[1]), 0, -1, houses=n)]
        self.log(0, "landing", 1, pop=n, women=int(self.fem.sum()), children=int((self.age < 15).sum()))

    def suit(self):
        s = self.flat * (.35 + .65 * self.fresh) * (.5 + .5 * self.coast) * (.4 + .6 * ndi.gaussian_filter(self.F, 2) / (self.K.max() + 1e-9))
        for t in self.sett:
            if t.dead is None:
                d = np.hypot(*(np.indices(s.shape) - np.array([t.y, t.x])[:, None, None])) * self.cell_km
                s = s * np.clip((d - 1.0) / 1.2, 0, 1)
        return np.where(self.land, s, -1)

    # ---------------------------------------------------------------- helpers
    def live(self):
        return [s for s in self.sett if s.dead is None]

    def dist(self, a, b):
        return np.hypot(a.y - b.y, a.x - b.x) * self.cell_km

    def capacity(self, s):
        """People the site absorbs comfortably: flat land in reach x building technology."""
        y0, x0 = max(s.y - 3, 0), max(s.x - 3, 0)
        flat = self.flat[y0:s.y + 4, x0:s.x + 4].sum() / 49
        return self.r.comfort_density * (.4 + 5.0 * flat) * (1 + 1.6 * s.fx("density"))

    def kill(self, mask):
        keep = ~mask
        for a in ("age", "fem", "home", "gen", "gene", "F_in", "curio", "immune"):
            setattr(self, a, getattr(self, a)[keep])

    # ---------------------------------------------------------------- one year
    def step(self, t):
        g, r = self.rng, self.r
        live = self.live(); ns = len(self.sett)
        pop = np.bincount(self.home, minlength=ns)
        cap = np.ones(ns); crowd = np.zeros(ns)
        for s in live:
            cap[s.id] = self.capacity(s); crowd[s.id] = pop[s.id] / cap[s.id]
        arr = lambda k, d=0.0: np.array([s.fx(k) if s.dead is None else d for s in self.sett])
        sanit, medic = arr("sanitation").clip(0, .8), arr("medicine").clip(0, .8)

        # food ---------------------------------------------------------------
        if np.isinf(r.food_per_person):
            hunger = np.zeros(ns)
        else:
            farm = np.array([cap[s.id] * r.food_per_person * (1 + .5 * s.fx("build")) if s.dead is None else 1 for s in self.sett])
            hunger = np.clip(1 - farm / np.maximum(pop, 1), 0, .9)

        # timber: the resource food cannot replace ----------------------------
        for s in live:
            if not pop[s.id]:
                continue
            want = pop[s.id] * r.timber_per_head * max(.25, 1 - s.fx("wood_save")) * .010
            rad = 6; y0, x0 = max(s.y - rad, 0), max(s.x - rad, 0)
            sl = np.s_[y0:s.y + rad + 1, x0:s.x + rad + 1]
            f = self.F[sl]; yy, xx = np.indices(f.shape)
            near = np.exp(-np.hypot(yy + y0 - s.y, xx + x0 - s.x) / 2.2) * f
            tot = near.sum()
            got = min(want, tot * .30)
            self.F[sl] = np.clip(f - near / (tot + 1e-9) * got, 0, 1)
            short = 1 - got / want if want > 0 else 0
            s.timber_short += .15 * (short - s.timber_short)
            build = pop[s.id] * .05 * (1 + s.fx("build")) * (1 - .8 * short)
            s.houses = s.houses * .985 + (min(build, max(pop[s.id] * 1.1 - s.houses * .985, 0)))
        regrow = .022 * np.ones_like(self.F)
        for s in live:
            if "replant" in s.techs:
                regrow[max(s.y - 6, 0):s.y + 7, max(s.x - 6, 0):s.x + 7] *= 1 + BY_KEY["replant"].fx["regrow"]
        self.F += regrow * (self.F + .02) * (1 - self.F / (self.K + 1e-6)).clip(-1, 1) * (self.K > .02)
        self.F = np.clip(self.F, 0, self.K)
        houses = np.array([s.houses for s in self.sett]); short = np.array([s.timber_short for s in self.sett])
        homeless = np.clip(1 - houses / np.maximum(pop, 1), 0, 1)

        # deaths --------------------------------------------------------------
        a = self.age; h = self.home
        m = .0015 + .00009 * np.exp(.092 * a)                       # Gompertz-Makeham ageing
        infant = (.17 * np.exp(-a / 1.1) + .012 * (a < 15)) * (1 - .6 * (sanit + medic).clip(0, 1))[h]
        endemic = .011 * np.minimum(crowd, 4)[h] ** 1.3 * (1 - sanit)[h]
        exposure = .012 * homeless[h]
        m = m + infant * (1 + 3.0 * self.F_in) + endemic + exposure + .25 * hunger[h]
        dead = g.random(len(a)) < m
        self.kill(dead)

        # epidemics: sparks scale with crowded people, spread follows contact ---
        self._epidemic(t, live, pop, crowd, sanit, medic)
        # births --------------------------------------------------------------
        self._births(t, crowd, homeless, hunger)
        # moving, founding ----------------------------------------------------
        self._migrate(t, crowd, short)
        self._ideas(t, crowd)
        if r.war:
            self._conflict(t, crowd)
        if r.disasters:
            self._disaster(t)
        self.age += 1
        self._bookkeeping(t)

    def _births(self, t, crowd, homeless, hunger):
        g = self.rng; h = self.home; ns = len(self.sett)
        men = np.where(~self.fem & (self.age >= 17) & (self.age < 60))[0]
        w = np.where(self.fem & (self.age >= 16) & (self.age < 45))[0]
        if not len(men) or not len(w) or len(self.age) > self.r.max_agents:
            return
        mc = np.bincount(h[men], minlength=ns); wc = np.bincount(h[w], minlength=ns)
        partnered = np.minimum(1, mc / np.maximum(wc, 1) * 1.05)
        peak = np.exp(-((self.age[w] - 25) / 9.0) ** 2)
        # crowding and housing lower wanted family size; abundance alone does not raise it forever
        p = self.r.base_fertility * peak * partnered[h[w]] / (1 + .55 * crowd[h[w]] ** 1.6) * (1 - .5 * homeless[h[w]]) * (1 - .8 * hunger[h[w]])
        mum = w[g.random(len(w)) < p]
        if not len(mum):
            return
        order = men[np.argsort(h[men], kind="stable")]
        start = np.searchsorted(h[order], np.arange(ns))
        dad = order[start[h[mum]] + (g.random(len(mum)) * mc[h[mum]]).astype(int)]
        L = np.arange(LOCI); k = len(mum)
        e = self.gene[mum][np.arange(k)[:, None], g.integers(0, 2, (k, LOCI)), L]
        s = self.gene[dad][np.arange(k)[:, None], g.integers(0, 2, (k, LOCI)), L]
        cat = np.concatenate
        self.gene = cat([self.gene, np.stack([e, s], 1)])
        self.F_in = cat([self.F_in, (e == s).mean(1)])
        self.age = cat([self.age, np.zeros(k, np.int16)])
        self.fem = cat([self.fem, g.random(k) < .488])
        self.home = cat([self.home, h[mum]])
        gen = np.maximum(self.gen[mum], self.gen[dad]) + 1
        self.gen = cat([self.gen, gen])
        self.curio = cat([self.curio, ((self.curio[mum] + self.curio[dad]) / 2 + g.normal(0, .15, k)).clip(.2, 2)])
        self.immune = cat([self.immune, np.full(k, -999, np.int32)])

    def _epidemic(self, t, live, pop, crowd, sanit, medic):
        g = self.rng
        risk = np.array([pop[s.id] * min(crowd[s.id], 3) * (1 - sanit[s.id]) for s in live]) * 1.1e-5 * self.r.epidemic_rate
        for s in live:
            s.disease *= .97
        if not len(risk) or g.random() > 1 - np.exp(-risk.sum()):
            return
        src = live[g.choice(len(live), p=risk / risk.sum())]
        R0, cfr = g.uniform(1.4, 4.5), g.beta(1.6, 9)
        hit, front, killed = {src.id}, [src], 0; before = len(self.age)
        while front:
            s = front.pop()
            here = np.where(self.home == s.id)[0]
            if not len(here):
                continue
            sus = (t - self.immune[here]) > 45
            reff = R0 * sus.mean() * (1 - .6 * sanit[s.id]) * (1 - s.fx("quarantine")) * min(1.3, .6 + .4 * crowd[s.id])
            if reff <= 1:
                continue
            z = 0.8
            for _ in range(30):
                z = 1 - np.exp(-reff * z)
            sick = here[sus & (g.random(len(here)) < z)]
            frail = 1 + .8 * (self.age[sick] < 6) + 1.2 * (self.age[sick] > 50) + 1.5 * self.F_in[sick]
            die = g.random(len(sick)) < cfr * (1 - medic[s.id]) * frail
            self.immune[sick] = t; self.age[sick[die]] = 30000        # marked, removed below
            killed += int(die.sum()); s.disease = min(1, s.disease + 6 * die.sum() / len(here))
            for o in live:
                if o.id not in hit and g.random() < np.exp(-self.dist(s, o) / (3.0 * (1 + s.fx("trade")))) * (1 - o.fx("quarantine")):
                    hit.add(o.id); front.append(o)
        self.kill(self.age == 30000)
        if killed > max(6, .03 * before):
            self.log(t, "epidemic", killed / before, killed=killed, before=before, towns=len(hit), source=src.id,
                     fatality=round(float(cfr), 3))

    def _migrate(self, t, crowd, short):
        g = self.rng; live = self.live()
        pop = np.bincount(self.home, minlength=len(self.sett))
        for s in live:
            n = pop[s.id]
            press = max(crowd[s.id] - .8, 0) * .5 + short[s.id] * .5 + s.grievance * .4
            if n < 24 or press < .08:
                continue
            # leave together to found a new village
            if n > 60 and g.random() < min(.25, press * .10):
                S = self.suit(); d = np.hypot(*(np.indices(S.shape) - np.array([s.y, s.x])[:, None, None])) * self.cell_km
                S = S * np.exp(-d / (4.0 * (1 + s.fx("trade"))))
                i = np.unravel_index(np.argmax(S), S.shape)
                if S[i] > .035:
                    cand = np.where((self.home == s.id) & (self.age < 40))[0]
                    k = min(int(n * g.uniform(.12, .3)), len(cand), 160)
                    if k >= 16:
                        new = Settlement(len(self.sett), int(i[0]), int(i[1]), t, s.id, set(s.techs), houses=k * .5)
                        self.home[g.choice(cand, k, replace=False)] = new.id
                        self.sett.append(new)
                        self.log(t, "founding", .1 + .3 / len(self.sett), settlement=new.id, parent=s.id, settlers=k)
                        continue
            # otherwise individuals drift to less crowded neighbours
            opts = [o for o in self.live() if o.id != s.id and o.id < len(crowd) and crowd[o.id] < crowd[s.id] * .8]
            if opts:
                wgt = np.array([np.exp(-self.dist(s, o) / 4) for o in opts])
                cand = np.where((self.home == s.id) & (self.age > 14) & (self.age < 45))[0]
                mv = cand[g.random(len(cand)) < min(.06, press * .03)]
                if len(mv):
                    self.home[mv] = np.array([o.id for o in opts])[g.choice(len(opts), len(mv), p=wgt / wgt.sum())]

    def _ideas(self, t, crowd):
        g = self.rng; live = self.live()
        adult = (self.age > 14) & (self.age < 70)
        brains = np.bincount(self.home[adult], self.curio[adult] ** 2, minlength=len(self.sett))
        total = len(self.age)
        for s in live:
            b = brains[s.id]
            if b < 3:
                continue
            c = crowd[s.id] if s.id < len(crowd) else 0
            # nobody needs a plough here: only the *other* pressures push discovery
            need = {"crowding": min(c, 2), "disease": min(2, 3 * s.disease + .2 * c), "timber": 2 * s.timber_short,
                    "conflict": 2 * s.grievance, "play": .35}
            for tk in TECHS:
                if tk.key in s.techs or any(p not in s.techs for p in tk.prereq):
                    continue
                p = 2.1e-3 * self.r.innovation * (b / 100) ** .55 * (.12 + need[tk.need]) * (1 + s.fx("learning")) / tk.work ** 1.25
                if g.random() < p:
                    s.techs.add(tk.key)
                    if tk.key not in self.flags:
                        self.flags[tk.key] = t
                        self.log(t, "discovery", .15 + tk.work / 60, tech=tk.key, label=tk.label, settlement=s.id, need=tk.need, pop=total)
            for o in live:                                          # ideas travel with traders
                diff = o.techs - s.techs
                if diff and o is not s and g.random() < .05 * np.exp(-self.dist(s, o) / (4 * (1 + o.fx("trade")))):
                    ok = [k for k in sorted(diff) if all(p in s.techs for p in BY_KEY[k].prereq)]
                    if ok:
                        s.techs.add(ok[g.integers(len(ok))])
            # small groups forget what nobody is left to teach
            if s.techs and g.random() < .02 * np.exp(-b / 25) * (1 - min(.9, s.fx("retain"))):
                leaf = [k for k in sorted(s.techs) if not any(k in BY_KEY[o].prereq for o in s.techs)]
                k = leaf[g.integers(len(leaf))]; s.techs.discard(k)
                if not any(k in o.techs for o in live):
                    self.log(t, "lost_knowledge", .5, tech=k, label=BY_KEY[k].label); self.flags.pop(k, None)

    def _conflict(self, t, crowd):
        g = self.rng; live = self.live(); pop = np.bincount(self.home, minlength=len(self.sett))
        for s in live:
            c = crowd[s.id] if s.id < len(crowd) else 0
            stress = .5 * max(c - 1, 0) + .8 * s.timber_short
            s.grievance += .06 * (min(stress, 1.2) * (1 - min(.85, s.fx("peace"))) - s.grievance)
        for i, a in enumerate(live):
            for b in live[i + 1:]:
                d = self.dist(a, b)
                if d > 5 or min(pop[a.id], pop[b.id]) < 30:
                    continue
                if g.random() < .035 * (a.grievance * b.grievance) ** 1.0 * np.exp(-d / 2.5):
                    lethal = g.beta(2, 14) * (1 + max(a.fx("war"), b.fx("war")))
                    dead = np.zeros(len(self.age), bool); lost = []
                    pa = pop[a.id] / (pop[a.id] + pop[b.id]); aw = g.random() < pa ** 2 / (pa ** 2 + (1 - pa) ** 2)
                    for s, win in ((a, aw), (b, not aw)):
                        q = lethal * (.6 if win else 1.4)
                        fight = (self.home == s.id) & (self.age > 14) & (self.age < 50)
                        risk = np.where(self.fem, .35, 1.6) * q
                        k = fight & (g.random(len(self.age)) < risk); dead |= k; lost.append(int(k.sum()))
                        s.grievance *= .35; s.houses *= 1 - q
                    n0 = len(self.age); self.kill(dead); k = sum(lost)
                    pop = np.bincount(self.home, minlength=len(self.sett))
                    self.flags["wars"] = self.flags.get("wars", 0) + 1
                    self.log(t, "war", min(1, .15 + 4 * k / n0), killed=k, before=n0, a=a.id, b=b.id, first=self.flags["wars"] == 1)

    def _disaster(self, t):
        g = self.rng
        if g.random() < .012:                         # great storm: hits the coast
            sev = g.beta(2, 5); ex = np.array([self.coast[s.y, s.x] * (1 - .5 * min(1, s.fx("density") / 2)) for s in self.sett])
            dead = g.random(len(self.age)) < .10 * sev * ex[self.home]; k = int(dead.sum()); n0 = len(self.age)
            self.kill(dead)
            for s in self.live():
                s.houses *= 1 - .7 * sev * ex[s.id]
            if k > 5:
                self.log(t, "storm", min(1, .1 + 5 * k / n0), killed=k, before=n0)
        if g.random() < .004:                         # wildfire in dry forest
            c = np.argwhere(self.F > .35)
            if len(c):
                y, x = c[g.integers(len(c))]; rad = g.uniform(3, 14)
                d = np.hypot(*(np.indices(self.F.shape) - np.array([y, x])[:, None, None])); b = d < rad
                lost = float((self.F[b] * .85).sum() / (self.F.sum() + 1e-9)); self.F[b] *= .15
                self.log(t, "wildfire", .1 + lost, forest_lost=round(lost, 3), y=int(y), x=int(x), radius=round(float(rad), 1))

    def _bookkeeping(self, t):
        pop = np.bincount(self.home, minlength=len(self.sett)); n = int(pop.sum())
        for s in self.live():
            s.peak = max(s.peak, int(pop[s.id]))
            if pop[s.id] < 5:
                s.dead = t; tgt = [o for o in self.live()]
                if tgt and pop[s.id]:
                    self.home[self.home == s.id] = min(tgt, key=lambda o: self.dist(s, o)).id
                if s.peak > 60:
                    self.log(t, "abandoned", .25 + min(.5, s.peak / 4000), settlement=s.id, peak=s.peak, age=t - s.founded)
        fc = float(self.F.sum() / self.K.sum())
        self.stats.append(dict(year=t, pop=n, settlements=len(self.live()), largest=int(pop.max()) if n else 0,
                               forest=round(fc, 4), inbreeding=round(float(self.F_in.mean()) if n else 0, 4),
                               techs=len(set().union(*[s.techs for s in self.live()] or [set()])),
                               grievance=round(float(np.mean([s.grievance for s in self.live()] or [0])), 3),
                               median_age=float(np.median(self.age)) if n else 0, gen=int(self.gen.max()) if n else 0,
                               founder_lines=int(len(np.unique(self.gene // 2))) if n and t % 10 == 0 else None))
        for m in (500, 1000, 5000, 10000, 25000, 50000):
            if n >= m and m not in self.flags:
                self.flags[m] = t; self.log(t, "population", .2, pop=m)
        for q in (.75, .5, .25, .1):
            if fc < q and ("f", q) not in self.flags:
                self.flags[("f", q)] = t; self.log(t, "forest", .25 + (1 - q) * .4, remaining=q, pop=n)
        if n == 0:
            self.log(t, "extinction", 1)
        if t % 5 == 0 or n == 0:
            self.snaps.append((t, self.F.astype(np.float32).copy(),
                               np.array([(s.id, s.y, s.x, pop[s.id], s.houses, s.fx("density"), s.grievance, s.founded) for s in self.live()], np.float32)))

    def run(self):
        self._bookkeeping(0)
        for t in range(1, self.r.years + 1):
            if not len(self.age):
                break
            self.step(t)
        return self

    # ---------------------------------------------------------------- output
    def save(self, out: Path):
        out = Path(out); out.mkdir(parents=True, exist_ok=True)
        self.w.save(out / "world.npz")
        rules = asdict(self.r); rules["food_per_person"] = str(rules["food_per_person"])
        (out / "rules.json").write_text(json.dumps(rules, indent=1))
        (out / "events.json").write_text(json.dumps(self.events, indent=0))
        (out / "stats.json").write_text(json.dumps(self.stats))
        d = {f"F{t}": F for t, F, _ in self.snaps} | {f"S{t}": S for t, _, S in self.snaps}
        np.savez_compressed(out / "snaps.npz", years=[t for t, *_ in self.snaps], **d)
