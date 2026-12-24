"""Unit tests for the shared detection metrics (ml/eval/metrics.py).

Pure-Python and dependency-free, so they run in CI without torch/ultralytics.
"""

import os
import sys

import pytest

EVAL_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eval")
sys.path.insert(0, EVAL_DIR)

from metrics import (  # noqa: E402
    average_precision,
    fmt_pct,
    greedy_match,
    iou,
    macro_mean,
    prf,
    score_match,
    wilson_ci,
)


def test_iou_identical_boxes():
    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == pytest.approx(1.0)


def test_iou_disjoint_boxes():
    assert iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0


def test_iou_half_overlap():
    # Two 10x10 boxes overlapping in a 5x10 strip: inter=50, union=150.
    assert iou((0, 0, 10, 10), (5, 0, 15, 10)) == pytest.approx(50 / 150)


def test_greedy_match_is_one_to_one_and_iou_ordered():
    gt = [(0, 0, 10, 10), (100, 100, 110, 110)]
    pred = [(100, 100, 110, 110), (1, 0, 11, 10)]  # best match for gt0 is pred1
    matches = greedy_match(gt, pred, 0.5)
    assert sorted(matches) == [(0, 1), (1, 0)]


def test_greedy_match_respects_threshold():
    assert greedy_match([(0, 0, 10, 10)], [(50, 50, 60, 60)], 0.5) == []


def test_wilson_ci_bounds_and_center():
    p, lo, hi = wilson_ci(7, 10)
    assert p == pytest.approx(0.7)
    assert lo < p < hi
    assert lo >= 0.0 and hi <= 1.0


def test_wilson_ci_empty():
    assert wilson_ci(0, 0) == (None, None, None)


def test_average_precision_perfect_ranking():
    # Two positives ranked above two negatives, every lesion found -> AP 1.0.
    flags = [(0.9, True), (0.8, True), (0.2, False), (0.1, False)]
    assert average_precision(flags, n_gt=2) == pytest.approx(1.0)


def test_average_precision_counts_missed_lesions():
    # Same detections, but 4 lesions exist: recall stops at 0.5, so AP is 0.5.
    flags = [(0.9, True), (0.8, True), (0.2, False), (0.1, False)]
    assert average_precision(flags, n_gt=4) == pytest.approx(0.5)


def test_average_precision_uses_the_precision_envelope():
    # TP, FP, TP over 2 lesions: P/R points (1, .5), (.5, .5), (.667, 1).
    # Envelope: 1.0 up to recall .5, then .667 -> AP = .5 * 1 + .5 * 2/3.
    flags = [(0.9, True), (0.8, False), (0.7, True)]
    assert average_precision(flags, n_gt=2) == pytest.approx(0.5 + 0.5 * 2 / 3)


def test_average_precision_order_is_by_confidence_not_input():
    flags = [(0.1, False), (0.9, True)]
    assert average_precision(flags, n_gt=1) == pytest.approx(1.0)


def test_average_precision_no_detections_is_zero_no_lesions_is_none():
    assert average_precision([], n_gt=3) == 0.0
    assert average_precision([(0.9, False)], n_gt=0) is None
    assert average_precision([(0.9, False)], n_gt=1) == 0.0


def test_score_match_lets_the_confident_box_claim_the_lesion():
    gt = [(0, 0, 10, 10)]
    # The better-overlapping box is less confident: AP matching gives the lesion
    # to the confident one and makes the other a duplicate (false positive).
    pred = [(0, 0, 10, 11), (1, 0, 11, 10)]
    assert score_match(gt, pred, [0.3, 0.9], 0.5) == [(0, 1)]
    assert greedy_match(gt, pred, 0.5) == [(0, 0)]


def test_score_match_takes_the_best_free_lesion():
    gt = [(0, 0, 10, 10), (2, 0, 12, 10)]
    pred = [(2, 0, 12, 10), (0, 0, 10, 10)]
    assert sorted(score_match(gt, pred, [0.9, 0.8], 0.5)) == [(0, 1), (1, 0)]


def test_prf_counts_and_f1():
    out = prf({"tp": 3, "fp": 1, "fn": 1})
    assert out["tp"] == 3 and out["fp"] == 1 and out["fn"] == 1
    assert out["precision"] == pytest.approx(0.75)
    assert out["recall"] == pytest.approx(0.75)
    assert out["f1"] == pytest.approx(0.75)


def test_prf_no_predictions_has_no_f1():
    out = prf({"tp": 0, "fp": 0, "fn": 2})
    assert out["precision"] is None
    assert out["recall"] == 0.0
    assert out["f1"] == 0.0


def test_macro_mean_ignores_none():
    assert macro_mean([1.0, None, 0.0]) == pytest.approx(0.5)
    assert macro_mean([None, None]) is None


def test_fmt_pct():
    assert fmt_pct(0.542) == "54.2%"
    assert fmt_pct(None) == "-"
