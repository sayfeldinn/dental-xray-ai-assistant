"""
DentalAI - Terms Acceptance Service
Database operations for terms_acceptances. Rows are inserted and read, never updated.
"""

from datetime import datetime
from uuid import UUID

from app.core.supabase_client import supabase_admin
from app.services.supabase_client.paging import fetch_all


class TermsService:
    def __init__(self):
        self.client = supabase_admin
        self.table = "terms_acceptances"

    async def accepted_at(self, dentist_id: UUID, version: str) -> datetime | None:
        rows = (
            self.client.table(self.table)
            .select("accepted_at")
            .eq("dentist_id", str(dentist_id))
            .eq("terms_version", version)
            .limit(1)
            .execute()
            .data
        )
        return datetime.fromisoformat(rows[0]["accepted_at"]) if rows else None

    async def accept(self, dentist_id: UUID, version: str) -> None:
        """Idempotent: accepting the same version twice keeps the first acceptance time."""
        self.client.table(self.table).upsert(
            {"dentist_id": str(dentist_id), "terms_version": version},
            on_conflict="dentist_id,terms_version",
            ignore_duplicates=True,
        ).execute()

    async def has_accepted(self, dentist_id: UUID) -> bool:
        """Any version counts: every version allows training use."""
        rows = (
            self.client.table(self.table)
            .select("id")
            .eq("dentist_id", str(dentist_id))
            .limit(1)
            .execute()
            .data
        )
        return bool(rows)

    async def accepted_dentists(self) -> set[str]:
        """Dentists who accepted any version (every version allows training use)."""
        rows = fetch_all(
            lambda: self.client.table(self.table).select("id, dentist_id").order("id")
        )
        return {row["dentist_id"] for row in rows}


terms_service = TermsService()
