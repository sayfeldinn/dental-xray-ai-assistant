"""The developers' training dashboard: what counts as training data, and who may see it."""

from uuid import UUID, uuid4

from app.domain.finding import DentistFindingCreate, FindingReviewRequest
from app.services.labels import select, split_of, summarise
from app.services.labels.summary import MIN_TEST_LESIONS, MIN_TRAIN_SCANS

from tests.conftest import OTHER_DENTIST_ID, http_client, make_patient

DENTIST = str(uuid4())
ACCEPTED = {DENTIST}


def patient_in(split: str) -> UUID:
    return next(UUID(int=i) for i in range(1000) if split_of(UUID(int=i)) == split)


def row(scan_id, patient, version=1, dentist=DENTIST, status="reviewed", labels=None, preds=()):
    return {
        "scan_id": scan_id,
        "version": version,
        "modality": "panoramic",
        "storage_path": "p/scan.png",
        "image_width": 100,
        "image_height": 50,
        "unlocated_missed": 0,
        "labels": labels if labels is not None else [{"disease": "Caries", "source": "ai"}],
        "ai_prediction": list(preds),
        "scans": {
            "status": status,
            "patient_id": str(patient),
            "patients": {"dentist_id": dentist},
        },
    }


def test_only_the_latest_version_counts_and_exclusions_are_explained():
    train, test = patient_in("train"), patient_in("test")
    rows = [
        row("a", train, version=1, labels=[]),
        row("a", train, version=2),  # supersedes version 1
        row("b", test, labels=[{"disease": "Periapical Lesion", "source": "dentist"}] * 3),
        row("c", train, dentist=str(uuid4())),  # this dentist never accepted the terms
        row("d", train, status="analyzed"),
    ]
    s = summarise(rows, ["reviewed", "reviewed", "analyzed", "analyzed", "uploaded"], ACCEPTED)

    assert s["scans"] == {"reviewed": 2, "analyzed": 2, "uploaded": 1}
    assert (s["completed_reviews"], s["usable"], s["contributing_dentists"]) == (4, 2, 1)
    assert s["excluded"] == {
        "dentist has not accepted the terms of use": 1,
        "changed since the review was completed": 1,
    }
    assert s["labels"] == {"Caries": 1, "Periapical Lesion": 3}
    assert s["splits"]["train"] == {"scans": 1, "labels": {"Caries": 1}}
    assert s["splits"]["test"] == {"scans": 1, "labels": {"Periapical Lesion": 3}}
    assert s["readiness"] == {
        "train_scans": 1,
        "train_scans_target": MIN_TRAIN_SCANS,
        "test_lesions": 3,
        "test_lesions_target": MIN_TEST_LESIONS,
        "ready": False,
    }
    # The dashboard counts exactly what an export would write.
    assert s["usable"] == len(select(rows, ACCEPTED)[0])


def test_ai_agreement_counts_verdicts_and_lesions_the_ai_missed():
    preds = [
        {"disease": "Caries", "verdict": "confirmed"},
        {"disease": "Caries", "verdict": "rejected"},
        {"disease": "Impacted", "verdict": "modified"},
    ]
    labels = [{"disease": "Caries", "source": "ai"}, {"disease": "Caries", "source": "dentist"}]
    # Agreement uses every completed review, whether or not it can be trained on.
    s = summarise([row("a", patient_in("train"), labels=labels, preds=preds)], [], set())
    by = {a["disease"]: a for a in s["ai_agreement"]}
    assert by["Caries"] == {
        "disease": "Caries",
        "confirmed": 1,
        "modified": 0,
        "rejected": 1,
        "added": 1,
    }
    assert by["Impacted"]["modified"] == 1
    assert [a["disease"] for a in s["ai_agreement"]][:4] == [
        "Impacted",
        "Caries",
        "Periapical Lesion",
        "Deep Caries",
    ]


def test_ready_once_both_targets_are_met():
    train, test = patient_in("train"), patient_in("test")
    rows = [row(f"t{i}", train) for i in range(MIN_TRAIN_SCANS)]
    rows.append(row("x", test, labels=[{"disease": "Caries"}] * MIN_TEST_LESIONS))
    assert summarise(rows, [], ACCEPTED)["readiness"]["ready"]


async def test_dentists_never_see_the_dashboard(world):
    w = world()
    assert (await http_client(w).get("/api/v1/training/summary")).status_code == 403


async def test_developers_see_every_clinic(world):
    w = world(make_patient(dentist_id=OTHER_DENTIST_ID))  # not the developer's own patient
    await w.accept_terms(OTHER_DENTIST_ID)
    f = w.add_finding(disease="Caries", review_status="pending")
    await w.workflow.review_finding(
        FindingReviewRequest(finding_id=f.id, review_status="rejected")
    )
    await w.workflow.add_finding(
        DentistFindingCreate(
            scan_id=w.scan_id, tooth_fdi="47", disease="Caries", box=[100, 50, 200, 150]
        ),
        None,
    )
    await w.workflow.complete_review(w.scan_id, None)

    body = (await http_client(w, developer=True).get("/api/v1/training/summary")).json()
    assert body["scans"] == {"reviewed": 1}
    assert (body["completed_reviews"], body["usable"], body["labels"]) == (1, 1, {"Caries": 1})
    caries = next(a for a in body["ai_agreement"] if a["disease"] == "Caries")
    assert (caries["rejected"], caries["added"]) == (1, 1)
