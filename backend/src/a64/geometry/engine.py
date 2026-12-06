"""Deterministic Parametric B-Rep Geometry Engine (build123d/OCCT + Shapely + Trimesh)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

import numpy as np
import trimesh
from build123d import Box, Location, Solid
from shapely.geometry import box as shapely_box

from a64.ontology.schemas import (
    ApprovalStatus,
    DataProvenance,
    ElementRecord,
    ElementType,
    MaterialSpec,
    WallSide,
)

# Right-handed Z-up (Building/OCCT) -> Right-handed Y-up (glTF/Three.js):
# x' = x, y' = z, z' = -y
_Z_UP_TO_Y_UP = np.array(
    [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, -1.0, 0.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ],
    dtype=float,
)


class GeometryValidationError(ValueError):
    """Raised when parametric dimensions, containment, or B-Rep validation fail."""


@dataclass(frozen=True)
class GeometryBuildResult:
    elements: list[ElementRecord]
    glb_bytes: bytes
    geometry_checksum: str
    bounding_box_m: dict[str, list[float]]
    total_volume_m3: float
    validation_messages: list[str]


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> list[int]:
    h = hex_color.lstrip("#")
    return [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha]


def _solid_to_trimesh(
    solid: Solid,
    linear_deflection: float,
    angular_deflection: float,
    rgba: list[int],
) -> trimesh.Trimesh:
    """Tessellate an OCCT/build123d Solid into a validated Trimesh in Y-up glTF coords."""
    verts, faces = solid.tessellate(tolerance=linear_deflection, angular_tolerance=angular_deflection)
    if not verts or not faces:
        raise GeometryValidationError("B-Rep tessellation produced an empty mesh")
    v_arr = np.array([(v.X, v.Y, v.Z) for v in verts], dtype=float)
    f_arr = np.array(faces, dtype=np.int64)
    mesh = trimesh.Trimesh(vertices=v_arr, faces=f_arr, process=True)
    if mesh.volume <= 0:
        raise GeometryValidationError("Tessellated mesh has non-positive volume")
    mesh.apply_transform(_Z_UP_TO_Y_UP)
    mesh.visual.face_colors = np.tile(np.array(rgba, dtype=np.uint8), (len(mesh.faces), 1))
    return mesh


def _make_box_solid(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float) -> Solid:
    return Solid(Box(sx, sy, sz).locate(Location((cx, cy, cz))).wrapped)


def _wall_span_and_origin(
    side: WallSide,
    room_length: float,
    room_width: float,
    t: float,
) -> tuple[float, float, float, float, float, bool]:
    """Return (cx, cy, sx, sy, span_length, along_x) for a wall without corner overlap."""
    if side == WallSide.SOUTH:
        return room_length / 2.0, t / 2.0, room_length, t, room_length, True
    if side == WallSide.NORTH:
        return room_length / 2.0, room_width - t / 2.0, room_length, t, room_length, True
    inner_len = room_width - 2.0 * t
    if side == WallSide.WEST:
        return t / 2.0, room_width / 2.0, t, inner_len, inner_len, False
    # EAST
    return room_length - t / 2.0, room_width / 2.0, t, inner_len, inner_len, False


def _opening_bounds_on_wall(
    side: WallSide,
    room_length: float,
    room_width: float,
    t: float,
    offset_m: float,
    opening_w: float,
    opening_h: float,
    sill_h: float,
    wall_height: float,
    tol: float,
) -> tuple[float, float, float, float, float, float]:
    """Validate opening containment and return (cx, cy, cz, sx, sy, sz) for boolean cutter."""
    if opening_w <= tol or opening_h <= tol:
        raise GeometryValidationError("Opening width and height must be positive")
    if sill_h < -tol:
        raise GeometryValidationError(f"Opening sill height cannot be negative: {sill_h}")

    if side in (WallSide.SOUTH, WallSide.NORTH):
        min_off = t
        max_end = room_length - t
        if offset_m < min_off - tol or (offset_m + opening_w) > max_end + tol:
            raise GeometryValidationError(
                f"Opening on {side.value} wall (offset={offset_m:.3f}m, width={opening_w:.3f}m) "
                f"exceeds clear wall span [{min_off:.3f}m, {max_end:.3f}m]"
            )
        cx = offset_m + opening_w / 2.0
        cy = (t / 2.0) if side == WallSide.SOUTH else (room_width - t / 2.0)
        sx = opening_w
        sy = t + 0.02  # slight overcut ensures clean B-Rep face penetration
    else:
        inner_len = room_width - 2.0 * t
        if offset_m < -tol or (offset_m + opening_w) > inner_len + tol:
            raise GeometryValidationError(
                f"Opening on {side.value} wall (offset={offset_m:.3f}m, width={opening_w:.3f}m) "
                f"exceeds clear wall span [0.000m, {inner_len:.3f}m]"
            )
        cx = (t / 2.0) if side == WallSide.WEST else (room_length - t / 2.0)
        cy = t + offset_m + opening_w / 2.0
        sx = t + 0.02
        sy = opening_w

    if sill_h + opening_h > wall_height - 0.02 + tol:
        raise GeometryValidationError(
            f"Opening top ({sill_h + opening_h:.3f}m) leaves insufficient lintel below wall height ({wall_height:.3f}m)"
        )

    cz = sill_h + opening_h / 2.0
    return cx, cy, cz, sx, sy, opening_h


class ParametricGeometryEngine:
    """Deterministic OCCT/build123d geometry builder and validator."""

    def __init__(self, tolerance_m: float = 1e-6) -> None:
        self.tolerance_m = tolerance_m

    def build_and_validate(
        self,
        *,
        project_id: str,
        revision: int,
        author: str,
        room_spec: dict[str, Any],
        openings: list[dict[str, Any]],
        existing_elements: list[ElementRecord] | None = None,
        linear_deflection: float = 0.01,
        angular_deflection: float = 0.25,
    ) -> GeometryBuildResult:
        """Build all B-Rep solids from parametric specs, validate, and export GLB."""
        length = float(room_spec["length_m"])
        width = float(room_spec["width_m"])
        height = float(room_spec["height_m"])
        t = float(room_spec["wall_thickness_m"])
        slab_t = float(room_spec["slab_thickness_m"])

        if length <= 2.0 * t + 0.2 or width <= 2.0 * t + 0.2:
            raise GeometryValidationError(
                f"Room dimensions ({length}m x {width}m) too small for wall thickness {t}m"
            )
        if height <= 0.5 or t <= 0.02 or slab_t <= 0.02:
            raise GeometryValidationError("Wall height, wall thickness, and slab thickness must exceed minimum bounds")

        id_by_key: dict[str, str] = {}
        mat_by_key: dict[str, MaterialSpec] = {}
        approval_by_key: dict[str, ApprovalStatus] = {}
        if existing_elements:
            for el in existing_elements:
                key = el.properties.get("stable_key", el.name)
                id_by_key[key] = el.id
                mat_by_key[key] = el.material
                approval_by_key[key] = el.approval_status

        elements: list[ElementRecord] = []
        scene = trimesh.Scene()
        total_vol = 0.0
        validation_msgs: list[str] = []

        # 1. Floor Slab (Z in [-slab_t, 0])
        slab_solid = _make_box_solid(length / 2.0, width / 2.0, -slab_t / 2.0, length, width, slab_t)
        if not slab_solid.is_valid():
            raise GeometryValidationError("Floor slab B-Rep failed OCCT validity check")

        slab_key = "floor_slab"
        slab_mat = mat_by_key.get(
            slab_key,
            MaterialSpec(
                name=room_spec.get("floor_material", "concrete_slab"),
                category="slab",
                color_hex=room_spec.get("floor_color_hex", "#9ea3a8"),
                provenance=DataProvenance.PROPOSED_DESIGN,
            ),
        )
        slab_vol = float(slab_solid.volume)
        total_vol += slab_vol

        slab_rec = ElementRecord(
            **({"id": id_by_key[slab_key]} if slab_key in id_by_key else {}),
            project_id=project_id,
            type=ElementType.SLAB,
            name="Floor Slab",
            geometry_params={"cx": length / 2.0, "cy": width / 2.0, "cz": -slab_t / 2.0},
            dimensions_m={"length": length, "width": width, "thickness": slab_t, "volume_m3": round(slab_vol, 6)},
            properties={"stable_key": slab_key, "room_name": room_spec.get("room_name", "Room 1")},
            relationships={},
            material=slab_mat,
            revision=revision,
            author=author,
            approval_status=approval_by_key.get(slab_key, ApprovalStatus.PROPOSED),
            provenance=DataProvenance.PROPOSED_DESIGN,
        )
        elements.append(slab_rec)
        scene.add_geometry(
            _solid_to_trimesh(slab_solid, linear_deflection, angular_deflection, _hex_to_rgba(slab_mat.color_hex)),
            node_name=slab_rec.id,
            geom_name=slab_rec.id,
        )

        # Group openings by wall side and check 2D elevation overlaps via Shapely
        openings_by_side: dict[WallSide, list[dict[str, Any]]] = {s: [] for s in WallSide}
        for op in openings:
            side = WallSide(op["wall_side"])
            openings_by_side[side].append(op)

        for side, side_ops in openings_by_side.items():
            elev_boxes = []
            for op in side_ops:
                off = float(op["offset_from_start_m"])
                ow = float(op["width_m"])
                oh = float(op["height_m"])
                sh = float(op.get("sill_height_m", 0.0))
                b = shapely_box(off, sh, off + ow, sh + oh)
                for prev_label, prev_b in elev_boxes:
                    if b.intersects(prev_b) and b.intersection(prev_b).area > self.tolerance_m:
                        raise GeometryValidationError(
                            f"Openings '{op.get('label')}' and '{prev_label}' overlap on {side.value} wall"
                        )
                elev_boxes.append((op.get("label", "opening"), b))

        # 2. Four Perimeter Walls + Boolean Opening Cutouts
        for side in (WallSide.SOUTH, WallSide.NORTH, WallSide.WEST, WallSide.EAST):
            cx, cy, sx, sy, span_len, _ = _wall_span_and_origin(side, length, width, t)
            wall_solid = _make_box_solid(cx, cy, height / 2.0, sx, sy, height)

            wall_key = f"wall_{side.value}"
            wall_mat = mat_by_key.get(
                wall_key,
                MaterialSpec(
                    name=room_spec.get("wall_material", "concrete_masonry"),
                    category="wall",
                    color_hex=room_spec.get("wall_color_hex", "#dfd9ce"),
                    provenance=DataProvenance.PROPOSED_DESIGN,
                ),
            )
            wall_rec_id = id_by_key.get(wall_key)

            wall_cutters: list[tuple[dict[str, Any], tuple[float, float, float, float, float, float]]] = []
            for op in openings_by_side[side]:
                bounds = _opening_bounds_on_wall(
                    side=side,
                    room_length=length,
                    room_width=width,
                    t=t,
                    offset_m=float(op["offset_from_start_m"]),
                    opening_w=float(op["width_m"]),
                    opening_h=float(op["height_m"]),
                    sill_h=float(op.get("sill_height_m", 0.0)),
                    wall_height=height,
                    tol=self.tolerance_m,
                )
                ocx, ocy, ocz, osx, osy, osz = bounds
                cutter = _make_box_solid(ocx, ocy, ocz, osx, osy, osz)
                wall_solid = Solid((wall_solid - cutter).wrapped)
                wall_cutters.append((op, bounds))

            if not wall_solid.is_valid():
                raise GeometryValidationError(f"Wall '{side.value}' failed OCCT B-Rep validity after boolean cut")

            wall_vol = float(wall_solid.volume)
            if wall_vol <= 0:
                raise GeometryValidationError(f"Wall '{side.value}' has non-positive volume")
            total_vol += wall_vol

            wall_rec = ElementRecord(
                **({"id": wall_rec_id} if wall_rec_id else {}),
                project_id=project_id,
                type=ElementType.WALL,
                name=f"{side.value.title()} Wall",
                geometry_params={"side": side.value, "cx": cx, "cy": cy, "cz": height / 2.0},
                dimensions_m={
                    "length": round(span_len, 6),
                    "thickness": round(t, 6),
                    "height": round(height, 6),
                    "volume_m3": round(wall_vol, 6),
                },
                properties={"stable_key": wall_key, "side": side.value},
                relationships={"host_slab": slab_rec.id},
                material=wall_mat,
                revision=revision,
                author=author,
                approval_status=approval_by_key.get(wall_key, ApprovalStatus.PROPOSED),
                provenance=DataProvenance.PROPOSED_DESIGN,
            )
            elements.append(wall_rec)
            scene.add_geometry(
                _solid_to_trimesh(wall_solid, linear_deflection, angular_deflection, _hex_to_rgba(wall_mat.color_hex)),
                node_name=wall_rec.id,
                geom_name=wall_rec.id,
            )

            # 3. Represent Opening Elements (thin clickable leaf/glazing panel inside cutout)
            for idx, (op, bounds) in enumerate(wall_cutters):
                ocx, ocy, ocz, osx, osy, osz = bounds
                op_kind = op["opening_kind"]
                op_id = op.get("id")
                op_key = op_id or f"{side.value}_{op_kind}_{idx}"
                panel_thickness = min(0.05, t * 0.4)
                panel_sx = osx if side in (WallSide.SOUTH, WallSide.NORTH) else panel_thickness
                panel_sy = panel_thickness if side in (WallSide.SOUTH, WallSide.NORTH) else osy
                panel_solid = _make_box_solid(ocx, ocy, ocz, panel_sx, panel_sy, osz)
                if not panel_solid.is_valid():
                    raise GeometryValidationError(f"Opening panel '{op.get('label')}' invalid B-Rep")

                default_color = "#8b5a2b" if op_kind == "door" else "#7ec8e3"
                default_alpha = 255 if op_kind == "door" else 170
                op_mat = mat_by_key.get(
                    op_key,
                    MaterialSpec(
                        name=op.get("material_name", "timber_door" if op_kind == "door" else "clear_glass"),
                        category=op_kind,
                        color_hex=op.get("color_hex", default_color),
                        provenance=DataProvenance.PROPOSED_DESIGN,
                    ),
                )
                op_rec = ElementRecord(
                    **({"id": op_id} if op_id else {}),
                    project_id=project_id,
                    type=ElementType.DOOR if op_kind == "door" else ElementType.WINDOW,
                    name=op.get("label", f"{side.value.title()} {op_kind.title()}"),
                    geometry_params={
                        "wall_side": side.value,
                        "offset_from_start_m": float(op["offset_from_start_m"]),
                        "sill_height_m": float(op.get("sill_height_m", 0.0)),
                        "cx": ocx,
                        "cy": ocy,
                        "cz": ocz,
                    },
                    dimensions_m={
                        "width": round(float(op["width_m"]), 6),
                        "height": round(float(op["height_m"]), 6),
                        "thickness": round(panel_thickness, 6),
                    },
                    properties={"stable_key": op_key, "wall_side": side.value},
                    relationships={"host_wall": wall_rec.id},
                    material=op_mat,
                    revision=revision,
                    author=author,
                    approval_status=approval_by_key.get(op_key, ApprovalStatus.PROPOSED),
                    provenance=DataProvenance.PROPOSED_DESIGN,
                )
                elements.append(op_rec)
                scene.add_geometry(
                    _solid_to_trimesh(
                        panel_solid,
                        linear_deflection,
                        angular_deflection,
                        _hex_to_rgba(op_mat.color_hex, default_alpha),
                    ),
                    node_name=op_rec.id,
                    geom_name=op_rec.id,
                )

        glb_bytes = scene.export(file_type="glb")
        if not isinstance(glb_bytes, (bytes, bytearray)) or len(glb_bytes) == 0:
            raise GeometryValidationError("GLB export produced empty output")

        bbox_m = {
            "min": [0.0, 0.0, round(-slab_t, 6)],
            "max": [round(length, 6), round(width, 6), round(height, 6)],
        }
        canonical_state = json.dumps(
            {
                "room_spec": room_spec,
                "openings": sorted(
                    [
                        {
                            "wall_side": o["wall_side"],
                            "opening_kind": o["opening_kind"],
                            "offset_from_start_m": round(float(o["offset_from_start_m"]), 6),
                            "width_m": round(float(o["width_m"]), 6),
                            "height_m": round(float(o["height_m"]), 6),
                            "sill_height_m": round(float(o.get("sill_height_m", 0.0)), 6),
                        }
                        for o in openings
                    ],
                    key=lambda x: (x["wall_side"], x["offset_from_start_m"]),
                ),
                "bbox_m": bbox_m,
                "total_volume_m3": round(total_vol, 6),
            },
            sort_keys=True,
        )
        checksum = hashlib.sha256(canonical_state.encode("utf-8")).hexdigest()
        validation_msgs.append(
            f"All {len(elements)} B-Rep solids passed OCCT is_valid() within {self.tolerance_m}m tolerance."
        )

        return GeometryBuildResult(
            elements=elements,
            glb_bytes=bytes(glb_bytes),
            geometry_checksum=checksum,
            bounding_box_m=bbox_m,
            total_volume_m3=round(total_vol, 6),
            validation_messages=validation_msgs,
        )
