"""Canonical Ontology, SI Unit Conversion, Provenance, and Design Operation Schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DataProvenance(str, Enum):
    """Mandatory 11-value provenance classification (Section 2)."""

    VERIFIED_MEASUREMENT = "verified_measurement"
    AS_BUILT = "as_built"
    AS_DESIGNED = "as_designed"
    APPROVED_DESIGN = "approved_design"
    PROPOSED_DESIGN = "proposed_design"
    ASSUMPTION = "assumption"
    ESTIMATE = "estimate"
    SIMULATION = "simulation"
    AI_PREDICTION = "ai_prediction"
    HISTORICAL = "historical"
    UNVERIFIED = "unverified"


class ApprovalStatus(str, Enum):
    DRAFT = "draft"
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"


class Role(str, Enum):
    VIEWER = "viewer"
    EDITOR = "editor"
    APPROVER = "approver"
    ADMIN = "admin"


class Unit(str, Enum):
    M = "m"
    MM = "mm"
    CM = "cm"
    FT = "ft"
    IN = "in"


_UNIT_TO_METERS: dict[Unit, float] = {
    Unit.M: 1.0,
    Unit.MM: 0.001,
    Unit.CM: 0.01,
    Unit.FT: 0.3048,
    Unit.IN: 0.0254,
}


def to_meters(value: float, unit: Unit) -> float:
    """Convert an explicit linear measurement to canonical SI meters without lossy rounding."""
    if value <= 0:
        raise ValueError(f"Dimension value must be positive; got {value} {unit.value}")
    return float(value) * _UNIT_TO_METERS[unit]


class DimensionValue(BaseModel):
    """Explicit numeric measurement carrying unit and provenance."""

    model_config = ConfigDict(extra="forbid")

    value: float = Field(..., gt=0)
    unit: Unit
    provenance: DataProvenance = DataProvenance.PROPOSED_DESIGN

    def in_meters(self) -> float:
        return to_meters(self.value, self.unit)


class ElementType(str, Enum):
    BUILDING = "building"
    FLOOR = "floor"
    SPACE = "space"
    SLAB = "slab"
    WALL = "wall"
    DOOR = "door"
    WINDOW = "window"
    ROOF = "roof"


class MaterialSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=120)
    category: str = Field(default="generic", min_length=1, max_length=60)
    color_hex: str = Field(default="#c8c4bc", pattern=r"^#[0-9a-fA-F]{6}$")
    provenance: DataProvenance = DataProvenance.PROPOSED_DESIGN


class ElementRecord(BaseModel):
    """Authoritative ontology component record (Section 5)."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid4()))
    project_id: str
    type: ElementType
    name: str
    geometry_params: dict[str, Any]
    dimensions_m: dict[str, float]
    properties: dict[str, Any] = Field(default_factory=dict)
    relationships: dict[str, str] = Field(default_factory=dict)
    material: MaterialSpec
    revision: int = Field(..., ge=1)
    author: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    approval_status: ApprovalStatus = ApprovalStatus.PROPOSED
    provenance: DataProvenance = DataProvenance.PROPOSED_DESIGN


class WallSide(str, Enum):
    SOUTH = "south"
    NORTH = "north"
    EAST = "east"
    WEST = "west"


class CreateRoomOp(BaseModel):
    """Structured operation: create an editable rectangular single-story room with slab & 4 walls."""

    model_config = ConfigDict(extra="forbid")

    op_type: Literal["create_room"] = "create_room"
    room_name: str = Field(default="Room 1", min_length=1, max_length=80)
    length: DimensionValue
    width: DimensionValue
    height: DimensionValue
    wall_thickness: DimensionValue
    slab_thickness: DimensionValue = Field(
        default_factory=lambda: DimensionValue(value=0.15, unit=Unit.M, provenance=DataProvenance.PROPOSED_DESIGN)
    )
    wall_material: str = Field(default="concrete_masonry", min_length=1, max_length=80)
    floor_material: str = Field(default="concrete_slab", min_length=1, max_length=80)


class AddOpeningOp(BaseModel):
    """Structured operation: add a door or window into an existing wall."""

    model_config = ConfigDict(extra="forbid")

    op_type: Literal["add_opening"] = "add_opening"
    opening_kind: Literal["door", "window"]
    wall_side: WallSide
    width: DimensionValue
    height: DimensionValue
    offset_from_start: DimensionValue | None = None
    sill_height: DimensionValue | None = None
    label: str = Field(default="Opening 1", min_length=1, max_length=80)


class MoveOpeningOp(BaseModel):
    """Structured operation: shift an existing door or window along its host wall."""

    model_config = ConfigDict(extra="forbid")

    op_type: Literal["move_opening"] = "move_opening"
    target_element_id: str | None = None
    opening_kind: Literal["door", "window"] | None = None
    wall_side: WallSide | None = None
    delta_x_m: float | None = None
    delta_y_m: float | None = None
    new_offset: DimensionValue | None = None


class ChangeMaterialOp(BaseModel):
    """Structured operation: update surface material of an element or element type."""

    model_config = ConfigDict(extra="forbid")

    op_type: Literal["change_material"] = "change_material"
    target_element_id: str | None = None
    target_type: ElementType | None = None
    material_name: str = Field(..., min_length=1, max_length=80)
    color_hex: str = Field(default="#b5651d", pattern=r"^#[0-9a-fA-F]{6}$")


DesignOperation = CreateRoomOp | AddOpeningOp | MoveOpeningOp | ChangeMaterialOp


class DesignProposal(BaseModel):
    """Schema-validated plan returned by AI Brain before confirmation & persistence."""

    model_config = ConfigDict(extra="forbid")

    proposal_id: str = Field(default_factory=lambda: str(uuid4()))
    project_id: str
    base_revision: int
    status: Literal["ready_for_preview", "needs_clarification", "rejected"]
    operations: list[DesignOperation] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    clarification_prompt: str | None = None
    explanation: str
    requires_confirmation: bool = True
    provenance: DataProvenance = DataProvenance.AI_PREDICTION
    model_source: str


class ProjectSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    current_revision: int
    approval_status: ApprovalStatus
    created_at: datetime
    updated_at: datetime


class ProjectStateSnapshot(BaseModel):
    """Full authoritative snapshot of a project at a given revision."""

    model_config = ConfigDict(extra="forbid")

    project: ProjectSummary
    elements: list[ElementRecord]
    geometry_checksum: str
    bounding_box_m: dict[str, list[float]]
    total_volume_m3: float
    validation_passed: bool
    validation_messages: list[str] = Field(default_factory=list)

    @field_validator("elements")
    @classmethod
    def unique_element_ids(cls, v: list[ElementRecord]) -> list[ElementRecord]:
        ids = [el.id for el in v]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate element IDs detected in project snapshot")
        return v
