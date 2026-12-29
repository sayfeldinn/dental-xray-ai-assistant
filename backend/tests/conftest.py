"""
Shared fixtures. Env vars are set before any app import because Settings requires them;
the values are dummies (JWT-shaped, because supabase-py validates the key format) and win over
the real ../.env, so tests can never reach a real project.
"""

import os

for _key in (
    "SUPABASE_URL",
    "SUPABASE_PROJECT_REF",
    "SUPABASE_PUBLISHABLE_KEY",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SECRET_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
):
    os.environ.setdefault(
        _key, "https://test.supabase.co" if _key == "SUPABASE_URL" else "test.test.test"
    )

from datetime import UTC, date, datetime
from itertools import count
from uuid import UUID, uuid4

import pytest
from app.domain.feedback import FeedbackLog
from app.domain.finding import Finding
from app.domain.label_set import LabelSet
from app.domain.patient import Patient
from app.domain.prescription import Prescription
from app.domain.scan import Scan
from app.domain.treatment import Treatment

DENTIST_ID = UUID("00000000-0000-4000-8000-00000000d001")  # the signed-in dentist in HTTP tests
OTHER_DENTIST_ID = UUID("00000000-0000-4000-8000-00000000d002")
TODAY = date(2026, 10, 20)  # fixed so ages never drift
NOW = datetime(2026, 10, 20, 9, 0, tzinfo=UTC)


def make_patient(
    age: int = 35,
    weight_kg: float | None = 78,
    allergies=(),
    medications=(),
    conditions=(),
    patient_id: UUID | None = None,
    dentist_id: UUID | None = DENTIST_ID,
    training_consent: bool = False,
) -> Patient:
    return Patient(
        id=patient_id or uuid4(),
        first_name="Test",
        last_name="Patient",
        gender="male",
        date_of_birth=date(
            TODAY.year - age - 1, 1, 1
        ),  # birthday already passed this year -> exact age
        weight_kg=weight_kg,
        allergies=list(allergies),
        current_medications=list(medications),
        medical_conditions=list(conditions),
        dentist_id=dentist_id,
        training_consent=training_consent,
        created_at=NOW,
        updated_at=NOW,
    )


_tooth = count(1)


def make_finding(
    disease: str = "Periapical Lesion",
    fdi: str = "36",
    review_status: str = "confirmed",
    confirmed_disease: str | None = None,
    scan_id: UUID | None = None,
    patient_id: UUID | None = None,
) -> Finding:
    return Finding(
        id=uuid4(),
        scan_id=scan_id or uuid4(),
        patient_id=patient_id or uuid4(),
        quadrant=int(fdi[0]),
        tooth_id=int(fdi[1]),
        tooth_fdi=fdi,
        disease=disease,
        disease_confidence=0.9,
        box=[0, 0, 10, 10],
        review_status=review_status,
        confirmed_disease=confirmed_disease,
        created_at=NOW,
        updated_at=NOW,
    )


# --- In-memory stand-ins for the Supabase-backed services ----------------------


class FakePatients:
    def __init__(self, *patients: Patient):
        self.rows: dict[UUID, Patient] = {p.id: p for p in patients}

    async def get_patient(self, patient_id):
        return self.rows.get(patient_id)


class FakeScans:
    def __init__(self):
        self.rows: dict[UUID, object] = {}

    def add(self, patient_id: UUID) -> UUID:
        scan = Scan(
            id=uuid4(),
            patient_id=patient_id,
            image_url="scan.png",
            storage_path="patients/p/scan.png",
            status="analyzed",
            image_width=1000,
            image_height=500,
            raw_ml_output={"model": {"pipeline_version": "v3"}, "confidence_threshold": 0.2},
            created_at=NOW,
            updated_at=NOW,
        )
        self.rows[scan.id] = scan
        return scan.id

    async def get_scan(self, scan_id):
        return self.rows.get(scan_id)

    async def update_scan(self, scan_id, data):
        self.rows[scan_id] = self.rows[scan_id].model_copy(
            update=data.model_dump(exclude_unset=True)
        )
        return self.rows[scan_id]


