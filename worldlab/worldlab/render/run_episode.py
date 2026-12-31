"""Render every shot of an episode script, one Blender process per shot, resumable at any frame.

python -m worldlab.render.run_episode pilot_island teaser [--scale .25 --step 3 --tag preview]
"""
import argparse, itertools, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DISSOLVE = 10       # extra tail frames so the editor can cross-fade


def main():
    a = argparse.ArgumentParser(); a.add_argument("episode"); a.add_argument("cut"); a.add_argument("--scale", type=float, default=1); a.add_argument("--step", type=int, default=1); a.add_argument("--spp", type=int, default=4); a.add_argument("--tag", default="frames"); a.add_argument("--only"); a.add_argument("--shard", help="i/n: render only the i-th of n equal slices (parallel machines)")
    a = a.parse_args(); run = ROOT / "runs" / a.episode; tl = json.loads((run / "audio/timeline.json").read_text()); fps = 30
    trans = json.loads((ROOT / "experiments" / a.episode / f"{a.cut}.json").read_text())["edit"]["transitions"]; jobs = []
    for k, s in enumerate(tl["shots"]):
        if a.only and s["id"] not in a.only.split(","): continue
        n = round((s["end"] - s["start"]) * fps) + DISSOLVE; tail = k + 1 < len(tl["shots"]) and trans.get(tl["shots"][k + 1]["id"]) == "dissolve"
        jobs += [(s["id"], n / fps, i) for i in range(0, n if tail else n - DISSOLVE, a.step)]
    if a.shard: i, m = map(int, a.shard.split("/")); jobs = jobs[len(jobs) * i // m:len(jobs) * (i + 1) // m]
    for (sid, dur), g in itertools.groupby(jobs, key=lambda j: j[:2]):
        fr = [j[2] for j in g]
        r = subprocess.run([sys.executable, "-m", "worldlab.render.run_shot", a.episode, sid, str(dur), "--w", str(int(1920 * a.scale)), "--h", str(int(1080 * a.scale)), "--spp", str(a.spp), "--at", ",".join(str(i / fps) for i in fr), "--out", str(run / a.tag / sid)], cwd=ROOT, stdout=subprocess.DEVNULL)
        print(sid, len(fr), "exit", r.returncode, flush=True)
        if r.returncode: sys.exit(r.returncode)


if __name__ == "__main__":
    main()
