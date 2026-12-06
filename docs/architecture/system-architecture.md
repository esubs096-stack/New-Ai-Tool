# A64 Architect AI — System Architecture & Responsibility Matrix

**Status:** Draft (Phase 1 Baseline)  
**Author:** Lead Engineering Team  
**Last Updated:** 2026-12-06  

## 1. Architectural Principles

1. **Modular Monolith First (Avoid Unnecessary Microservices):** Core backend modules run in a single deployable Python service (`FastAPI` + typed internal module boundaries) for T0–T1 to minimize operational complexity, serialization overhead, and distributed transaction bugs. Heavy/isolated workloads (e.g., GPU model serving, headless spatial/IoT gateways) split out only when reliability, security, or hardware isolation requires it (Section 2).
2. **Strict Authority Boundaries:** The AI Brain never owns dimensions, geometric validity, structural/engineering calculations, regulatory clauses, or permissions. Deterministic services own geometry, persistence, RBAC, and engineering validation.
3. **Single Source of Truth:** The Ontology & Authoritative Project Data Store (`ProjectState` + versioned revision events) is the sole authoritative source for project entities. Views (3D mesh, 2D drawings, takeoff tables) are derived projections tagged with the source revision ID.
4. **Provenance & Labeling Everywhere:** Every data item carries a classification label (`verified measurement`, `as-built`, `as-designed`, `approved design`, `proposed design`, `assumption`, `estimate`, `simulation`, `AI prediction`, `historical`, or `unverified`).
5. **Security-by-Boundary:** UI, AI inference, tool execution, project data, external integrations, administration, and physical device control are isolated behind backend-enforced RBAC, schema validation, and allowlisted operations.

---

## 2. High-Level System Architecture Diagram

```mermaid
flowchart TB
    subgraph Clients["Client Layer (T0 Desktop/Web, T2 Multi-User, T3 AR/MR/Mobile)"]
        WebUI["Web / Desktop 3D Client (React + Three.js)"]
        MobileUI["Mobile Controller / Preview (T2/T3)"]
        SpatialUI["AR/MR Spatial Client (OpenXR / ARKit / ARCore - T3)"]
    end

    subgraph Edge["API & Security Boundary"]
        Gateway["API Gateway / AuthN & RBAC Middleware / Rate Limiter"]
        WS["WebSocket Collaboration & Twin Sync Hub (T2+)"]
    end

    subgraph Core["Modular Monolith Core (Python 3.14 / FastAPI)"]
        AIBrain["Architectural AI Brain (Intent, Planning, Tool Orchestration)"]
        Ontology["Ontology & Authoritative Data Service"]
        Geom["Deterministic Geometry Engine (build123d / OCCT + Validation)"]
        Interop["BIM / CAD Interoperability (IfcOpenShell, ezdxf, glTF - T1+)"]
        Eng["Predictive, Quantity, Cost & Compliance Engine (T1/T2)"]
        Twin["Digital Twin Core (Versioned State & Provenance - T2)"]
        Collab["Collaboration & Locking Service (T2)"]
        Assist["Autonomous Design Assistant (Permissioned Plans - T2)"]
    end

    subgraph SpatialGateway["Isolated Edge / Hardware Services (T3)"]
        SpatialEng["Spatial Intelligence Engine (MediaPipe / Tracking / Anchors)"]
        BSG["Building Systems Gateway (MQTT / BACnet / Modbus / OPC UA)"]
    end

    subgraph Storage["Persistence & Knowledge Layer"]
        DB[("Authoritative Project DB (SQLite T0 -> PostgreSQL T1+)")]
        ObjStore[("Versioned Blob / Artifact Store (IFC, DXF, PDF, Snapshots)")]
        AuditLog[("Append-Only Audit & Provenance Log")]
        RAG[("Isolated Knowledge & Code Registry (Metadata + Citations)")]
    end

    subgraph Models["Model Serving Layer"]
        LLM["Multimodal / Tool-Calling LLM (Local or Cloud API)"]
        Vision["Specialist Blueprint Vision / OCR Models (T1+)"]
    end

    WebUI <-->|HTTPS / JSON + glTF| Gateway
    MobileUI <-->|HTTPS / WS| Gateway
    SpatialUI <-->|HTTPS / WS| Gateway
    WebUI <-->|WS| WS
    SpatialUI <-->|Local/Edge IPC| SpatialEng

    Gateway --> AIBrain
    Gateway --> Ontology
    Gateway --> Geom
    Gateway --> Interop
    Gateway --> Eng
    Gateway --> Collab
    Gateway --> Assist

    AIBrain <-->|Schema-Validated Tool Calls| Ontology
    AIBrain <-->|Generate/Validate Ops| Geom
    AIBrain <-->|Structured Inference| LLM
    AIBrain -.->|Read-Only Context| RAG

    Assist --> AIBrain
    Assist --> Eng
    Assist --> Ontology

    Geom <--> Ontology
    Interop <--> Ontology
    Interop <--> Geom
    Eng --> Ontology
    Eng --> Geom
    Eng --> RAG
    Twin <--> Ontology
    Collab <--> Ontology
    WS <--> Collab
    WS <--> Twin

    BSG -->|Normalized Telemetry / AuthZ Control| Twin
    SpatialEng -->|Coordinate Transform / Intent| Gateway

    Ontology --> DB
    Ontology --> AuditLog
    Interop --> ObjStore
    Geom --> ObjStore
```

