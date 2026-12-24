"""Read every row of a PostgREST query, a page at a time (the server caps one response)."""

from collections.abc import Callable
from typing import Any

PAGE = 500


def fetch_all(query: Callable[[], Any], page: int = PAGE) -> list[dict]:
    """`query` builds a fresh, ordered query each call; pages are cut with `.range()`."""
    rows: list[dict] = []
    while True:
        batch = query().range(len(rows), len(rows) + page - 1).execute().data
        rows.extend(batch)
        if len(batch) < page:
            return rows
