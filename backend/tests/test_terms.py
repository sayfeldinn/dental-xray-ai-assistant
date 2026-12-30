"""Terms of use: what a dentist accepts once, and that it gates training use."""

import re
from pathlib import Path

from app.domain.terms import TERMS_VERSION

from tests.conftest import DENTIST_ID, OTHER_DENTIST_ID, http_client


def test_the_backend_and_the_page_show_the_same_terms_version():
    page = Path(__file__).parents[2] / "frontend/src/features/terms/terms.ts"
    match = re.search(r'TERMS_VERSION = "([^"]+)"', page.read_text())
    assert match and match.group(1) == TERMS_VERSION


async def test_accepting_the_terms(world):
    w = world()
    client = http_client(w)
    status = (await client.get("/api/v1/terms")).json()
    assert status == {"version": TERMS_VERSION, "accepted": False, "accepted_at": None}

    r = await client.post("/api/v1/terms/accept", json={"version": TERMS_VERSION})
    assert r.status_code == 200 and r.json()["accepted"]
    again = await client.post("/api/v1/terms/accept", json={"version": TERMS_VERSION})
    assert again.json()["accepted_at"] == r.json()["accepted_at"]  # the first acceptance stands
    assert await w.terms.has_accepted(DENTIST_ID)
    assert not await w.terms.has_accepted(OTHER_DENTIST_ID)  # acceptance is per dentist


async def test_old_wording_cannot_accept_new_terms(world):
    w = world()
    r = await http_client(w).post("/api/v1/terms/accept", json={"version": "2000-01-01"})
    assert r.status_code == 409 and not w.terms.rows
