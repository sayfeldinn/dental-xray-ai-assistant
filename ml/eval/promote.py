"""Decide whether a retrained model may replace the one in production.

The rule lives in ``ml/pipeline/pipeline_config.json`` (``evaluation.promotion``).
On **every** locked test set the candidate must not lose mAP@0.5, and no disease
class may lose more than ``max_class_ap50_drop`` AP@0.5. A model that passes is
only *awaiting sign-off*: a dentist looks at its predictions and signs the record
before the weights are swapped (``docs/ML_MODEL_SWITCH_GUIDE.md``).

Each test set is given as two ``evaluation_results.json`` files written by
``evaluate.py`` on the same images, one for the incumbent and one for the
candidate (run with ``DENTEX_MODEL_DIR=<candidate weights>``)::

    python ml/eval/promote.py --incumbent v3 --candidate v5 \\
        --set dentex_locked50 ml/eval/evaluation_results_v3.json runs/v5/locked50.json \\
        --set clinic_locked runs/v3/clinic.json runs/v5/clinic.json \\
        --record ml/eval/promotion_v5.json

    # then, after a dentist has reviewed the candidate's predictions:
    python ml/eval/promote.py --sign-off ml/eval/promotion_v5.json --dentist "Dr ..."

A configured test set can only be left out with ``--skip NAME --reason "..."``,
which is written into the record. Exit code: 0 passed, 1 rejected, 2 bad input.
"""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = HERE.parent / "pipeline" / "pipeline_config.json"
FEW_LESIONS = 50  # below this a test set says little; the record warns


def load_rule(path=CONFIG):
    return json.loads(Path(path).read_text())["evaluation"]["promotion"]


def compare(incumbent, candidate, rule):
    """One test set: the checks, each with its numbers, and whether all passed."""
    inc_data, cand_data = incumbent["dataset"], candidate["dataset"]
    for key in ("images_scored", "gt_lesions"):
        if inc_data[key] != cand_data[key]:
            raise ValueError(
                f"not the same test set: {key} {inc_data[key]} vs {cand_data[key]} "
                "(score both models on the same images, with no failed images)"
            )
    checks = [
        {
            "check": "mAP@0.5",
            "incumbent": incumbent["mAP50"],
            "candidate": candidate["mAP50"],
            "allowed_drop": rule["max_map50_drop"],
        }
    ]
    for name, ap in incumbent["ap_per_class"].items():
        inc_ap, cand_ap = ap["AP50"], candidate["ap_per_class"][name]["AP50"]
        if inc_ap is None:  # no lesions of this class in the set
            continue
        checks.append(
            {
                "check": f"AP@0.5 {name}",
                "incumbent": inc_ap,
                "candidate": cand_ap or 0.0,
                "allowed_drop": rule["max_class_ap50_drop"],
            }
        )
    for c in checks:
        c["delta"] = c["candidate"] - c["incumbent"]
        c["passed"] = c["delta"] >= -c["allowed_drop"] - 1e-9
    info = {
        key: (incumbent["label_accuracy"][key]["rate"], candidate["label_accuracy"][key]["rate"])
        for key in ("tooth", "joint")
    }
    info["recall"] = (
        incumbent["detection_micro"]["recall"],
        candidate["detection_micro"]["recall"],
    )
    return {
        "images": inc_data["images_scored"],
        "lesions": inc_data["gt_lesions"],
        "few_lesions": inc_data["gt_lesions"] < FEW_LESIONS,
        "checks": checks,
        "for_information": info,
        "passed": all(c["passed"] for c in checks),
    }


