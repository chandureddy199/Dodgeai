"""Typed execution envelope: DB payload + graph node references for UI highlights."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class QueryExecutionResult:
    """
    All numeric and textual facts in `data` originate from SQL result sets only.
    `highlight_node_ids` are derived IDs pointing at graph nodes relevant to the result.
    """

    intent: str
    data: dict[str, Any]
    highlight_node_ids: tuple[str, ...] = field(default_factory=tuple)
