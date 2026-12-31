"""Decides whether a trigger should start tonight's production, and which queue entry is next.

GitHub fires cron hours late and unpredictably, so the workflow has many triggers and this gate
lets exactly one through: the first at/after 23:00 Istanbul (UTC+3), once per night.
"""
import json, os, subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

TR = timezone(timedelta(hours=3)); START, END = 23, 7; MAX_TRIES = 2
tag = lambda q: f"worldlab-{q['episode']}-{q['cut']}"


def night_start(now):
    """23:00 of the current night, or None outside the production window."""
    n = now.astimezone(TR); s = n.replace(hour=START, minute=0, second=0, microsecond=0)
    return s if n.hour >= START else s - timedelta(days=1) if n.hour < END else None


def decide(queue, releases, failures, now, manual=False):
    """releases: {tag: created datetime}; failures: start times of failed runs of this workflow."""
    nxt = next((q for q in queue if tag(q) not in releases), None)
    if not nxt: return None, "queue is empty"
    if manual: return nxt, "started by hand"
    s = night_start(now)
    if s is None: return None, "before 23:00 Istanbul"
    if any(t >= s for t in releases.values()): return None, "tonight's episode is already done"
    if sum(t >= s for t in failures) >= MAX_TRIES: return None, "two failed attempts tonight"
    return nxt, "go"


def main():
    api = lambda p, q: [l.split("\t") for l in subprocess.run(["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/{p}", "--jq", q], check=True, capture_output=True, text=True).stdout.splitlines()]
    dt = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
    rel = {t: dt(c) for t, c in api("releases?per_page=100", ".[]|[.tag_name,.created_at]|@tsv") if t.startswith("worldlab-")}
    # draft releases report the commit date as created_at, so the build time is stored in the title
    for t, n in api("releases?per_page=100", ".[]|[.tag_name,.name]|@tsv"):
        if t in rel and "@" in n: rel[t] = dt(n.rsplit("@", 1)[1].strip())
    fail = [dt(r[0]) for r in api("actions/workflows/worldlab.yml/runs?status=failure&per_page=30", ".workflow_runs[]|[.run_started_at]|@tsv")]
    q, why = decide(json.loads((Path(__file__).parent / "queue.json").read_text()), rel, fail, datetime.now(timezone.utc), os.environ.get("GITHUB_EVENT_NAME") != "schedule")
    print(why, q)
    with open(os.environ["GITHUB_OUTPUT"], "a") as f: f.write(f"go={'true' if q else 'false'}\n" + (f"episode={q['episode']}\ncut={q['cut']}\ntag={tag(q)}\n" if q else ""))


if __name__ == "__main__": main()
