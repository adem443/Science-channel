#!/usr/bin/env python3
"""One command per episode; finished stages are skipped, so a restart continues where it stopped.

    python pipeline.py pilot_island teaser            # sim -> voice -> score -> render -> edit -> qc
    python pipeline.py pilot_island teaser --from edit
"""
import argparse, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent; STAGES = ["sim", "voice", "score", "render", "edit", "qc"]


def main():
    a = argparse.ArgumentParser(); a.add_argument("episode"); a.add_argument("cut"); a.add_argument("--from", dest="start", choices=STAGES); a.add_argument("--until", choices=STAGES, default="qc"); a = a.parse_args()
    run = ROOT / "runs" / a.episode; spec = json.loads((ROOT / "experiments" / a.episode / f"{a.cut}.json").read_text()); force = STAGES[STAGES.index(a.start):] if a.start else []
    mod = lambda m, *x: subprocess.run([sys.executable, "-m", m, a.episode, a.cut, *x], cwd=ROOT).returncode
    def todo(stage, *files): r = stage in force or not all((run / f).exists() for f in files); print(f"[{stage}]", "run" if r else "cached", flush=True); return r
    if todo("sim", "sim/world.npz", "sim/events.json", "sim/ensemble.json"):
        from worldlab.sim.engine import Rules, Simulation; from worldlab.sim import ensemble
        rules = Rules(**json.loads((ROOT / "experiments" / a.episode / "rules.json").read_text())); Simulation(rules).run().save(run / "sim"); ensemble.run(rules, range(1, 17), run / "sim/ensemble.json")
    from worldlab.story import facts
    f, *_ = facts.load(run / "sim"); bad = [c for c in spec["claims"] if not eval(c, {"__builtins__": {}}, f)]
    if bad: sys.exit(f"script contradicts the simulation: {bad}")
    if todo("voice", "audio/voice.wav", "audio/timeline.json"):
        from worldlab.audio import voice; voice.synth(spec, run / "audio")
    if todo("score", "audio/mix_raw.wav"):
        from worldlab.audio import score; score.mix(run / "audio")
    if STAGES.index(a.until) < STAGES.index("render"): return
    print("[render] resumes per frame", flush=True)
    if mod("worldlab.render.run_episode"): sys.exit("render failed")
    out = run / f"{a.episode}_{a.cut}.mp4"
    if todo("edit", out.name) and mod("worldlab.edit.assemble"): sys.exit("edit failed")
    sys.exit(mod("worldlab.qc.check"))


if __name__ == "__main__":
    main()
