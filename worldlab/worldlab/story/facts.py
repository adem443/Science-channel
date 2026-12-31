"""Turns raw run output into a flat dict of checked facts. Scripts may only use numbers from here."""
import json
from pathlib import Path

W20 = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "x x twenty thirty forty fifty sixty seventy eighty ninety".split()


def two(n): return W20[n] if n < 20 else TENS[n // 10] + ("-" + W20[n % 10] if n % 10 else "")
def words(n):
    if n < 100: return two(n)
    if n < 1000: return W20[n // 100] + " hundred" + (" " + two(n % 100) if n % 100 else "")
    return words(n // 1000) + " thousand" + (" " + words(n % 1000) if n % 1000 else "")
def year_words(y): return W20[y // 100] + (" hundred" if y % 100 == 0 else (" oh-" + W20[y % 100] if y % 100 < 10 else " " + two(y % 100)))


def load(sim: Path):
    j = lambda n: json.loads((sim / n).read_text()); ev, st, ens = j("events.json"), j("stats.json"), j("ensemble.json")
    unl = [r for r in ens if r["food"] == "inf"]; wars = [e for e in ev if e["kind"] == "war"]; pl = max((e for e in ev if e["kind"] == "epidemic"), key=lambda e: e["killed"])
    f = dict(founders=st[0]["pop"], years=st[-1]["year"], final_pop=st[-1]["pop"], peak_pop=max(s["pop"] for s in st), villages_200=st[200]["settlements"],
             war_year=wars[0]["year"], war_dead=wars[0]["killed"], wars=len(wars), wars_dead=sum(w["killed"] for w in wars),
             forest_q_year=next(e["year"] for e in ev if e["kind"] == "forest" and e["remaining"] == .25), forest_min=min(s["forest"] for s in st),
             plague_year=pl["year"], plague_dead=pl["killed"], plague_share=pl["killed"] / pl["before"], islands=len(unl), islands_war=sum(r["wars"] > 0 for r in unl), islands_alive=sum(r["survived"] for r in unl))
    return f, ev, st, ens
