"""Run the same experiment on many seeds: tells the story engine what is luck and what is law."""
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
import numpy as np
from .engine import Simulation, Rules


def summary(rules):
    s = Simulation(rules).run(); ev = s.events; P = np.array([x["pop"] for x in s.stats])
    first = lambda k: next((e["year"] for e in ev if e["kind"] == k), None)
    worst = max((e for e in ev if e["kind"] in ("war", "epidemic", "storm")), key=lambda e: e["killed"], default=None)
    return dict(seed=rules.seed, food=str(rules.food_per_person), survived=bool(P[-1] > 0), final=int(P[-1]), peak=int(P.max()),
                pop_by_century=P[::100].tolist(), min_forest=min(x["forest"] for x in s.stats), techs=s.stats[-1]["techs"],
                first_war=first("war"), wars=sum(e["kind"] == "war" for e in ev), war_dead=sum(e["killed"] for e in ev if e["kind"] == "war"),
                epidemic_dead=sum(e["killed"] for e in ev if e["kind"] == "epidemic"), worst=worst)


def run(rules: Rules, seeds, out: Path, control_food=0.45, workers=4):
    jobs = [replace(rules, seed=s) for s in seeds] + [replace(rules, seed=s, food_per_person=control_food) for s in seeds]
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(summary, jobs))
    Path(out).write_text(json.dumps(res, indent=0)); return res
