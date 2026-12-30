"""The promotion gate (ml/eval/promote.py): when a retrained model may replace production."""

import json
import os
import sys

import pytest

EVAL_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eval")
sys.path.insert(0, EVAL_DIR)

from promote import compare, decide, load_rule, main, sign_off  # noqa: E402

RULE = {
    "test_sets": ["dentex_locked50", "clinic_locked"],
    "max_map50_drop": 0.0,
    "max_class_ap50_drop": 0.03,
    "requires_dentist_signoff": True,
}


def results(map50, caries, deep=0.5, lesions=182):
    acc = {"rate": 0.8}
    return {
        "dataset": {"images_scored": 50, "gt_lesions": lesions},
        "mAP50": map50,
        "ap_per_class": {
            "Caries": {"AP50": caries},
            "Deep Caries": {"AP50": deep},
            "Impacted": {"AP50": None},  # no impacted teeth in this set
        },
        "label_accuracy": {"tooth": acc, "joint": acc},
        "detection_micro": {"recall": 0.7},
    }


def test_the_configured_rule_is_the_one_agreed():
    assert load_rule() == RULE


def test_equal_or_better_passes_and_a_small_class_dip_is_allowed():
    s = compare(results(0.60, 0.47), results(0.60, 0.445), RULE)
    assert s["passed"]
    assert [c["check"] for c in s["checks"]] == ["mAP@0.5", "AP@0.5 Caries", "AP@0.5 Deep Caries"]


def test_any_map_drop_or_a_class_losing_more_than_three_points_fails():
    assert not compare(results(0.60, 0.47), results(0.599, 0.47), RULE)["passed"]
    assert not compare(results(0.60, 0.47), results(0.65, 0.43), RULE)["passed"]


def test_both_models_must_be_scored_on_the_same_set():
    with pytest.raises(ValueError, match="not the same test set"):
        compare(results(0.6, 0.4), results(0.6, 0.4, lesions=180), RULE)


def test_every_test_set_counts_and_can_only_be_skipped_with_a_reason():
    good = compare(results(0.6, 0.4), results(0.62, 0.41), RULE)
    bad = compare(results(0.6, 0.4), results(0.58, 0.41), RULE)
    with pytest.raises(ValueError, match="clinic_locked"):
        decide(RULE, {"dentex_locked50": good})
    assert decide(RULE, {"dentex_locked50": good}, {"clinic_locked": "none yet"})["decision"] == (
        "awaiting_signoff"
    )
    assert decide(RULE, {"dentex_locked50": good, "clinic_locked": bad})["decision"] == "rejected"
    with pytest.raises(ValueError, match="nothing to decide"):
        decide(RULE, {}, {"dentex_locked50": "x", "clinic_locked": "y"})


def test_cli_writes_a_record_that_only_a_passing_model_can_have_signed(tmp_path):
    inc, cand = tmp_path / "inc.json", tmp_path / "cand.json"
    inc.write_text(json.dumps(results(0.60, 0.47)))
    cand.write_text(json.dumps(results(0.62, 0.48)))
    record = tmp_path / "promotion.json"
    argv = [
        "--incumbent",
        "v3",
        "--candidate",
        "v5",
        "--set",
        "dentex_locked50",
        str(inc),
        str(cand),
    ]
    assert main([*argv, "--record", str(record)]) == 2  # clinic set neither scored nor skipped
    assert not record.exists()
    skip = ["--skip", "clinic_locked", "--reason", "no clinic data yet"]
    assert main([*argv, *skip, "--record", str(record)]) == 0
    assert json.loads(record.read_text())["skipped"] == {"clinic_locked": "no clinic data yet"}
    assert sign_off(record, "Dr Example")["decision"] == "approved"
    with pytest.raises(ValueError, match="approved"):
        sign_off(record, "Dr Example")

    cand.write_text(json.dumps(results(0.55, 0.48)))
    assert main([*argv, *skip, "--record", str(record)]) == 1
    with pytest.raises(ValueError, match="rejected"):
        sign_off(record, "Dr Example")
