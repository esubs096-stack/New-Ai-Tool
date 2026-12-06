"""CAD/BIM Interoperability Adapter Ports (Decision 4 — Open Standards First)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from a64.ontology.schemas import ProjectStateSnapshot


@dataclass(frozen=True)
class InteropReport:
    format_name: str
    status: str  # Implemented and tested | Unsupported | Planned
    warnings: list[str]
    lost_metadata: list[str]


class CADFormatAdapter(ABC):
    """Abstract interoperability port keeping proprietary CAD SDKs out of core."""

    format_name: str

    @abstractmethod
    def export_project(self, snapshot: ProjectStateSnapshot) -> tuple[bytes, InteropReport]:
        """Export an authoritative project snapshot to the target CAD/BIM format."""


class DWGAdapterStub(CADFormatAdapter):
    """Seam for future external/commercial DWG translation without GPL/proprietary core deps."""

    format_name = "DWG"

    def export_project(self, snapshot: ProjectStateSnapshot) -> tuple[bytes, InteropReport]:
        raise NotImplementedError(
            "Native DWG is intentionally excluded from core (Decision 4). "
            "Use open IFC/DXF/GLB standards or configure an external DWG adapter in T1+."
        )
