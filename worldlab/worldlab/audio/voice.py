"""Offline neural narration (Kokoro-82M, Apache-2.0). Returns a timeline every other stage follows."""
import json, os
from pathlib import Path
import numpy as np, soundfile as sf

SR = 48000
MODELS = Path(os.environ.get("WORLDLAB_CACHE", Path.home() / ".cache/worldlab"))
GAP = .22


def synth(ep: dict, out: Path):
    from kokoro_onnx import Kokoro
    from scipy.signal import resample_poly
    k = Kokoro(str(MODELS / "kokoro-v1.0.onnx"), str(MODELS / "voices-v1.0.bin")); out.mkdir(parents=True, exist_ok=True)
    lang = "en-gb" if ep["voice"].startswith("b") else "en-us"; t = 0.0; tl = dict(shots=[], lines=[]); buf = []
    for sh in ep["shots"]:
        t0 = t; t += sh["pre"]
        for i, line in enumerate(sh["say"]):
            a, sr = k.create(line, voice=ep["voice"], speed=ep["speed"], lang=lang); a = resample_poly(a, 2, 1).astype(np.float32); lv = np.abs(a) > .012
            i0, i1 = max(np.argmax(lv) - 900, 0), len(a) - max(np.argmax(lv[::-1]) - 2400, 0); a = a[i0:i1]; a *= .11 / np.sqrt((a[np.abs(a) > .01] ** 2).mean())
            ws = line.split(); c = np.cumsum([0] + [len(w) + 1.5 + 2 * (w[-1] in ",.") for w in ws]); c = c / c[-1] * len(a) / SR
            tl["lines"].append(dict(shot=sh["id"], text=line, start=t, end=t + len(a) / SR, words=[[w, round(t + c[j], 3), round(t + c[j + 1], 3)] for j, w in enumerate(ws)])); buf.append((t, a)); t += len(a) / SR + (GAP if i < len(sh["say"]) - 1 else 0)
        t += sh["post"] + (ep["tail"] if sh is ep["shots"][-1] else 0); t = round(t * ep["fps"]) / ep["fps"]; tl["shots"].append(dict(id=sh["id"], start=t0, end=t))
    v = np.zeros(int(t * SR) + 1, np.float32)
    for s, a in buf: i = int(s * SR); v[i:i + len(a)] += a[:len(v) - i]
    sf.write(out / "voice.wav", v, SR); tl["duration"] = t; (out / "timeline.json").write_text(json.dumps(tl, indent=1)); return tl