---

## 3. Module Dependency Graph

Dependencies flow strictly downward/inward toward `Ontology & Authoritative Data` and `Security/AuthZ`; cyclic dependencies between domain engines are prohibited.

```mermaid
flowchart LR
    UI["Client UI (3D Viewer / Controls)"] --> API["API & RBAC Layer"]
    API --> Assist["Autonomous Assistant (T2)"]
    API --> AIBrain["Architectural AI Brain (T0+)"]
    API --> Collab["Collaboration Layer (T2)"]
    API --> Twin["Digital Twin (T2/T3)"]
    API --> Interop["BIM/CAD Interop (T1+)"]

    Assist --> AIBrain
    Assist --> Eng["Predictive & Engineering (T1/T2)"]

    AIBrain --> Geom["Geometry Engine (T0+)"]
    AIBrain --> Ont["Ontology & Project Store (T0+)"]
    AIBrain --> RAG["Knowledge & Code Registry (T1+)"]

    Interop --> Geom
    Interop --> Ont
    Eng --> Geom
    Eng --> Ont
    Eng --> RAG
    Twin --> Ont
    Collab --> Ont
    BSG["Building Systems Gateway (T3)"] --> Twin
    Spatial["Spatial Intelligence (T3)"] --> API
```

---

## 4. Module Responsibility & Data Ownership Matrix

| Module | Tier | Primary Responsibilities | Single Authoritative Owner Of | Forbidden Responsibilities |
| :--- | :--- | :--- | :--- | :--- |
| **Architectural AI Brain** | T0+ | Parse natural-language requests, detect missing info, plan multi-step workflows, emit schema-validated tool calls, explain outputs & uncertainty | Prompt/plan traces, uncertainty flags (`AI prediction` labels) | Never owns dimensions, geometry validity, engineering math, RBAC, or regulatory clauses |
| **Ontology & Authoritative Data** | T0+ | Define entity/relationship schemas, units (SI default), coordinate frames, versioned events, transactions, provenance, audit logs | Canonical `Project`, `Building`, `Floor`, `Space`, `Element`, `Revision`, `AuditEvent` records | Never runs LLM inference or direct CAD kernel meshing |
| **Geometry Engine** | T0+ | Parametric 2D/3D solid/B-Rep generation, constraints, tolerance checks, clash/manifold validation, glTF/mesh export | Authoritative B-Rep geometry, geometric validity flags, tolerances, derived 3D meshes | Never modifies project permissions or skips validation |
| **3D Visualization Client** | T0+ (T3 spatial) | Interactive orbit/pan/zoom, walkthrough, section/clipping, floor isolation, measurement UI, material preview, revision diff view | Ephemeral viewport camera/selection UI state | Never acts as source of truth for dimensions or quantities |
| **BIM / CAD Interoperability** | T1+ | Parse/import/export IFC 4.3, IDS, DXF, glTF/OBJ; blueprint-to-3D pipeline; conversion diff & loss reporting | Format mapping tables, conversion loss/warning reports | Never assumes uncalibrated drawing scale or silently drops metadata |
| **Predictive & Engineering** | T1/T2 | Deterministic quantity takeoff, cost scenarios, change-impact analysis, code compliance checks, structural/energy calculation orchestration | Calculation records, takeoff items, cost estimates, impact reports, code check records | Never fabricates rates/clauses or treats preliminary checks as certified approval |
| **Digital Twin** | T2/T3 | Synchronize as-designed vs as-built vs measured states, sensor health/staleness tracking, offline queues, event ordering | Twin state classifications, telemetry time-series metadata, sensor health status | Never substitutes stale sensor values for current readings |
| **Collaboration Layer** | T2 | Identities, object-level locking, optimistic concurrency, conflict detection/resolution, annotations, multi-client sync | Active locks, revision conflict state, collaborative annotations | Never silently overwrites another user's changes |
| **Autonomous Assistant** | T2 | Multi-step planning with written execution plans, trade-off generation, preview, approval gating, rollback | Assistant execution plans and step-level rollback checkpoints | Never escalates its own permission level or bypasses human approval |
| **Spatial Intelligence Engine** | T3 | Camera/sensor capability detection, coordinate calibration, gesture state machine, voice multimodal pipeline, occlusion/anchoring | Calibration profiles, spatial interaction state machine | Never requires gesture/voice without keyboard/mouse/touch parity |
| **Building Systems Gateway** | T3 | Protocol adapters (MQTT, BACnet, Modbus, OPC UA), device registry, unit/timestamp normalization, safety interlocks | Device registry, protocol health, command verification logs | Never lets AI directly actuate safety-critical equipment |
| **Infrastructure & Security** | T0+ | AuthN/RBAC, rate limiting, upload malware scanning/sandboxing, secrets management, backups, CI/CD, observability | RBAC policies, encryption/secret configs, backup/restore records | Never hardcodes secrets or disables backend authorization |

