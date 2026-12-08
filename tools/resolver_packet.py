"""Print only unresolved disagreements and their evidence for a resolver.

  python tools/resolver_packet.py runs/<run> C1-1

The checker must never receive this packet: it contains the analyst's answers.
The resolver can open raw frames/audio when the compact evidence is insufficient.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def guide_for(pid, guide):
    match = re.search(r"^\*\*" + re.escape(pid) + r"\b.*$", guide, re.M)
    if not match:
        return ""
    end = re.search(r"^(?:\*\*[BS]\d{2}\b|## )", guide[match.end():], re.M)
    return guide[match.start():match.end() + end.start() if end else len(guide)].strip()


def packet(run, cid):
    analysis = json.loads((run / "analysis" / f"{cid}.json").read_text(encoding="utf-8"))
    check = json.loads((run / "checks" / f"{cid}.json").read_text(encoding="utf-8"))
    guide = (ROOT / "knowledge" / "option_guide.md").read_text(encoding="utf-8")
    items = []
    for d in check.get("disagreements", []):
        if d.get("resolution"):
            continue
        pid = d["parameter"]
        a = analysis["findings"][pid]
        b = check["answers"][pid]
        items.append({"parameter": pid, "analyst_option": d["analyst_option"],
                      "analyst_finding": a["finding"], "analyst_evidence": a["evidence"],
                      "checker_option": d["checker_option"], "checker_evidence": b["evidence"],
                      "rule": guide_for(pid, guide)})
    return {"creative_id": cid, "unresolved": items}


if __name__ == "__main__":
    if len(sys.argv) != 3 or not re.fullmatch(r"C\d+-\d+", sys.argv[2]):
        print(__doc__, file=sys.stderr)
        raise SystemExit(2)
    print(json.dumps(packet(Path(sys.argv[1]), sys.argv[2]), ensure_ascii=False, indent=2))