class FakeFindings:
    def __init__(self):
        self.rows: list[Finding] = []

    async def get_finding(self, finding_id):
        return next((f for f in self.rows if f.id == finding_id), None)

    async def review_finding(
        self,
        finding_id,
        review_status,
        dentist_id=None,
        confirmed_disease=None,
        dentist_notes=None,
        corrections=None,
    ):
        f = await self.get_finding(finding_id)
        if not f:
            return None
        changes = {
            "review_status": review_status,
            "reviewed_at": NOW,
            "confirmed_disease": confirmed_disease,
            **(corrections or {}),
        }
        if dentist_notes:
            changes["dentist_notes"] = dentist_notes
        updated = Finding(**{**f.model_dump(), **changes})
        self.rows[self.rows.index(f)] = updated
        return updated

    async def create_finding(self, data):
        f = Finding(**data.model_dump(), id=uuid4(), created_at=NOW, updated_at=NOW)
        self.rows.append(f)
        return f

    async def delete_finding(self, finding_id):
        self.rows = [f for f in self.rows if f.id != finding_id]

    async def list_findings_by_scan(self, scan_id):
        return [f for f in self.rows if f.scan_id == scan_id]

    async def get_confirmed_findings(self, scan_id):
        return [
            f
            for f in self.rows
            if f.scan_id == scan_id and f.review_status in ("confirmed", "modified")
        ]


class _Table:
    model = None

    def __init__(self):
        self.rows: dict[UUID, object] = {}

    def _update(self, row_id, changes):
        if row_id not in self.rows:
            return None
        row = self.rows[row_id]
        self.rows[row_id] = type(row)(
            **{**row.model_dump(), **changes}
        )  # re-validate like the DB round trip
        return self.rows[row_id]


class FakeTreatments(_Table):
    async def create_treatment(self, data):
        t = Treatment(
            **data.model_dump(exclude_none=True), id=uuid4(), created_at=NOW, updated_at=NOW
        )
        self.rows[t.id] = t
        return t

    async def get_treatment(self, treatment_id):
        return self.rows.get(treatment_id)

    async def list_treatments(self, scan_id=None, patient_id=None, status=None):
        return [
            t
            for t in self.rows.values()
            if (not scan_id or t.scan_id == scan_id)
            and (not patient_id or t.patient_id == patient_id)
            and (not status or t.status == status)
        ]

    async def update_treatment(self, treatment_id, changes):
        return self._update(treatment_id, changes)

    async def delete_treatments(self, treatment_ids):
        for tid in treatment_ids:
            self.rows.pop(tid, None)
        if getattr(self, "cascade", None):
            self.cascade()  # ON DELETE CASCADE


class FakePrescriptions(_Table):
    def __init__(self, treatments: FakeTreatments):
        super().__init__()
        self.treatments = treatments
        treatments.cascade = self._cascade  # emulate ON DELETE CASCADE

    async def create_prescription(self, data):
        p = Prescription(
            **data.model_dump(exclude_none=True), id=uuid4(), created_at=NOW, updated_at=NOW
        )
        self.rows[p.id] = p
        return p

    async def get_prescription(self, prescription_id):
        return self.rows.get(prescription_id)

    async def list_prescriptions(self, treatment_ids=None, patient_id=None):
        self._cascade()
        return [
            p
            for p in self.rows.values()
            if (treatment_ids is None or p.treatment_id in treatment_ids)
            and (not patient_id or p.patient_id == patient_id)
        ]

    async def update_prescription(self, prescription_id, changes):
        return self._update(prescription_id, changes)

    def _cascade(self):
        self.rows = {k: p for k, p in self.rows.items() if p.treatment_id in self.treatments.rows}


class FakeFeedback:
    """Stand-in for the clinical_feedback_logs service; can be told to fail."""

    def __init__(self):
        self.rows: list[FeedbackLog] = []
        self.fail = False

    async def create_log(self, data):
        if self.fail:
            raise RuntimeError("ledger down")
        log = FeedbackLog(**data.model_dump(), id=uuid4(), created_at=NOW)
        self.rows.append(log)
        return log

    async def list_logs(self, scan_id=None, stage=None, correction_type=None):
        return [
            row
            for row in reversed(self.rows)
            if (not scan_id or row.scan_id == scan_id)
            and (not stage or row.stage == stage)
            and (not correction_type or row.correction_type == correction_type)
        ]


