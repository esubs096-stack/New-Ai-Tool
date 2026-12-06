"""Authoritative Versioned Project Store, Revision Events, and Append-Only Audit Log."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    DateTime,
    Float,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from a64.geometry.engine import GeometryBuildResult
from a64.ontology.schemas import (
    ApprovalStatus,
    ElementRecord,
    ProjectStateSnapshot,
    ProjectSummary,
)


class ConflictError(RuntimeError):
    """Raised on optimistic concurrency revision mismatch or duplicate idempotency conflict."""


class NotFoundError(KeyError):
    """Raised when a requested project, revision, or proposal does not exist."""


class Base(DeclarativeBase):
    pass


class ProjectRow(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    current_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default=ApprovalStatus.DRAFT.value)
    room_spec_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    openings_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    elements_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    geometry_checksum: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    bounding_box_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    total_volume_m3: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    glb_path: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RevisionRow(Base):
    __tablename__ = "revisions"
    __table_args__ = (
        UniqueConstraint("project_id", "revision", name="uq_project_revision"),
        UniqueConstraint("project_id", "idempotency_key", name="uq_project_idempotency"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    parent_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_id: Mapped[str] = mapped_column(String(120), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    operations_json: Mapped[str] = mapped_column(Text, nullable=False)
    room_spec_json: Mapped[str] = mapped_column(Text, nullable=False)
    openings_json: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    geometry_checksum: Mapped[str] = mapped_column(String(128), nullable=False)
    glb_path: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ProposalRow(Base):
    __tablename__ = "proposals"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    base_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_id: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    proposal_json: Mapped[str] = mapped_column(Text, nullable=False)
    confirmed_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AuditLogRow(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor_id: Mapped[str] = mapped_column(String(120), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ProjectStore:
    """ACID repository managing authoritative project state, revisions, and audit history."""

    def __init__(self, db_url: str, artifact_dir: Path) -> None:
        self.artifact_dir = artifact_dir
        self.artifact_dir.mkdir(parents=True, exist_ok=True)
        if db_url.startswith("sqlite:///"):
            db_file = Path(db_url.removeprefix("sqlite:///"))
            db_file.parent.mkdir(parents=True, exist_ok=True)

        connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
        self.engine = create_engine(db_url, connect_args=connect_args, future=True)

        if db_url.startswith("sqlite"):
            @event.listens_for(self.engine, "connect")
            def _set_sqlite_pragma(dbapi_conn: Any, _record: Any) -> None:
                cursor = dbapi_conn.cursor()
                cursor.execute("PRAGMA journal_mode=WAL;")
                cursor.execute("PRAGMA foreign_keys=ON;")
                cursor.close()

        Base.metadata.create_all(self.engine)
        self._session_factory = sessionmaker(bind=self.engine, expire_on_commit=False, future=True)

    def dispose(self) -> None:
        self.engine.dispose()

    def append_audit(
        self,
        *,
        project_id: str,
        actor_id: str,
        actor_role: str,
        action: str,
        outcome: str,
        detail: str,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        entry_id = str(uuid4())
        with self._session_factory.begin() as session:
            session.add(
                AuditLogRow(
                    id=entry_id,
                    project_id=project_id,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    action=action,
                    outcome=outcome,
                    detail=detail,
                    metadata_json=json.dumps(metadata or {}, sort_keys=True),
                    created_at=datetime.now(timezone.utc),
                )
            )
        return entry_id

    def create_project(self, name: str, actor_id: str, actor_role: str) -> ProjectSummary:
        now = datetime.now(timezone.utc)
        pid = str(uuid4())
        row = ProjectRow(
            id=pid,
            name=name.strip(),
            current_revision=0,
            approval_status=ApprovalStatus.DRAFT.value,
            created_at=now,
            updated_at=now,
        )
        with self._session_factory.begin() as session:
            session.add(row)
            session.add(
                AuditLogRow(
                    id=str(uuid4()),
                    project_id=pid,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    action="create_project",
                    outcome="success",
                    detail=f"Created project '{row.name}'",
                    metadata_json="{}",
                    created_at=now,
                )
            )
        return ProjectSummary(
            id=row.id,
            name=row.name,
            current_revision=row.current_revision,
            approval_status=ApprovalStatus(row.approval_status),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def get_project_parametric_state(self, project_id: str) -> tuple[ProjectSummary, dict[str, Any], list[dict[str, Any]], list[ElementRecord]]:
        with self._session_factory() as session:
            row = session.get(ProjectRow, project_id)
            if row is None:
                raise NotFoundError(f"Project '{project_id}' not found")
            summary = ProjectSummary(
                id=row.id,
                name=row.name,
                current_revision=row.current_revision,
                approval_status=ApprovalStatus(row.approval_status),
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
            room_spec = json.loads(row.room_spec_json)
            openings = json.loads(row.openings_json)
            elements = [ElementRecord.model_validate(item) for item in json.loads(row.elements_json)]
            return summary, room_spec, openings, elements

    def save_proposal(self, *, proposal_id: str, project_id: str, base_revision: int, actor_id: str, status: str, proposal_dict: dict[str, Any]) -> None:
        with self._session_factory.begin() as session:
            session.add(
                ProposalRow(
                    id=proposal_id,
                    project_id=project_id,
                    base_revision=base_revision,
                    actor_id=actor_id,
                    status=status,
                    proposal_json=json.dumps(proposal_dict),
                    created_at=datetime.now(timezone.utc),
                )
            )

    def get_proposal(self, project_id: str, proposal_id: str) -> tuple[dict[str, Any], int | None]:
        with self._session_factory() as session:
            row = session.get(ProposalRow, proposal_id)
            if row is None or row.project_id != project_id:
                raise NotFoundError(f"Proposal '{proposal_id}' not found for project '{project_id}'")
            return json.loads(row.proposal_json), row.confirmed_revision

    def commit_revision(
        self,
        *,
        project_id: str,
        expected_revision: int,
        actor_id: str,
        actor_role: str,
        idempotency_key: str,
        operations_payload: list[dict[str, Any]],
        room_spec: dict[str, Any],
        openings: list[dict[str, Any]],
        build_result: GeometryBuildResult,
        proposal_id: str | None = None,
    ) -> ProjectStateSnapshot:
        """Atomically persist a validated revision, GLB artifact, and audit record."""
        now = datetime.now(timezone.utc)

        with self._session_factory.begin() as session:
            existing_idem = session.execute(
                select(RevisionRow).where(
                    RevisionRow.project_id == project_id,
                    RevisionRow.idempotency_key == idempotency_key,
                )
            ).scalar_one_or_none()
            if existing_idem is not None:
                return ProjectStateSnapshot.model_validate(json.loads(existing_idem.snapshot_json))

            proj = session.get(ProjectRow, project_id)
            if proj is None:
                raise NotFoundError(f"Project '{project_id}' not found")
            if proj.current_revision != expected_revision:
                raise ConflictError(
                    f"Optimistic concurrency conflict: expected revision {expected_revision}, "
                    f"current revision is {proj.current_revision}"
                )

            new_rev = expected_revision + 1
            proj_art_dir = self.artifact_dir / project_id
            proj_art_dir.mkdir(parents=True, exist_ok=True)
            glb_file = proj_art_dir / f"rev_{new_rev}.glb"
            glb_file.write_bytes(build_result.glb_bytes)

            # Approved projects transition to PROPOSED on new edit without erasing approved history
            new_approval_status = ApprovalStatus.PROPOSED
            summary = ProjectSummary(
                id=proj.id,
                name=proj.name,
                current_revision=new_rev,
                approval_status=new_approval_status,
                created_at=proj.created_at,
                updated_at=now,
            )
            snapshot = ProjectStateSnapshot(
                project=summary,
                elements=build_result.elements,
                geometry_checksum=build_result.geometry_checksum,
                bounding_box_m=build_result.bounding_box_m,
                total_volume_m3=build_result.total_volume_m3,
                validation_passed=True,
                validation_messages=build_result.validation_messages,
            )

            snapshot_json = snapshot.model_dump_json()
            room_spec_json = json.dumps(room_spec, sort_keys=True)
            openings_json = json.dumps(openings, sort_keys=True)
            elements_json = json.dumps([el.model_dump(mode="json") for el in build_result.elements])

            proj.current_revision = new_rev
            proj.approval_status = new_approval_status.value
            proj.room_spec_json = room_spec_json
            proj.openings_json = openings_json
            proj.elements_json = elements_json
            proj.geometry_checksum = build_result.geometry_checksum
            proj.bounding_box_json = json.dumps(build_result.bounding_box_m, sort_keys=True)
            proj.total_volume_m3 = build_result.total_volume_m3
            proj.glb_path = str(glb_file)
            proj.updated_at = now

            session.add(
                RevisionRow(
                    id=str(uuid4()),
                    project_id=project_id,
                    revision=new_rev,
                    parent_revision=expected_revision,
                    actor_id=actor_id,
                    idempotency_key=idempotency_key,
                    operations_json=json.dumps(operations_payload),
                    room_spec_json=room_spec_json,
                    openings_json=openings_json,
                    snapshot_json=snapshot_json,
                    geometry_checksum=build_result.geometry_checksum,
                    glb_path=str(glb_file),
                    created_at=now,
                )
            )
            if proposal_id:
                prop_row = session.get(ProposalRow, proposal_id)
                if prop_row is not None:
                    prop_row.status = "confirmed"
                    prop_row.confirmed_revision = new_rev

            session.add(
                AuditLogRow(
                    id=str(uuid4()),
                    project_id=project_id,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    action="commit_revision",
                    outcome="success",
                    detail=f"Committed revision {new_rev} (checksum={build_result.geometry_checksum[:12]})",
                    metadata_json=json.dumps({"revision": new_rev, "proposal_id": proposal_id}),
                    created_at=now,
                )
            )
            return snapshot

    def get_snapshot(self, project_id: str, revision: int | None = None) -> tuple[ProjectStateSnapshot, dict[str, Any], list[dict[str, Any]], Path | None]:
        with self._session_factory() as session:
            proj = session.get(ProjectRow, project_id)
            if proj is None:
                raise NotFoundError(f"Project '{project_id}' not found")
            target_rev = proj.current_revision if revision is None else revision
            if target_rev == 0:
                summary = ProjectSummary(
                    id=proj.id,
                    name=proj.name,
                    current_revision=0,
                    approval_status=ApprovalStatus(proj.approval_status),
                    created_at=proj.created_at,
                    updated_at=proj.updated_at,
                )
                empty = ProjectStateSnapshot(
                    project=summary,
                    elements=[],
                    geometry_checksum="",
                    bounding_box_m={"min": [0.0, 0.0, 0.0], "max": [0.0, 0.0, 0.0]},
                    total_volume_m3=0.0,
                    validation_passed=True,
                    validation_messages=["Empty draft project (revision 0)"],
                )
                return empty, {}, [], None

            rev_row = session.execute(
                select(RevisionRow).where(
                    RevisionRow.project_id == project_id,
                    RevisionRow.revision == target_rev,
                )
            ).scalar_one_or_none()
            if rev_row is None:
                raise NotFoundError(f"Revision {target_rev} not found for project '{project_id}'")

            snapshot = ProjectStateSnapshot.model_validate(json.loads(rev_row.snapshot_json))
            return (
                snapshot,
                json.loads(rev_row.room_spec_json),
                json.loads(rev_row.openings_json),
                Path(rev_row.glb_path),
            )

    def approve_revision(self, project_id: str, revision: int, actor_id: str, actor_role: str) -> ProjectSummary:
        now = datetime.now(timezone.utc)
        with self._session_factory.begin() as session:
            proj = session.get(ProjectRow, project_id)
            if proj is None:
                raise NotFoundError(f"Project '{project_id}' not found")
            if proj.current_revision != revision or revision < 1:
                raise ConflictError(f"Only current non-zero revision ({proj.current_revision}) can be approved")
            proj.approval_status = ApprovalStatus.APPROVED.value
            proj.updated_at = now
            session.add(
                AuditLogRow(
                    id=str(uuid4()),
                    project_id=project_id,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    action="approve_revision",
                    outcome="success",
                    detail=f"Approved revision {revision}",
                    metadata_json=json.dumps({"revision": revision}),
                    created_at=now,
                )
            )
            return ProjectSummary(
                id=proj.id,
                name=proj.name,
                current_revision=proj.current_revision,
                approval_status=ApprovalStatus.APPROVED,
                created_at=proj.created_at,
                updated_at=proj.updated_at,
            )

    def list_audit_logs(self, project_id: str) -> list[dict[str, Any]]:
        with self._session_factory() as session:
            rows = session.execute(
                select(AuditLogRow).where(AuditLogRow.project_id == project_id).order_by(AuditLogRow.created_at.asc())
            ).scalars().all()
            return [
                {
                    "id": r.id,
                    "project_id": r.project_id,
                    "actor_id": r.actor_id,
                    "actor_role": r.actor_role,
                    "action": r.action,
                    "outcome": r.outcome,
                    "detail": r.detail,
                    "metadata": json.loads(r.metadata_json),
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]
