# ADR-0001: Core Technology Stack & Modular Monolith Architecture

- **Status:** Accepted (Phase 1 Baseline)
- **Date:** 2026-12-06
- **Tier Scope:** T0–T3
- **Deciders:** A64 Lead Engineering Team

## Context
A64 Architect AI requires deterministic CAD/BIM geometry, real AI tool orchestration, strict RBAC/security boundaries, an interactive 3D client, and eventual digital-twin/IoT/spatial extensions. The available local development environment runs Windows with Python 3.14.3, Node.js v24.19.0, and pnpm 12.10.1.

## Decision
1. **Backend:** Python 3.14 (`FastAPI`, `Pydantic v2`, `SQLAlchemy`) structured as a **modular monolith** with strict internal package boundaries (`ai_brain`, `ontology`, `geometry`, `interop`, `engineering`, `security`).
2. **Frontend / 3D Viewer:** TypeScript + `React` + `Three.js` (`@react-three/fiber` or direct `three` wrapper) served as a web/desktop UI.
3. **Persistence (T0 → T1+):** SQLite with WAL mode and SQL migrations (`Alembic`) for T0 local single-node verification, cleanly abstracted behind repository interfaces to promote to PostgreSQL 16+ in T1/T2 multi-user deployments.
4. **Defer Microservices:** Do not split into separate network services until T2/T3 workloads require isolation (e.g., GPU model serving, sandboxed CAD/PDF parsers, or edge IoT gateways).

## Consequences
- **Positive:** Single-process transactional consistency for T0–T1; zero network serialization overhead between Ontology and Geometry; native access to `build123d` and `IfcOpenShell` in Python 3.14; rapid local testing.
- **Negative / Risks:** Heavy C++ geometry operations must run in bounded worker pools/subprocesses so they do not block the async FastAPI event loop or expose the main process to malformed file parser crashes (mitigated by sandboxed subprocess workers for untrusted T1+ imports).
- **Alternatives Rejected:**
  - *Node.js/TypeScript-only backend:* Lacks mature native OpenCASCADE / IFC 4.3 bindings (`IfcOpenShell`, `build123d` are Python/C++).
  - *Immediate microservices:* Violates Section 2 ("Avoid unnecessary microservices") and complicates T0 atomic save/retrieve/rollback transactions.

## Approved Decisions Addendum (2026-12-06)
- **Hardware-Aware Execution:** Paired with [ADR-0005](ADR-0005-hardware-aware-resource-profile.md) after inspecting the host (`i5-1334U`, `15.69 GB RAM`, `Intel Iris Xe`, CPU-only baseline). Worker concurrency and viewer quality adapt dynamically to available RAM/CPU/GPU.

