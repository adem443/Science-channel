"""Grade, HUD, captions, transitions, mastering -> final mp4 + srt. Everything keyed to the voice timeline."""
import argparse, importlib.util, json, subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[2]
_f = {}


def font(size, wght=600, wdth=100):
    k = (int(size), wght, wdth)
    if k not in _f: f = ImageFont.truetype(str(ROOT / "assets/fonts/Archivo.ttf"), k[0]); f.set_variation_by_axes([wght, wdth]); _f[k] = f
    return _f[k]


def grade(a, t, seed):
    """a: float32 0..1. Soft bloom, gentle split-tone, vignette, fine grain."""
    h, w = a.shape[:2]; s = a[::4, ::4]; hi = np.clip(s - .72, 0, 1) * 1.6; g = ndi.gaussian_filter(hi, (h / 160, h / 160, 0)) + .6 * ndi.gaussian_filter(hi, (h / 50, h / 50, 0))
    g = np.asarray(Image.fromarray((g.clip(0, 1) * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32) / 255; a = 1 - (1 - a) * (1 - .55 * g)
    l = a @ np.array([.2126, .7152, .0722], np.float32); l = l[..., None]; a = l + (a - l) * 1.10; a = a + (1 - l) ** 3 * np.array([-.012, .0, .016], np.float32) + l ** 2 * np.array([.018, .006, -.014], np.float32)
    a = a + .10 * (a - .5) * (1 - np.abs(2 * a - 1)); y, x = np.ogrid[-1:1:h * 1j, -1:1:w * 1j]; a = a * (1 - .20 * np.clip(x * x * .75 + y * y * .65 - .25, 0, 1))[..., None]
    n = np.random.default_rng(seed).normal(0, .006, (h // 2 + 1, w // 2 + 1)).astype(np.float32); return a + n.repeat(2, 0).repeat(2, 1)[:h, :w, None]


def shadow_text(im, xy, s, f, fill, anchor="ls", blur=0, alpha=1.0):
    d = ImageDraw.Draw(im); u = im.size[1] / 1080
    for o, a in ((3, 90), (1.5, 130)): d.text((xy[0], xy[1] + o * u), s, font=f, fill=(0, 0, 0, int(a * alpha)), anchor=anchor)
    d.text(xy, s, font=f, fill=fill[:3] + (int(fill[3] * alpha),), anchor=anchor)


def chunks(line, mx=26):
    out, cur = [], []
    for w in line["words"]:
        if cur and len(" ".join(x[0] for x in cur)) + len(w[0]) + 1 > mx: out.append(cur); cur = []
        cur.append(w)
    if len(cur) == 1 and out: cur = [out[-1].pop()] + cur
    return out + [cur]


def captions(im, t, tl, accent):
    W, H = im.size; u = H / 1080
    for l in tl["lines"]:
        if not (l["start"] - .06 <= t < l["end"] + .16): continue
        cs = chunks(l); c = next((c for i, c in enumerate(cs) if i == len(cs) - 1 or t < cs[i + 1][0][1] - .04), cs[-1]); f = font(54 * u, 750, 100); sp = f.getlength(" "); ws = [f.getlength(w[0]) for w in c]
        x = W / 2 - (sum(ws) + sp * (len(c) - 1)) / 2; a = float(np.clip((t - c[0][1] + .06) / .10, 0, 1)); y = H * .885 + (1 - a) * 10 * u
        tw = int(sum(ws) + sp * (len(c) - 1)); bx = (int(x - 60 * u), int(y - 95 * u), int(x + tw + 60 * u), int(y + 60 * u)); g = Image.new("L", (bx[2] - bx[0], bx[3] - bx[1])); ImageDraw.Draw(g).text((60 * u, 95 * u), " ".join(w[0] for w in c), font=f, fill=255, anchor="ls", stroke_width=int(9 * u))
        g = g.filter(ImageFilter.GaussianBlur(13 * u)).point(lambda v: min(int(v * .80 * a), 205)); im.paste(Image.new("RGBA", g.size, (0, 0, 0, 255)), bx[:2], g)          # soft shadow keeps words readable over fire and foam
        for w, wd in zip(c, ws):
            on = w[1] - .03 <= t; shadow_text(im, (x, y), w[0], f, (accent if on and t < w[2] else (255, 255, 255)) + (255 if on else 150,), alpha=a); x += wd + sp


def hud(im, sh, u, st, spec, alpha, accent):
    """Year is the hero; population, villages and forest are the three numbers the story turns on."""
    W, H = im.size; k = H / 1080; y0, y1 = spec["years"]; yr = y0 + (y1 - y0) * float(np.clip((u - spec.get("t0", .1)) / max(sh - spec.get("t0", .1) - spec.get("t1", .6), .1), 0, 1)); i = min(int(yr), len(st) - 1); s = st[i]
    x, y = 84 * k, 84 * k; d = ImageDraw.Draw(im); white = (255, 255, 255, 255); dim = (255, 255, 255, 205)
    shadow_text(im, (x, y + 14 * k), "YEAR", font(24 * k, 600, 110), dim, "ls", alpha=alpha); shadow_text(im, (x - 4 * k, y + 100 * k), f"{i:,}" if spec.get("comma", 0) else str(i), font(98 * k, 800, 88), white, "ls", alpha=alpha)
    cx = x; yy = y + 148 * k
    for lab, val in (("people", f"{s['pop']:,}"), ("villages" if s["settlements"] != 1 else "village", str(s["settlements"]))):
        f1, f2 = font(32 * k, 750, 96), font(27 * k, 480, 100); shadow_text(im, (cx, yy), val, f1, white, "ls", alpha=alpha); cx += f1.getlength(val) + 9 * k; shadow_text(im, (cx, yy), lab, f2, dim, "ls", alpha=alpha); cx += f2.getlength(lab) + 28 * k
    yy += 46 * k; w = 330 * k; fr = s["forest"]; f2 = font(27 * k, 480, 100); hot = tuple(int(a + (b - a) * np.clip((.8 - fr) / .5, 0, 1)) for a, b in zip((142, 196, 92), (240, 128, 48)))
    d.rounded_rectangle((x, yy - 14 * k, x + w, yy - 4 * k), 5 * k, fill=(0, 0, 0, int(105 * alpha))); d.rounded_rectangle((x, yy - 14 * k, x + max(w * fr, 10 * k), yy - 4 * k), 5 * k, fill=hot + (int(255 * alpha),)); shadow_text(im, (x + w + 16 * k, yy), f"{fr * 100:.0f}% forest", f2, dim, "ls", alpha=alpha)


def _frame(job):
    n, cfg = job; C, tl, st, src, (W, H), step = cfg; fps = 30; t = n / fps; sh = next(s for s in tl["shots"][::-1] if t >= s["start"] - 1e-6); u = t - sh["start"]; i = tl["shots"].index(sh); L = sh["end"] - sh["start"]
    def load(s, k):
        k = max(0, k); p = Path(src) / s["id"] / f"{k // step * step:05d}.png"; im = Image.open(p).convert("RGB")
        if im.size != (W, H): im = im.resize((W, H), Image.LANCZOS)
        return np.asarray(im, np.float32) / 255
    k = n - round(sh["start"] * fps); a = load(sh, k); D = 10
    if i and k < D and C["transitions"].get(sh["id"]) == "dissolve": p = tl["shots"][i - 1]; e = (k + 1) / (D + 1); e = e * e * (3 - 2 * e); a = a * e + load(p, round((p["end"] - p["start"]) * fps) + k) * (1 - e)
    a = grade(a, t, n)
    if C["transitions"].get(sh["id"]) == "flash" and u < .22: a = a + (1 - u / .22) ** 2 * np.array([.55, .30, .12], np.float32)
    end = tl["duration"]; a = a * np.clip((end - t) / .45, 0, 1) if t > end - .45 else a; a = a * min(1, (n + 2) / 6)
    im = Image.fromarray((a.clip(0, 1) * 255).astype(np.uint8)).convert("RGBA"); ov = Image.new("RGBA", (W, H)); ac = tuple(C["accent"]); sp = C["hud"].get(sh["id"])
    if sp: hud(ov, L, u, st, sp, float(np.clip(u / .35, 0, 1) if sp.get("in", 1) else 1), ac)
    for o in C["cards"]:
        if o["shot"] == sh["id"] and o["from"] <= u < o.get("to", 99):
            f = font(o["size"] * H / 1080, o.get("w", 600), o.get("wd", 100)); shadow_text(ov, (W * o["x"], H * o["y"]), o["text"], f, tuple(o.get("color", (255, 255, 255))) + (255,), o.get("anchor", "ls"), alpha=float(np.clip((u - o["from"]) / .3, 0, 1) * np.clip((o.get("to", 99) - u) / .3, 0, 1)))
    captions(ov, t, tl, ac); return np.asarray(Image.alpha_composite(im, ov).convert("RGB")).tobytes()


def srt(tl, p):
    ts = lambda s: f"{int(s // 3600):02d}:{int(s // 60 % 60):02d}:{int(s % 60):02d},{int(round(s % 1 * 1000)) % 1000:03d}"
    p.write_text("\n".join(f"{i + 1}\n{ts(l['start'])} --> {ts(l['end'] + .15)}\n{l['text']}\n" for i, l in enumerate(tl["lines"])))


def loudnorm(src, dst, I=-14, TP=-1.2):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", src, "-af", f"loudnorm=I={I}:TP={TP}:LRA=9:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr; m = json.loads(r[r.rindex("{"):r.rindex("}") + 1])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-af", f"loudnorm=I={I}:TP={TP}:LRA=9:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,aresample=48000", dst], check=True)


def main():
    a = argparse.ArgumentParser(); a.add_argument("episode"); a.add_argument("cut"); a.add_argument("--tag", default="frames"); a.add_argument("--step", type=int, default=1); a.add_argument("--h", type=int, default=1080); a.add_argument("--out"); a.add_argument("--stills"); a.add_argument("--workers", type=int, default=4); a = a.parse_args()
    run = ROOT / "runs" / a.episode; C = json.loads((ROOT / "experiments" / a.episode / f"{a.cut}.json").read_text())["edit"]; tl = json.loads((run / "audio/timeline.json").read_text()); st = json.loads((run / "sim/stats.json").read_text()); N = round(tl["duration"] * 30); W, H = a.h * 16 // 9, a.h
    cfg = (C, tl, st, str(run / a.tag), (W, H), a.step)
    if a.stills:
        for x in a.stills.split(","): Image.frombytes("RGB", (W, H), _frame((round(float(x) * 30), cfg))).save(f"{a.out}_{x}.png")
        return
    out = Path(a.out) if a.out else run / f"{a.episode}_{a.cut}.mp4"; loudnorm(str(run / "audio/mix_raw.wav"), str(run / "audio/master.wav")); srt(tl, out.with_suffix(".srt"))
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "30", "-i", "-", "-i", str(run / "audio/master.wav"), "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "slow" if a.step == 1 else "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "320k", "-shortest", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    with ProcessPoolExecutor(a.workers) as ex:
        for b in ex.map(_frame, ((n, cfg) for n in range(N)), chunksize=4): ff.stdin.write(b)
    ff.stdin.close(); assert ff.wait() == 0; print(out)


if __name__ == "__main__":
    main()
