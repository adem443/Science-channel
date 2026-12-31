"""python -m worldlab.render.run_shot <episode> <shot> <seconds> [--w 1920 --h 1080 --spp 6 --at 0,3,6]"""
import argparse, importlib.util, json, sys
from pathlib import Path
from . import core as C, island as I
from ..sim.terrain import World

ROOT = Path(__file__).resolve().parents[2]


def main():
    a = argparse.ArgumentParser(); a.add_argument("episode"); a.add_argument("shot"); a.add_argument("dur", type=float)
    a.add_argument("--w", type=int, default=1920); a.add_argument("--h", type=int, default=1080); a.add_argument("--spp", type=int, default=6); a.add_argument("--at"); a.add_argument("--out"); a.add_argument("--budget", type=float); a.add_argument("--fps", type=int, default=30); a.add_argument("--reverse", action="store_true")
    a = a.parse_args(); run = ROOT / "runs" / a.episode
    sp = importlib.util.spec_from_file_location("shots", ROOT / "experiments" / a.episode / "shots.py"); S = importlib.util.module_from_spec(sp)
    C.reset(a.w, a.h, a.spp, fps=a.fps); sp.loader.exec_module(S); S.W = World.load(run / "sim/world.npz"); S.H = I.History(run / "sim"); S.EV = json.loads((run / "sim/events.json").read_text())
    up = S.SHOTS[a.shot](a.dur); n = round(a.dur * a.fps); fr = [round(float(x) * a.fps) for x in a.at.split(",")] if a.at else range(n)
    out = Path(a.out) if a.out else run / "frames" / a.shot
    ok = C.render_frames(out, fr, lambda f: up(f / a.fps), a.budget); sys.exit(0 if ok else 3)


if __name__ == "__main__":
    main()
