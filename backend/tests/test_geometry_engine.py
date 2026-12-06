"""Tests for deterministic build123d/OCCT B-Rep Geometry Engine (TC-T0-04, TC-T0-05)."""

import io

import pytest
import trimesh

from a64.geometry.engine import GeometryValidationError, ParametricGeometryEngine


def _sample_room() -> dict:
    return {
        "room_name": "Living Room",
        "length_m": 6.0,
        "width_m": 4.0,
        "height_m": 3.0,
        "wall_thickness_m": 0.2,
        "slab_thickness_m": 0.15,
        "wall_material": "concrete_masonry",
        "floor_material": "concrete_slab",
    }


def test_build_valid_room_with_door_and_window_exports_glb() -> None:
    engine = ParametricGeometryEngine(tolerance_m=1e-6)
    res = engine.build_and_validate(
        project_id="proj-1",
        revision=1,
        author="architect",
        room_spec=_sample_room(),
        openings=[
            {
                "wall_side": "south",
                "opening_kind": "door",
                "offset_from_start_m": 2.5,
                "width_m": 1.0,
                "height_m": 2.1,
                "sill_height_m": 0.0,
                "label": "Main Door",
            },
            {
                "wall_side": "east",
                "opening_kind": "window",
                "offset_from_start_m": 1.0,
                "width_m": 1.2,
                "height_m": 1.2,
                "sill_height_m": 0.9,
                "label": "East Window",
            },
        ],
    )
    # 1 slab + 4 walls + 1 door + 1 window = 7 elements
    assert len(res.elements) == 7
    assert res.bounding_box_m == {"min": [0.0, 0.0, -0.15], "max": [6.0, 4.0, 3.0]}
    assert res.total_volume_m3 > 0
    assert len(res.glb_bytes) > 100

    loaded = trimesh.load(io.BytesIO(res.glb_bytes), file_type="glb")
    assert isinstance(loaded, trimesh.Scene)
    for el in res.elements:
        assert el.id in loaded.graph.nodes_geometry


def test_reject_door_exceeding_wall_span() -> None:
    engine = ParametricGeometryEngine(tolerance_m=1e-6)
    with pytest.raises(GeometryValidationError, match="exceeds clear wall span"):
        engine.build_and_validate(
            project_id="proj-1",
            revision=1,
            author="architect",
            room_spec=_sample_room(),
            openings=[
                {
                    "wall_side": "south",
                    "opening_kind": "door",
                    "offset_from_start_m": 0.5,
                    "width_m": 6.5,
                    "height_m": 2.1,
                    "sill_height_m": 0.0,
                    "label": "Oversized Door",
                }
            ],
        )


def test_reject_overlapping_openings_on_same_wall() -> None:
    engine = ParametricGeometryEngine(tolerance_m=1e-6)
    with pytest.raises(GeometryValidationError, match="overlap"):
        engine.build_and_validate(
            project_id="proj-1",
            revision=1,
            author="architect",
            room_spec=_sample_room(),
            openings=[
                {
                    "wall_side": "south",
                    "opening_kind": "door",
                    "offset_from_start_m": 1.5,
                    "width_m": 1.0,
                    "height_m": 2.1,
                    "sill_height_m": 0.0,
                    "label": "Door A",
                },
                {
                    "wall_side": "south",
                    "opening_kind": "window",
                    "offset_from_start_m": 2.0,
                    "width_m": 1.2,
                    "height_m": 1.2,
                    "sill_height_m": 0.9,
                    "label": "Window B",
                },
            ],
        )