class FakeLabelSets:
    def __init__(self):
        self.rows: list[LabelSet] = []

    async def create_label_set(self, data):
        row = LabelSet(**data.model_dump(), id=uuid4(), created_at=NOW)
        self.rows.append(row)
        return row

    async def latest(self, scan_id):
        rows = [r for r in self.rows if r.scan_id == scan_id]
        return max(rows, key=lambda r: r.version, default=None)

    async def all_rows(self):
        """Joined like the Supabase query: label set + scan + the patient's dentist."""
        scans, patients = self.world.scans.rows, self.world.patients.rows
        return [
            {
                **r.model_dump(mode="json"),
                "scans": {
                    "status": scans[r.scan_id].status,
                    "patient_id": str(scans[r.scan_id].patient_id),
                    "patients": {
                        "dentist_id": str(patients[scans[r.scan_id].patient_id].dentist_id)
                    },
                },
            }
            for r in self.rows
        ]


class FakeTerms:
    def __init__(self):
        self.rows: dict[tuple[UUID, str], datetime] = {}

    async def accepted_at(self, dentist_id, version):
        return self.rows.get((dentist_id, version))

    async def accept(self, dentist_id, version):
        self.rows.setdefault((dentist_id, version), NOW)

    async def has_accepted(self, dentist_id):
        return any(d == dentist_id for d, _ in self.rows)

    async def accepted_dentists(self):
        return {str(d) for d, _ in self.rows}


class World:
    """A patient with one scan, wired into a ClinicalWorkflowService on fakes."""

    def __init__(self, patient: Patient):
        from app.services.clinical_workflow import ClinicalWorkflowService

        self.patient = patient
        self.patients = FakePatients(patient)
        self.scans = FakeScans()
        self.findings = FakeFindings()
        self.treatments = FakeTreatments()
        self.prescriptions = FakePrescriptions(self.treatments)
        self.scan_id = self.scans.add(patient.id)
        self.feedback = FakeFeedback()
        self.label_sets = FakeLabelSets()
        self.label_sets.world = self
        self.terms = FakeTerms()
        self.scans.all_statuses = self._statuses

        self.workflow = ClinicalWorkflowService(
            self.patients,
            self.scans,
            self.findings,
            self.treatments,
            self.prescriptions,
            today=lambda: TODAY,
            feedback=self.feedback,
            label_sets=self.label_sets,
            terms=self.terms,
        )

    async def _statuses(self):
        return [s.status for s in self.scans.rows.values()]

    async def accept_terms(self, dentist_id: UUID = DENTIST_ID):
        from app.domain.terms import TERMS_VERSION

        await self.terms.accept(dentist_id, TERMS_VERSION)

    def add_finding(self, **kwargs) -> Finding:
        f = make_finding(scan_id=self.scan_id, patient_id=self.patient.id, **kwargs)
        self.findings.rows.append(f)
        return f


def http_client(w: "World", dentist_id: UUID = DENTIST_ID, developer: bool = False):
    """An HTTP client for the app wired to a World's fakes, signed in as `dentist_id`."""
    import httpx
    from app.api.deps import get_access, get_current_dentist, get_terms, get_workflow
    from app.core.auth import AuthenticatedDentist
    from app.main import app
    from app.services.access import AccessService

    app.dependency_overrides[get_workflow] = lambda: w.workflow
    app.dependency_overrides[get_terms] = lambda: w.terms
    app.dependency_overrides[get_current_dentist] = lambda: AuthenticatedDentist(
        id=dentist_id, email="dentist@test", is_developer=developer
    )
    app.dependency_overrides[get_access] = lambda: AccessService(
        w.patients, w.scans, w.findings, w.treatments, w.prescriptions
    )
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    from app.main import app

    app.dependency_overrides.clear()


@pytest.fixture
def world():
    return lambda patient=None: World(patient or make_patient())
