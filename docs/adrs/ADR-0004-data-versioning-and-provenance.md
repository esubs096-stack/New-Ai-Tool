# ADR-0004: Authoritative Project Data, Versioning, Provenance, and Audit Log

- **Status:** Accepted (Phase 1 Baseline)
- **Date:** 2026-12-06
- **Tier Scope:** T0–T3

## Context
Every component must carry a persistent unique ID, project ID, type, geometry, dimensions, properties, relationships, material, revision, author, timestamp, approval status, and provenance. Approved revisions must never be silently overwritten, and save/retrieve round-trips must be verifiable within stated tolerance.

## Decision
1. **Dual-Layer Persistence:**
   - **Versioned Snapshots + Operation Log:** Every state-changing mutation executes inside a single ACID transaction that appends an immutable `RevisionEvent` (with `revision_id`, `parent_revision_id`, `actor_id`, `operation_payload`, `idempotency_key`, `timestamp_utc`) and stores the resulting normalized entity graph (`Project`, `Site`, `Building`, `Floor`, `Space`, `Element`, `Material`, `ApprovalRecord`).
   - **Append-Only Audit Log:** Records every read-sensitive export, auth check failure, AI prompt/tool proposal, approval decision, and state mutation.
2. **Mandatory Provenance Enum:** Every numeric property, dimension, material, or telemetry attribute carries a `DataProvenance` tag from the exact 11-value vocabulary in Section 2 (`verified_measurement`, `as_built`, `as_designed`, `approved_design`, `proposed_design`, `assumption`, `estimate`, `simulation`, `ai_prediction`, `historical`, `unverified`).
3. **Optimistic Concurrency & Approval Lock:** Mutations require `expected_revision_id`. Elements or revisions marked `approved_design` cannot be mutated in place; edits create a new `proposed_design` branch/revision requiring explicit approval.

## Consequences
- **Positive:** Guarantees full auditability, deterministic rollback, and zero silent overwrites of approved work.
- **Negative / Risks:** Snapshot + event storage grows linearly with edits; mitigated by storing parametric specs in DB and caching derived glTF meshes in content-addressed blob storage.
