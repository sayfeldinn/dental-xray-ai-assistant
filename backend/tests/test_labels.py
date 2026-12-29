"""Corrections with geometry, completed reviews, and the training labels built from them."""

import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from app.domain.errors import ConflictError, RuleViolationError
from app.domain.feedback import MissedFindingReport
from app.domain.finding import DentistFindingCreate, FindingReviewRequest
from app.domain.recommendation import RecommendationRequest
from app.services.labels import CLASS_NAMES, split_of, yolo_lines
from pydantic import ValidationError

from tests.conftest import OTHER_DENTIST_ID, http_client

BOX = [100, 50, 200, 150]


def review(finding, status, **kw):
    return FindingReviewRequest(finding_id=finding.id, review_status=status, **kw)


def drawn(w, **kw):
    data = {"scan_id": w.scan_id, "tooth_fdi": "47", "disease": "Caries", "box": BOX, **kw}
    return DentistFindingCreate(**data)


# --- corrections ------------------------------------------------------------------


async def test_box_and_tooth_corrections_keep_the_ai_output(world):
    w = world()
    f = w.add_finding(disease="Caries", fdi="36", review_status="pending")
    done = await w.workflow.review_finding(
        review(f, "modified", confirmed_box=BOX, confirmed_tooth_fdi="37")
    )
    assert (done.tooth_fdi, done.box) == ("36", [0, 0, 10, 10])
    assert (done.effective_tooth_fdi, done.effective_box) == ("37", BOX)
    [log] = w.feedback.rows
    assert log.correction_type == "tooth_renumbered"  # one row carries every corrected value
    assert log.dentist_corrected_data["box"] == BOX


async def test_moving_only_the_box_is_logged_as_box_adjusted(world):
    w = world()
    f = w.add_finding(review_status="pending")
    await w.workflow.review_finding(review(f, "modified", confirmed_box=BOX))
    assert w.feedback.rows[0].correction_type == "box_adjusted"


async def test_confirming_after_a_correction_drops_the_correction(world):
    w = world()
    f = w.add_finding(disease="Caries", review_status="pending")
    await w.workflow.review_finding(
        review(f, "modified", confirmed_disease="Impacted", confirmed_box=BOX)
    )
    again = await w.workflow.review_finding(review(f, "confirmed"))
    assert (again.effective_disease, again.effective_box) == ("Caries", f.box)


@pytest.mark.parametrize(
    "box", [[1, 2, 3], [200, 50, 100, 150], [10, 10, 11, 11], [-5, 0, 50, 50], [0, 0, 9, "nan"]]
)
def test_unusable_boxes_are_refused(box):
    with pytest.raises(ValidationError):
        FindingReviewRequest(finding_id=uuid4(), review_status="modified", confirmed_box=box)


async def test_a_box_outside_the_image_is_refused(world):
    w = world()  # 1000 x 500
    f = w.add_finding(review_status="pending")
    with pytest.raises(RuleViolationError):
        await w.workflow.review_finding(review(f, "modified", confirmed_box=[900, 10, 1200, 90]))
    with pytest.raises(RuleViolationError):
        await w.workflow.add_finding(drawn(w, box=[10, 400, 90, 600]), None)


# --- findings the dentist drew ------------------------------------------------------


async def test_a_drawn_finding_reaches_the_ledger_and_the_treatment_plan(world):
    w = world()
    f = await w.workflow.add_finding(drawn(w), None)
    assert (f.source, f.review_status, f.disease_confidence) == ("dentist", "confirmed", None)
    [log] = w.feedback.rows
    assert log.correction_type == "false_negative" and log.dentist_corrected_data["box"] == BOX
    plan = (await w.workflow.generate_for_scan(w.scan_id, RecommendationRequest())).plans[0]
    assert "found by the dentist" in plan.treatment.clinical_justification
    with pytest.raises(ConflictError):  # a plan already rests on it
        await w.workflow.remove_finding(f.id, None)


async def test_a_drawn_finding_can_be_removed_but_an_ai_finding_cannot(world):
    w = world()
    mine, ai = await w.workflow.add_finding(drawn(w), None), w.add_finding()
    with pytest.raises(RuleViolationError):
        await w.workflow.review_finding(review(mine, "rejected"))
    await w.workflow.remove_finding(mine.id, None)
    assert w.findings.rows == [ai]
    assert [r.correction_type for r in w.feedback.rows] == ["false_negative", "custom_note"]
    with pytest.raises(RuleViolationError):
        await w.workflow.remove_finding(ai.id, None)


async def test_editing_a_drawn_finding_is_not_a_correction_of_the_ai(world):
    w = world()
    f = await w.workflow.add_finding(drawn(w), None)
    await w.workflow.review_finding(review(f, "modified", confirmed_disease="Deep Caries"))
    assert len(w.feedback.rows) == 1


# --- completing a review --------------------------------------------------------------


