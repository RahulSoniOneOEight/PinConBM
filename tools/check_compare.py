"""Compare an analysis with the checker's independent reading (step 4, chain of verification).

  python tools/check_compare.py runs/<brand>-<date> <creative id>

For every parameter the checker answered, the two readings disagree when their options differ
(options joined by " + " are compared as sets) or one says visible and the other not. Writes the
list into checks/<id>.json -> "disagreements" (a resolution already given for the same pair is kept)
and prints the agreement rate. The analyst then resolves each one: "changed" or "kept: <why>".
"""
import hashlib, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from options import split_options
from validate import PARAMS


def options(f, pid):
    if not f.get("visible", True):
        return ("not visible",)
    opts = PARAMS.get(pid, {}).get("options") or []
    return tuple(sorted(split_options(f.get("option") or "", opts)))


def answers_digest(answers):
    payload = json.dumps(answers, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compare(run, cid):
    a = json.loads((run / "analysis" / f"{cid}.json").read_text(encoding="utf-8"))
    path = run / "checks" / f"{cid}.json"
    c = json.loads(path.read_text(encoding="utf-8"))
    before = {(d["parameter"], d["analyst_option"], d["checker_option"]): d["resolution"]
              for d in c.get("disagreements", [])}
    out = []
    for pid, answer in sorted(c["answers"].items()):
        mine = a["findings"].get(pid, {"visible": False})
        if options(mine, pid) != options(answer, pid):
            key = (pid, mine.get("option"), answer.get("option"))
            out.append({"parameter": pid, "analyst_option": key[1], "checker_option": key[2],
                        "resolution": before.get(key)})
    c["disagreements"] = out
    c["compared_answers_sha256"] = answers_digest(c["answers"])
    path.write_text(json.dumps(c, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    n = len(c["answers"])
    if not n:
        print(f"{cid}: checker answered no parameters")
        return
    open_ = sum(1 for d in out if not d["resolution"])
    print(f"{cid}: {n - len(out)} of {n} agree ({(n - len(out)) / n:.0%}); {len(out)} disagreements, {open_} unresolved")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__); sys.exit(1)
    compare(Path(sys.argv[1]), sys.argv[2])
