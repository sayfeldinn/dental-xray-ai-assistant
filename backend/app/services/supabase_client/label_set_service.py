"""
DentalAI - Label Set Service
Database operations for scan_label_sets. Rows are inserted and read, never updated.
"""

from uuid import UUID

from app.core.supabase_client import supabase_admin
from app.domain.label_set import LabelSet, LabelSetCreate
from app.services.supabase_client.paging import fetch_all


class LabelSetService:
    """Service for label set persistence."""

    def __init__(self):
        self.client = supabase_admin
        self.table = "scan_label_sets"

    async def create_label_set(self, data: LabelSetCreate) -> LabelSet:
        response = self.client.table(self.table).insert(data.model_dump(mode="json")).execute()
        if not response.data:
            raise ValueError("Failed to create label set")
        return LabelSet(**response.data[0])

    async def latest(self, scan_id: UUID) -> LabelSet | None:
        response = (
            self.client.table(self.table)
            .select("*")
            .eq("scan_id", str(scan_id))
            .order("version", desc=True)
            .limit(1)
            .execute()
        )
        return LabelSet(**response.data[0]) if response.data else None

    async def all_rows(self) -> list[dict]:
        """Every label set, joined as services/labels/summary.py expects. Developers only."""
        return fetch_all(
            lambda: self.client.table(self.table)
            .select("*, scans!inner(status, patient_id, patients!inner(dentist_id))")
            .order("id")
        )


label_set_service = LabelSetService()
