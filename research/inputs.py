"""Only files with a recorded right to be used get in. Fields are described in INPUTS.md.

  python research/inputs.py --example DIR    write a complete made-up input folder (always the same bytes)
  python research/inputs.py --hash DIR       print the sha256 of every file, to paste into manifest.json
"""
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KINDS = {"bars": "bars.csv", "news": "news.jsonl", "context": "context.csv"}
PERMITS = {"collection", "storage", "simulation"}     # simulation is separate: NSE names virtual trading as a use of its own
DELIVERY = {"recorded-live", "historical", "synthetic"}
# Everything that can change a number in a result. Editing one of these files breaks the registration on purpose.
CODE = ["lab/core.py", "lab/sim.py", "lab/replay.py", "research/candles.py", "research/context.py", "research/inputs.py", "research/paper.py"]


class InputError(ValueError):
    pass


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def manifest(folder):
    """-> dict(paths, synthetic, live, calendar, sources). Refuses anything unlisted, changed, or without a stated permission."""
    folder = Path(folder)
    try:
        j = json.loads((folder / "manifest.json").read_text("utf-8"))
        sources, calendar = j["sources"], j.get("calendar")
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise InputError(f"no usable manifest.json in {folder}: {type(e).__name__} {e}") from e
    bad, paths = [], {}
    for s in sources:
        kind, name = s.get("kind"), KINDS.get(s.get("kind"))
        if not name or kind in paths:
            bad.append(f"{kind!r}: unknown or repeated kind")
            continue
        paths[kind] = folder / name
        if not paths[kind].is_file() or sha(paths[kind]) != s.get("sha256"):
            bad.append(f"{name}: missing, or not the file that was approved (sha256 differs)")
        if s.get("delivery") not in DELIVERY:
            bad.append(f"{name}: delivery must be one of {sorted(DELIVERY)}")
        if s.get("delivery") == "synthetic":
            continue
        bad += [f"{name}: {k} is empty" for k in ("provider", "terms", "permission", "obtained") if not str(s.get(k) or "").strip()]
        if lacking := PERMITS - set(s.get("permits") or ()):
            bad.append(f"{name}: permission does not cover {sorted(lacking)}")
        if kind != "news" and not str(s.get("exchange_permission") or "").strip():
            bad.append(f"{name}: exchange_permission is empty (who at the exchange or licensed vendor allows simulated trading?)")
    kinds = {s.get("delivery") == "synthetic" for s in sources}
    if "bars" not in paths:
        bad.append("bars are required")
    if len(kinds) > 1:
        bad.append("made-up and real files cannot be mixed")
    if extra := {p.name for p in folder.iterdir()} - {"manifest.json"} - {p.name for p in paths.values()}:
        bad.append(f"files not in the manifest: {sorted(extra)}")
    if bad:
        raise InputError("inputs refused: " + "; ".join(bad))
    return dict(paths=paths, synthetic=kinds == {True}, live=all(s["delivery"] == "recorded-live" for s in sources),
                calendar=sorted(calendar) if calendar else None, sources=sources)


def code_hash():
    return hashlib.sha256(b"".join((ROOT / p).read_bytes().replace(b"\r\n", b"\n") for p in CODE)).hexdigest()[:16]


def commit():
    """The commit that last changed the code, plus '+edited' when the files on disk differ from it."""
    def git(*a):
        return subprocess.run(["git", "-C", str(ROOT), *a, "--", *CODE], capture_output=True, text=True).stdout.strip()
    try:
        head = git("log", "-1", "--format=%H")
        return head[:12] + ("+edited" if git("status", "--porcelain") else "") if head else "unknown"
    except OSError:
        return "unknown"


def example(folder, days=25, seed=3):
    import candles as c
    from lab.core import iso
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    bars, news, ctx = c.synthetic(False, days, seed)

    def table(name, head, rows):
        with open(folder / name, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(head.split(","))
            w.writerows(rows)
    table("bars.csv", "symbol,start,open,high,low,close,volume,received,bid,ask", (
        [s, iso(b.start), b.open, b.high, b.low, b.close, b.volume, iso(b.seen), b.close * .9998, b.close * 1.0002] for s, bs in bars.items() for b in bs))
    table("context.csv", "series,asof,received,value,contract", ([s, iso(r.asof), iso(r.received), r.value, r.contract] for s, rs in ctx.items() for r in rs))
    (folder / "news.jsonl").write_bytes("".join(json.dumps(dict(id=n.id, source=n.source, publisher="", headline=n.headline, published=iso(n.published),
                                                               received=iso(n.received))) + "\n" for n in news).encode())
    (folder / "manifest.json").write_text(json.dumps(dict(
        calendar=sorted({iso(b.start)[:10] for b in next(iter(bars.values()))}),
        sources=[dict(kind=k, delivery="synthetic", sha256=sha(folder / f)) for k, f in KINDS.items()]), indent=1), "utf-8")


if __name__ == "__main__":
    sys.path[:0] = [str(ROOT), str(ROOT / "research")]
    if len(sys.argv) == 3 and sys.argv[1] == "--example":
        example(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == "--hash":
        for f in KINDS.values():
            if (Path(sys.argv[2]) / f).is_file():
                print(f, sha(Path(sys.argv[2]) / f))
    else:
        raise SystemExit(__doc__)
