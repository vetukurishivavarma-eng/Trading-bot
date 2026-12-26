"""Check the 28 Dec 2026-8 Feb 2027 run from outside. Reads GitHub only; changes nothing.

  git fetch origin && python research/verify_live.py

For every weekday: did a scheduled run start, did it use the frozen code, was the day published, and do its numbers add up?
Exit code 1 means that something needs a look.
"""
import json
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FROZEN = "8003c56"                      # trading code of the experiment; the commit before it traded identically
PATHS = ["lab", ".github/workflows/paper-trading.yml", "requirements.txt"]
FIRST, LAST = date(2026, 12, 28), date(2027, 2, 8)
RUNS = "https://api.github.com/repos/vetukurishivavarma-eng/Trading-bot/actions/workflows/paper-trading.yml/runs?event=schedule&per_page=100"
IST = timezone(timedelta(hours=5, minutes=30))


def adds_up(book):
    """Net result = closed trades + open positions at their last price (their entry fee is not published, so allow INR 3 for it)."""
    closed = sum(t["net"] for t in book["trades"])
    open_ = sum(p["qty"] * (p["bid"] - p["avg"]) for p in book["still_open"])
    return abs(book["net"] - closed - open_) <= 0.02 * (len(book["trades"]) + 1) + 3 * len(book["still_open"])


def check(runs, days, missed, unchanged, today):
    """runs: {day: (conclusion, commit)}, days: {day: published result}. -> [(day, [notes], ok)]"""
    out, d = [], FIRST
    while d <= min(LAST, today):
        k = d.isoformat()
        if d.weekday() < 5 and (d < today or k in days):
            bad, info = [], []
            if k not in runs:
                bad.append("no scheduled run started")
            else:
                conclusion, sha = runs[k]
                if conclusion != "success":
                    bad.append(f"run ended as {conclusion}")
                if not unchanged(sha):
                    bad.append(f"NOT the frozen code: {sha[:7]}")
            if k in days:
                for name in ("rules", "ai"):
                    if b := days[k][name]:
                        info.append(f"{name} {b['net']:+.2f} ({len(b['trades'])} trades)")
                        if not adds_up(b):
                            bad.append(f"{name}: trades do not add up to the result")
                        if b["still_open"]:
                            bad.append(f"{name}: position left open")
                    else:
                        bad.append(f"{name} did not run")
                ai = days[k]["health"]["ai"]
                if fails := sum(ai[x] for x in ("quota_errors", "timeouts", "invalid", "errors")):
                    info.append(f"{fails} of {ai['calls']} AI calls failed")
            else:
                bad.append(f"not published: {missed.get(k, 'no trace')}")
            out.append((k, bad + info, not bad))
        d += timedelta(1)
    return out


def git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, encoding="utf-8")


def main():
    with urllib.request.urlopen(RUNS, timeout=30) as r:
        runs = {datetime.fromisoformat(x["created_at"].replace("Z", "+00:00")).astimezone(IST).date().isoformat(): (x["conclusion"], x["head_sha"])
                for x in reversed(json.load(r)["workflow_runs"])}

    def saved(name, empty):
        r = git("show", f"origin/results:{name}")
        return json.loads(r.stdout) if r.returncode == 0 else empty
    rows = check(runs, {d["day"]: d for d in saved("days.json", [])}, saved("missed.json", {}),
                 lambda sha: git("diff", "--quiet", FROZEN, sha, "--", *PATHS).returncode == 0, datetime.now(IST).date())
    for day, notes, ok in rows:
        print("ok  " if ok else "LOOK", day, "; ".join(notes))
    if not rows:
        print("no finished trading day yet")
    frozen = git("diff", "--quiet", FROZEN, "origin/main", "--", *PATHS).returncode == 0
    print("main still has the frozen trading code" if frozen else "LOOK main no longer has the frozen trading code")
    return 0 if frozen and all(ok for *_, ok in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