---

## 5. Interface & Contract Standards (Applies to All Modules)

Every module boundary enforces:
1. **Versioned Schemas:** OpenAPI 3.1 for REST endpoints (`/api/v1/...`), JSON Schema (Draft 2020-12) for AI tool calls and ontology payloads, versioned WebSocket envelopes (`schema_version`, `event_id`, `idempotency_key`, `project_id`, `revision_id`).
2. **Standard Error Format (RFC 9457 Problem Details):** `type`, `title`, `status`, `detail`, `instance`, `error_code`, `validation_errors[]`, `recoverable`.
3. **AuthN/AuthZ:** Bearer JWT / session tokens validated at API gateway and re-checked inside service/tool layer against project-scoped RBAC (`view`, `comment`, `edit`, `approve`, `export`, `admin`).
4. **Timeouts, Retries & Idempotency:** Explicit per-call timeouts (AI inference: 30–60s; geometry ops: 10s; DB transactions: 5s), idempotency keys on all state-mutating operations, bounded retries only on transient read/network faults.
5. **Deprecation Policy:** Minimum one minor-version overlap with `Deprecation` / `Sunset` headers; breaking schema changes increment major version (`/v2/`).

---

## 6. Approved Cross-Cutting Extensions (2026-12-06 Addendum)

Preserving all modules and contracts in Sections 1–5, the following architectural seams are binding for T0–T1:
1. **Hardware-Aware `ResourceGovernor` (Infrastructure & Geometry):** Probes CPU count, physical/available RAM, and GPU presence at startup (`CPU-Only Adaptive Desktop` baseline for the verified `i5-1334U / 15.69 GB RAM / Intel Iris Xe` workstation). Caps geometry worker concurrency and tessellation detail under low free RAM (`< 4 GB` / `< 1.5 GB`) and degrades 3D client shadows/post-processing gracefully while preserving exact B-Rep calculations.
2. **Provider-Independent `ModelGateway` (AI Brain):** Defines a common `LLMProvider` protocol (`CloudModelAdapter` for T0 live inference, `LocalModelAdapter` stub/interface for future local open-weights, and `RuleBasedFallbackOrTestDouble` strictly scoped to automated unit tests or explicit offline mode when no API key is configured — never fabricating live AI claims).
3. **Open-Standards-First `InteropPort` (BIM/CAD Interop):** Exposes `IFCAdapter` and `DXFAdapter` natively in T1, plus an abstract `ExternalCADBridge` seam (`DWGAdapter` interface) so a future external/commercial `.dwg` translator can be plugged in without introducing proprietary or GPL dependencies into core modules.
4. **Unresolved Assumptions & External API Costs:**
   - Exact cloud LLM vendor/model & monthly spend cap remain configurable via environment variables (`A64_LLM_PROVIDER`, `A64_LLM_MODEL`, `A64_LLM_API_KEY`); per-token vendor fees apply when live cloud inference is enabled (`estimate`, unverified until provider selected).
   - Target regional jurisdiction rules (defaulting to India SP 7:2026 / NBCS 2026 metadata check) remain configurable pending deployment confirmation.