async def test_a_completed_review_freezes_what_the_dentist_says_is_there(world):
    w = world()
    await w.accept_terms()
    keep = w.add_finding(disease="Caries", fdi="36", review_status="pending")
    drop = w.add_finding(disease="Impacted", fdi="48", review_status="pending")
    with pytest.raises(ConflictError, match="2 pending"):
        await w.workflow.complete_review(w.scan_id, None)
    await w.workflow.review_finding(
        review(keep, "modified", confirmed_disease="Deep Caries", dentist_notes="Mr X, see notes")
    )
    await w.workflow.review_finding(review(drop, "rejected"))
    await w.workflow.add_finding(drawn(w), None)
    state = await w.workflow.complete_review(w.scan_id, None)

    assert state.complete and state.usable_for_training and state.blockers == []
    labels = state.latest
    assert [(x["tooth_fdi"], x["disease"], x["source"]) for x in labels.labels] == [
        ("36", "Deep Caries", "ai"),
        ("47", "Caries", "dentist"),
    ]
    assert {p["tooth_fdi"]: p["verdict"] for p in labels.ai_prediction} == {
        "36": "modified",
        "48": "rejected",
    }
    assert labels.model == {"pipeline_version": "v3", "confidence_threshold": 0.2}
    assert "Mr X" not in labels.model_dump_json()  # free text may name the patient


async def test_a_change_reopens_the_review_and_completing_again_adds_a_version(world):
    w = world()
    f = w.add_finding(review_status="confirmed")
    await w.workflow.complete_review(w.scan_id, None)
    with pytest.raises(ConflictError):
        await w.workflow.complete_review(w.scan_id, None)
    await w.workflow.review_finding(review(f, "rejected"))
    assert not (await w.workflow.review_state(w.scan_id)).complete
    assert (await w.workflow.complete_review(w.scan_id, None)).latest.version == 2
    assert [len(r.labels) for r in w.label_sets.rows] == [1, 0]  # version 1 is untouched


async def test_accepted_terms_and_located_lesions_are_required_for_training(world):
    w = world()
    await w.workflow.report_missed_finding(
        MissedFindingReport(scan_id=w.scan_id, tooth_fdi="47", disease="Caries")
    )
    state = await w.workflow.complete_review(w.scan_id, None)
    assert state.complete and not state.usable_for_training and len(state.blockers) == 2
    await w.workflow.add_finding(drawn(w), None)  # drawing it on the image settles the report
    state = await w.workflow.complete_review(w.scan_id, None)
    assert state.latest.unlocated_missed == 0 and len(state.blockers) == 1
    await w.accept_terms()
    assert (await w.workflow.review_state(w.scan_id)).usable_for_training


# --- training labels --------------------------------------------------------------------


def test_class_ids_match_the_disease_model():
    config = Path(__file__).parents[2] / "ml/pipeline/pipeline_config.json"
    disease_map = json.loads(config.read_text())["disease_map"]
    assert {str(i): name for i, name in enumerate(CLASS_NAMES)} == disease_map


def test_yolo_lines_are_normalised_and_clipped_to_the_image():
    labels = [{"disease": "Caries", "box": [100, 50, 200, 150]}]
    assert yolo_lines(labels, 1000, 500) == ["1 0.150000 0.200000 0.100000 0.200000"]
    assert yolo_lines([{"disease": "Impacted", "box": [900, 0, 1001, 500]}], 1000, 500) == [
        "0 0.950000 0.500000 0.100000 1.000000"
    ]
    assert yolo_lines([], 1000, 500) == []


def test_patients_stay_in_one_split():
    ids = [UUID(int=i) for i in range(2000)]
    splits = [split_of(i) for i in ids]
    assert splits == [split_of(i) for i in ids]
    assert 0.16 < splits.count("test") / 2000 < 0.24
    assert 0.07 < splits.count("val") / 2000 < 0.13


# --- HTTP ------------------------------------------------------------------------------------


async def test_the_loop_over_http(world):
    w = world()
    client = http_client(w)
    f = w.add_finding(review_status="pending")
    scan = f"/api/v1/scans/{w.scan_id}"
    body = {"scan_id": str(w.scan_id), "tooth_fdi": "47", "disease": "Caries", "box": BOX}
    added = await client.post("/api/v1/findings", json=body)
    assert added.status_code == 201 and added.json()["source"] == "dentist"
    assert (await client.post(f"{scan}/review/complete")).status_code == 409
    await client.post(
        "/api/v1/findings/review", json={"finding_id": str(f.id), "review_status": "confirmed"}
    )
    assert (await client.post(f"{scan}/review/complete")).json()["latest"]["version"] == 1
    assert (await client.delete(f"/api/v1/findings/{added.json()['id']}")).status_code == 204
    assert (await client.get(f"{scan}/review")).json()["complete"] is False
    assert (await client.put(scan, json={"status": "reviewed"})).status_code == 422


async def test_another_dentist_cannot_touch_the_scan(world):
    w = world()
    f = w.add_finding()
    client = http_client(w, OTHER_DENTIST_ID)
    scan = f"/api/v1/scans/{w.scan_id}"
    body = {"scan_id": str(w.scan_id), "tooth_fdi": "47", "disease": "Caries", "box": BOX}
    assert (await client.post("/api/v1/findings", json=body)).status_code == 404
    assert (await client.delete(f"/api/v1/findings/{f.id}")).status_code == 404
    assert (await client.get(f"{scan}/review")).status_code == 404
    assert (await client.post(f"{scan}/review/complete")).status_code == 404
