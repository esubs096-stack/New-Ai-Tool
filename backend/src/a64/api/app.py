"""FastAPI Modular Monolith REST API for A64 Architect AI (T0 MVP)."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from a64.ai_brain.brain import ArchitecturalBrain, PromptSecurityError, _apply_operations_to_params
from a64.ai_brain.gateway import ModelConfigurationError, ModelGateway, ModelUpstreamError
from a64.config import Settings
from a64.geometry.engine import GeometryValidationError, ParametricGeometryEngine
from a64.infrastructure.resource_governor import ResourceGovernor
from a64.ontology.schemas import DesignOperation, DesignProposal, Role
from a64.ontology.store import ConflictError, NotFoundError, ProjectStore
from a64.security.rbac import (
    AuthenticatedActor,
    AuthenticationError,
    AuthorizationError,
    Permission,
    issue_signed_token,
    require_permission,
    verify_signed_token,
)


class CreateProjectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=1, max_length=160)


class InstructRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    instruction: str = Field(..., min_length=1, max_length=4000)


class StructuredOperationsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operations: list[DesignOperation] = Field(..., min_length=1)


class ConfirmProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(..., ge=0)
    idempotency_key: str = Field(default_factory=lambda: str(uuid4()), min_length=1, max_length=120)


class DevTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str = Field(..., min_length=1, max_length=120)
    role: Role


def _problem(status_code: int, title: str, detail: str, error_code: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "type": f"https://a64.local/errors/{error_code}",
            "title": title,
            "status": status_code,
            "detail": detail,
            "error_code": error_code,
        },
        media_type="application/problem+json",
    )


def create_app(
    *,
    settings: Settings | None = None,
    gateway: ModelGateway | None = None,
) -> FastAPI:
    cfg = settings or Settings.from_env()
    governor = ResourceGovernor()
    hw_caps = governor.probe()
    store = ProjectStore(cfg.db_url, cfg.artifact_dir)
    geom_engine = ParametricGeometryEngine(tolerance_m=cfg.geometry_tolerance_m)
    model_gw = gateway or ModelGateway.from_settings(cfg)
    brain = ArchitecturalBrain(model_gw, geom_engine)

    app = FastAPI(title="A64 Architect AI — T0 MVP API", version="0.1.0")
    app.state.settings = cfg
    app.state.store = store
    app.state.governor = governor
    app.state.hw_caps = hw_caps
    app.state.geom_engine = geom_engine
    app.state.brain = brain

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def get_actor(authorization: str | None = Header(default=None)) -> AuthenticatedActor:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Missing Bearer authentication token")
        token = authorization.removeprefix("Bearer ").strip()
        try:
            return verify_signed_token(token, cfg.auth_signing_secret)
        except AuthenticationError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    @app.exception_handler(AuthorizationError)
    async def _authz_handler(_req: Request, exc: AuthorizationError) -> JSONResponse:
        return _problem(403, "Forbidden", str(exc), "rbac_forbidden")

    @app.exception_handler(NotFoundError)
    async def _not_found_handler(_req: Request, exc: NotFoundError) -> JSONResponse:
        return _problem(404, "Not Found", str(exc), "resource_not_found")

    @app.exception_handler(ConflictError)
    async def _conflict_handler(_req: Request, exc: ConflictError) -> JSONResponse:
        return _problem(409, "Revision Conflict", str(exc), "revision_conflict")

    @app.exception_handler(GeometryValidationError)
    async def _geom_handler(_req: Request, exc: GeometryValidationError) -> JSONResponse:
        return _problem(422, "Geometry Validation Failed", str(exc), "geometry_invalid")

    @app.exception_handler(PromptSecurityError)
    async def _sec_handler(_req: Request, exc: PromptSecurityError) -> JSONResponse:
        return _problem(400, "Prompt Rejected", str(exc), "prompt_security_violation")

    @app.exception_handler(ModelConfigurationError)
    async def _cfg_handler(_req: Request, exc: ModelConfigurationError) -> JSONResponse:
        return _problem(503, "Model Provider Unconfigured", str(exc), "model_configuration_required")

    @app.exception_handler(ModelUpstreamError)
    async def _upstream_handler(_req: Request, exc: ModelUpstreamError) -> JSONResponse:
        return _problem(502, "Model Upstream Error", str(exc), "model_upstream_error")

    @app.get("/api/v1/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "tier": "T0",
            "llm_provider": model_gw.provider_name,
            "llm_configured": bool(cfg.llm_api_key) or cfg.llm_provider == "local_openai",
            "hardware_profile": app.state.hw_caps.profile_name,
        }

    @app.get("/api/v1/system/hardware")
    def system_hardware() -> dict[str, Any]:
        caps = governor.probe()
        app.state.hw_caps = caps
        return caps.to_dict()

    @app.get("/api/v1/system/licenses")
    def system_licenses() -> dict[str, Any]:
        return {
            "policy": "MIT, Apache-2.0, BSD, and compliant LGPL only; GPL/AGPL excluded.",
            "notices": [
                {
                    "component": "build123d",
                    "license": "Apache-2.0",
                },
                {
                    "component": "cadquery-ocp-novtk / Open CASCADE Technology (OCCT)",
                    "license": "LGPL-2.1 with Open CASCADE Exception v1.0",
                    "acknowledgment": (
                        "This software makes use of Open CASCADE Technology (OCCT) via cadquery-ocp-novtk "
                        "under LGPL-2.1 with the Open CASCADE Exception."
                    ),
                },
                {
                    "component": "Three.js / FastAPI / Pydantic / SQLAlchemy / Trimesh",
                    "license": "MIT",
                },
                {
                    "component": "Shapely",
                    "license": "BSD-3-Clause (GEOS LGPL-2.1)",
                },
            ],
        }

    @app.post("/api/v1/auth/token")
    def issue_token(req: DevTokenRequest) -> dict[str, str]:
        """Issue signed session token for local T0 development & automated tests."""
        token = issue_signed_token(req.user_id, req.role, cfg.auth_signing_secret)
        return {"access_token": token, "token_type": "bearer", "role": req.role.value}

    @app.post("/api/v1/projects", status_code=status.HTTP_201_CREATED)
    def create_project(req: CreateProjectRequest, actor: AuthenticatedActor = Depends(get_actor)) -> dict[str, Any]:
        require_permission(actor, Permission.EDIT)
        summary = store.create_project(req.name, actor.user_id, actor.role.value)
        return summary.model_dump(mode="json")

    @app.get("/api/v1/projects/{project_id}")
    def get_project(
        project_id: str,
        revision: int | None = None,
        actor: AuthenticatedActor = Depends(get_actor),
    ) -> dict[str, Any]:
        require_permission(actor, Permission.VIEW)
        snapshot, _room, _openings, _glb = store.get_snapshot(project_id, revision=revision)
        return snapshot.model_dump(mode="json")

    @app.get("/api/v1/projects/{project_id}/model.glb")
    def get_model_glb(
        project_id: str,
        revision: int | None = None,
        actor: AuthenticatedActor = Depends(get_actor),
    ) -> Response:
        require_permission(actor, Permission.VIEW)
        _snapshot, _room, _openings, glb_path = store.get_snapshot(project_id, revision=revision)
        if glb_path is None or not glb_path.exists():
            raise NotFoundError(f"No 3D model artifact exists yet for project '{project_id}'")
        return Response(content=glb_path.read_bytes(), media_type="model/gltf-binary")

    @app.post("/api/v1/projects/{project_id}/instruct")
    async def instruct_project(
        project_id: str,
        req: InstructRequest,
        actor: AuthenticatedActor = Depends(get_actor),
    ) -> dict[str, Any]:
        try:
            require_permission(actor, Permission.EDIT)
        except AuthorizationError:
            store.append_audit(
                project_id=project_id,
                actor_id=actor.user_id,
                actor_role=actor.role.value,
                action="instruct_project",
                outcome="denied",
                detail="RBAC denied natural-language edit instruction",
            )
            raise

        summary, room_spec, openings, elements = store.get_project_parametric_state(project_id)
        try:
            proposal, preview, next_room, next_openings = await brain.plan_from_instruction(
                project_id=project_id,
                base_revision=summary.current_revision,
                instruction=req.instruction,
                room_spec=room_spec,
                openings=openings,
                elements=elements,
            )
        except (PromptSecurityError, GeometryValidationError, ValueError) as exc:
            store.append_audit(
                project_id=project_id,
                actor_id=actor.user_id,
                actor_role=actor.role.value,
                action="instruct_project",
                outcome="rejected",
                detail=str(exc),
            )
            if isinstance(exc, (PromptSecurityError, GeometryValidationError)):
                raise
            raise GeometryValidationError(str(exc)) from exc

        proposal_payload = proposal.model_dump(mode="json")
        proposal_payload["_next_room_spec"] = next_room
        proposal_payload["_next_openings"] = next_openings
        store.save_proposal(
            proposal_id=proposal.proposal_id,
            project_id=project_id,
            base_revision=summary.current_revision,
            actor_id=actor.user_id,
            status=proposal.status,
            proposal_dict=proposal_payload,
        )
        store.append_audit(
            project_id=project_id,
            actor_id=actor.user_id,
            actor_role=actor.role.value,
            action="instruct_project",
            outcome=proposal.status,
            detail=proposal.explanation,
            metadata={"proposal_id": proposal.proposal_id, "model_source": proposal.model_source},
        )

        resp: dict[str, Any] = {"proposal": proposal.model_dump(mode="json")}
        if preview is not None:
            resp["preview"] = {
                "bounding_box_m": preview.bounding_box_m,
                "total_volume_m3": preview.total_volume_m3,
                "geometry_checksum": preview.geometry_checksum,
                "element_count": len(preview.elements),
                "validation_messages": preview.validation_messages,
            }
        return resp

    @app.post("/api/v1/projects/{project_id}/operations/preview")
    def preview_operations(
        project_id: str,
        req: StructuredOperationsRequest,
        actor: AuthenticatedActor = Depends(get_actor),
    ) -> dict[str, Any]:
        require_permission(actor, Permission.EDIT)
        summary, room_spec, openings, elements = store.get_project_parametric_state(project_id)
        caps = app.state.hw_caps
        proposal, preview, next_room, next_openings = brain.preview_structured_operations(
            project_id=project_id,
            base_revision=summary.current_revision,
            operations=req.operations,
            room_spec=room_spec,
            openings=openings,
            elements=elements,
            linear_deflection=caps.mesh_linear_deflection,
            angular_deflection=caps.mesh_angular_deflection,
        )
        proposal_payload = proposal.model_dump(mode="json")
        proposal_payload["_next_room_spec"] = next_room
        proposal_payload["_next_openings"] = next_openings
        store.save_proposal(
            proposal_id=proposal.proposal_id,
            project_id=project_id,
            base_revision=summary.current_revision,
            actor_id=actor.user_id,
            status=proposal.status,
            proposal_dict=proposal_payload,
        )
        return {
            "proposal": proposal.model_dump(mode="json"),
            "preview": {
                "bounding_box_m": preview.bounding_box_m,
                "total_volume_m3": preview.total_volume_m3,
                "geometry_checksum": preview.geometry_checksum,
                "element_count": len(preview.elements),
                "validation_messages": preview.validation_messages,
            },
        }

    @app.post("/api/v1/projects/{project_id}/proposals/{proposal_id}/confirm")
    def confirm_proposal(
        project_id: str,
        proposal_id: str,
        req: ConfirmProposalRequest,
        actor: AuthenticatedActor = Depends(get_actor),
    ) -> dict[str, Any]:
        try:
            require_permission(actor, Permission.EDIT)
        except AuthorizationError:
            store.append_audit(
                project_id=project_id,
                actor_id=actor.user_id,
                actor_role=actor.role.value,
                action="confirm_proposal",
                outcome="denied",
                detail=f"RBAC denied confirmation of proposal {proposal_id}",
            )
            raise

        raw_prop, confirmed_rev = store.get_proposal(project_id, proposal_id)
        if confirmed_rev is not None:
            snapshot, _, _, _ = store.get_snapshot(project_id, revision=confirmed_rev)
            return snapshot.model_dump(mode="json")

        next_room = raw_prop.pop("_next_room_spec", None)
        next_openings = raw_prop.pop("_next_openings", None)
        proposal = DesignProposal.model_validate(raw_prop)
        if proposal.status != "ready_for_preview" or not proposal.operations:
            raise GeometryValidationError("Cannot confirm a proposal that is not ready_for_preview.")

        summary, cur_room, cur_openings, cur_elements = store.get_project_parametric_state(project_id)
        if next_room is None or next_openings is None:
            next_room, next_openings = _apply_operations_to_params(
                room_spec=cur_room,
                openings=cur_openings,
                operations=proposal.operations,
            )

        caps = app.state.hw_caps
        build_res = geom_engine.build_and_validate(
            project_id=project_id,
            revision=req.expected_revision + 1,
            author=actor.user_id,
            room_spec=next_room,
            openings=next_openings,
            existing_elements=cur_elements,
            linear_deflection=caps.mesh_linear_deflection,
            angular_deflection=caps.mesh_angular_deflection,
        )
        snapshot = store.commit_revision(
            project_id=project_id,
            expected_revision=req.expected_revision,
            actor_id=actor.user_id,
            actor_role=actor.role.value,
            idempotency_key=req.idempotency_key,
            operations_payload=[op.model_dump(mode="json") for op in proposal.operations],
            room_spec=next_room,
            openings=next_openings,
            build_result=build_res,
            proposal_id=proposal_id,
        )
        return snapshot.model_dump(mode="json")

    @app.post("/api/v1/projects/{project_id}/approve")
    def approve_current_revision(
        project_id: str,
        revision: int,
        actor: AuthenticatedActor = Depends(get_actor),
    ) -> dict[str, Any]:
        require_permission(actor, Permission.APPROVE)
        summary = store.approve_revision(project_id, revision, actor.user_id, actor.role.value)
        return summary.model_dump(mode="json")

    @app.get("/api/v1/projects/{project_id}/verify-roundtrip")
    def verify_roundtrip(
        project_id: str,
        revision: int | None = None,
        actor: AuthenticatedActor = Depends(get_actor),
    ) -> dict[str, Any]:
        require_permission(actor, Permission.VIEW)
        snapshot, room_spec, openings, _glb = store.get_snapshot(project_id, revision=revision)
        if snapshot.project.current_revision == 0:
            return {"consistent": True, "revision": 0, "detail": "Empty draft project"}
        caps = app.state.hw_caps
        rebuilt = geom_engine.build_and_validate(
            project_id=project_id,
            revision=snapshot.project.current_revision,
            author="roundtrip_verifier",
            room_spec=room_spec,
            openings=openings,
            existing_elements=snapshot.elements,
            linear_deflection=caps.mesh_linear_deflection,
            angular_deflection=caps.mesh_angular_deflection,
        )
        vol_delta = abs(rebuilt.total_volume_m3 - snapshot.total_volume_m3)
        checksum_match = rebuilt.geometry_checksum == snapshot.geometry_checksum
        consistent = checksum_match and vol_delta <= cfg.geometry_tolerance_m
        return {
            "consistent": consistent,
            "revision": snapshot.project.current_revision,
            "checksum_match": checksum_match,
            "volume_delta_m3": vol_delta,
            "tolerance_m": cfg.geometry_tolerance_m,
            "element_count": len(snapshot.elements),
        }

    @app.get("/api/v1/projects/{project_id}/audit")
    def get_audit(project_id: str, actor: AuthenticatedActor = Depends(get_actor)) -> dict[str, Any]:
        require_permission(actor, Permission.VIEW)
        return {"project_id": project_id, "entries": store.list_audit_logs(project_id)}

    return app
