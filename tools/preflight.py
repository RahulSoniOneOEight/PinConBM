"""Fail fast before starting paid collection or analysis.

  python tools/preflight.py runs/<run> [--stage collection|analysis]

Uses OpenCode's read-only model catalog; it never submits a model request or
prints credentials. Run tools/setup_check.py separately for machine/login checks.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT_FILES = ("collector", "collector1", "collector2", "collector3", "collector4",
               "analyst", "checker")


def configured_models():
    config = json.loads((ROOT / "opencode.jsonc").read_text(encoding="utf-8"))
    out = {"main": config["model"]}
    for name in AGENT_FILES:
        text = (ROOT / ".opencode" / "agents" / f"{name}.md").read_text(encoding="utf-8")
        match = re.search(r"^model:\s*(\S+)", text, re.M)
        if not match:
            raise ValueError(f"{name}: model missing from agent file")
        out[name] = match.group(1)
    return out


def model_catalog():
    exe = shutil.which("opencode.cmd") or shutil.which("opencode.exe") or shutil.which("opencode")
    if not exe:
        raise RuntimeError("OpenCode CLI not found")
    proc = subprocess.run([exe, "api", "get", "/api/model"], cwd=ROOT,
                          capture_output=True, text=True, timeout=45)
    if proc.returncode:
        raise RuntimeError("OpenCode model catalog unavailable (check service/configuration)")
    result = json.loads(proc.stdout)
    return result["data"] if isinstance(result, dict) and "data" in result else result


def check_models(models, catalog):
    errors, warnings = [], []
    for role, ref in models.items():
        base, sep, variant = ref.partition("#")
        provider, slash, mid = base.partition("/")
        item = next((m for m in catalog if m.get("providerID") == provider
                     and m.get("id") == mid), None)
        if not slash or not item or not item.get("enabled", True) or item.get("status") not in (None, "active"):
            errors.append(f"{role}: model unavailable: {ref}")
            continue
        available = {v["id"] for v in item.get("variants", [])}
        if sep and variant not in available:
            errors.append(f"{role}: variant #{variant} unavailable; allowed: {', '.join(sorted(available))}")
        if role in ("main", "analyst", "checker") or role.startswith("collector"):
            if "image" not in item.get("capabilities", {}).get("input", []):
                errors.append(f"{role}: model cannot read images: {ref}")
        if not item.get("cost"):
            warnings.append(f"{role}: OpenCode has no price metadata for {base}; recorded cost may be zero")
    analyst = models.get("analyst", "").split("/", 1)[0]
    checker = models.get("checker", "").split("/", 1)[0]
    if analyst and checker and analyst == checker:
        errors.append("checker: must use a different model provider from analyst")
    return errors, sorted(set(warnings))


def check_products(run, competitors):
    errors, warnings = [], []
    entries = [("C0", competitors["brand"])] + [
        (f"C{i}", c) for i, c in enumerate(competitors["competitors"], 1)
    ]
    for label, entry in entries:
        ref = entry.get("product_image")
        if not ref:
            reason = (entry.get("product_image_reason") or "").strip()
            if not reason:
                errors.append(f"{label}: no product_image; save a usable pack photo before collection, "
                              "or record product_image_reason for a genuine exception")
            else:
                warnings.append(f"{label}: pack detection unavailable ({reason}); verify product match by other evidence")
            continue
        path = (run / ref).resolve()
        if not path.is_relative_to(run.resolve()) or not path.is_file():
            errors.append(f"{label}: product_image missing or outside run: {ref}")
            continue
        try:
            from PIL import Image
            with Image.open(path) as image:
                image.verify()
        except (ImportError, OSError, ValueError) as exc:
            errors.append(f"{label}: cannot read product_image {ref}: {exc}")
        if not ref.startswith("media/products/"):
            warnings.append(f"{label}: legacy product_image path {ref}; prefer media/products/")
    return errors, warnings


def preflight(run, stage="collection", catalog=None, acknowledge_unpriced=False):
    from validate import schema_errors
    errors, warnings = [], []
    for name in ("brief", "competitors"):
        path = run / f"{name}.json"
        if not path.is_file():
            return [f"{path} missing"], []
        data = json.loads(path.read_text(encoding="utf-8"))
        errors += [f"{name}: {e}" for e in schema_errors(data, name)]
        if name == "competitors":
            competitors = data
    if not competitors.get("approved_by_user"):
        errors.append("competitors.json still needs human approval")
    from stage_gates import brief_contract_issues, source_plan_issues
    gate_errors, gate_warnings = brief_contract_issues(run)
    errors += gate_errors
    warnings += gate_warnings
    gate_errors, gate_warnings = source_plan_issues(run)
    errors += gate_errors
    warnings += gate_warnings
    product_errors, product_warnings = check_products(run, competitors)
    errors += product_errors
    warnings += product_warnings
    if stage == "analysis":
        creatives = run / "creatives.json"
        if not creatives.is_file():
            errors.append("creatives.json missing; finish collection before analysis")
        else:
            from validate import schema_errors
            errors += [f"creatives: {e}" for e in schema_errors(
                json.loads(creatives.read_text(encoding="utf-8")), "creatives")]
    if catalog is None:
        try:
            catalog = model_catalog()
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired, RuntimeError) as exc:
            errors.append(f"model preflight failed: {exc}")
            catalog = []
    try:
        e, w = check_models(configured_models(), catalog)
        errors += e
        warnings += w
        if any("no price metadata" in notice for notice in w) and not acknowledge_unpriced:
            errors.append("unpriced model: inspect docs/MODEL_POLICY.md and the provider bill; "
                          "tell the user the estimate, then pass --acknowledge-unpriced")
    except (OSError, ValueError, KeyError) as exc:
        errors.append(f"model config failed: {exc}")
    if not (ROOT / "auth.json").is_file():
        warnings.append("auth.json missing; run setup_check.py and review source-coverage loss with the user")
    for label, _ in [("C0", competitors["brand"])] + [
        (f"C{i}", c) for i, c in enumerate(competitors["competitors"], 1)
    ]:
        if not (run / "media" / "logos" / f"{label}.png").is_file():
            warnings.append(f"{label}: logo not staged; acquire and visually check before final report")
    return errors, warnings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--stage", choices=("collection", "analysis"), default="collection")
    parser.add_argument("--acknowledge-unpriced", action="store_true",
                        default=os.environ.get("PINCON_ACKNOWLEDGE_UNPRICED") == "1",
                        help="Proceed after disclosing that OpenCode cannot price the checker")
    args = parser.parse_args()
    problems, notices = preflight(args.run, args.stage,
                                  acknowledge_unpriced=args.acknowledge_unpriced)
    for notice in notices:
        print("WARN", notice)
    for problem in problems:
        print("ERROR", problem)
    print("READY" if not problems else "BLOCKED")
    raise SystemExit(bool(problems))