def decide(rule, sets, skipped=None):
    """The decision over all test sets. Every configured set must be scored or explicitly skipped."""
    skipped = skipped or {}
    missing = [n for n in rule["test_sets"] if n not in sets and n not in skipped]
    if missing:
        raise ValueError(
            f"no results for {', '.join(missing)}: score it or --skip it with a reason"
        )
    unknown = [n for n in (*sets, *skipped) if n not in rule["test_sets"]]
    if unknown:
        raise ValueError(f"unknown test set {', '.join(unknown)}; configured: {rule['test_sets']}")
    if not sets:
        raise ValueError("every test set was skipped: nothing to decide on")
    passed = all(s["passed"] for s in sets.values())
    return {
        "rule": rule,
        "sets": sets,
        "skipped": skipped,
        "decision": "awaiting_signoff" if passed else "rejected",
    }


def render(record):
    lines = [f"## {record['candidate']} vs {record['incumbent']}: **{record['decision']}**", ""]
    for name, s in record["sets"].items():
        warn = " (few lesions: a noisy test)" if s["few_lesions"] else ""
        lines += [
            f"### {name}: {s['images']} images, {s['lesions']} lesions{warn}",
            "",
            "| check | incumbent | candidate | delta | allowed drop | |",
            "|---|---:|---:|---:|---:|---|",
        ]
        for c in s["checks"]:
            lines.append(
                f"| {c['check']} | {c['incumbent']:.1%} | {c['candidate']:.1%} | "
                f"{c['delta']:+.1%} | {c['allowed_drop']:.1%} | {'pass' if c['passed'] else 'FAIL'} |"
            )
        info = ", ".join(f"{k} {a:.1%} → {b:.1%}" for k, (a, b) in s["for_information"].items())
        lines += ["", f"Not gating: {info}.", ""]
    for name, reason in record["skipped"].items():
        lines.append(f"Skipped {name}: {reason}")
    return "\n".join(lines)


def sign_off(path, dentist):
    record = json.loads(Path(path).read_text())
    if record["decision"] != "awaiting_signoff":
        raise ValueError(f"cannot sign off a record whose decision is {record['decision']}")
    record.update(
        decision="approved",
        signed_off_by=dentist,
        signed_off_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )
    Path(path).write_text(json.dumps(record, indent=2) + "\n")
    return record


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--incumbent", help="Name of the production model, e.g. v3")
    ap.add_argument("--candidate", help="Name of the retrained model, e.g. v5")
    ap.add_argument(
        "--set",
        nargs=3,
        action="append",
        default=[],
        metavar=("NAME", "INCUMBENT_JSON", "CANDIDATE_JSON"),
    )
    ap.add_argument("--skip", action="append", default=[], metavar="NAME")
    ap.add_argument("--reason", action="append", default=[], help="One per --skip")
    ap.add_argument("--record", type=Path, help="Write the decision record here")
    ap.add_argument("--config", type=Path, default=CONFIG)
    ap.add_argument("--sign-off", type=Path, metavar="RECORD")
    ap.add_argument("--dentist", help="Who reviewed the candidate (with --sign-off)")
    args = ap.parse_args(argv)

    try:
        if args.sign_off:
            if not args.dentist:
                raise ValueError("--sign-off needs --dentist")
            record = sign_off(args.sign_off, args.dentist)
            print(f"{record['candidate']} approved by {args.dentist}. Swap the weights next.")
            return 0
        if not (args.incumbent and args.candidate):
            raise ValueError("--incumbent and --candidate are required")
        if len(args.reason) != len(args.skip):
            raise ValueError("give exactly one --reason per --skip")
        rule = load_rule(args.config)
        sets = {
            name: compare(json.loads(Path(i).read_text()), json.loads(Path(c).read_text()), rule)
            for name, i, c in args.set
        }
        record = {
            "incumbent": args.incumbent,
            "candidate": args.candidate,
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            **decide(rule, sets, dict(zip(args.skip, args.reason, strict=True))),
            "signed_off_by": None,
        }
    except (ValueError, KeyError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(render(record))
    if args.record:
        args.record.write_text(json.dumps(record, indent=2) + "\n")
        print(f"\nRecord: {args.record}")
    return 0 if record["decision"] == "awaiting_signoff" else 1


if __name__ == "__main__":
    sys.exit(main())
