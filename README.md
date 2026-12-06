# A64 Architect AI

Tier-gated architectural AI and deterministic parametric CAD/BIM engineering system.

## Current Tier Status
- **Phase 1 (Architecture, ADRs, Governance):** Baseline complete in [`docs/`](docs/architecture/system-architecture.md).
- **Phase 2 (T0 MVP Core):** Implemented and undergoing acceptance verification (`backend/` + `frontend/`).
- **T1–T3 & R:** Planned (gated behind T0 acceptance pass).

## Verified Workstation Environment (2026-12-06)
- **OS:** Windows 11 (64-bit)
- **CPU / RAM / GPU:** 13th Gen Intel Core i5-1334U (12 logical processors), 15.69 GB RAM, Intel Iris Xe Graphics (CPU-only adaptive desktop profile via `ResourceGovernor`).
- **Runtimes:** Python 3.14.3, Node.js v24.19.0, pnpm 12.10.1.

## Installation & Setup

### 1. Backend (Python 3.14)
```powershell
& "C:\Users\esubs\AppData\Local\Python\bin\python.exe" -m venv backend\.venv
& "backend\.venv\Scripts\python.exe" -m pip install -e "backend[dev]"
```

Configure optional live Cloud LLM inference via environment variables (never commit secrets):
```powershell
$env:A64_LLM_PROVIDER = "cloud_gemini"   # or "cloud_openai" or "local_openai"
$env:A64_LLM_MODEL = "gemini-2.5-flash"
$env:A64_LLM_API_KEY = "<your-api-key>"
```

Run backend API server:
```powershell
& "backend\.venv\Scripts\python.exe" -m uvicorn a64.main:app --app-dir backend/src --host 127.0.0.1 --port 8000
```

### 2. Frontend (React + Three.js)
```powershell
Push-Location frontend
pnpm install
pnpm run build
pnpm run dev
Pop-Location
```

## Repeatable Test Procedure (T0 Acceptance Suite)
Run the automated T0 backend test suite:
```powershell
& "backend\.venv\Scripts\python.exe" -m pytest backend/tests -v
```

## Open-Source License Notices
- **Open CASCADE Technology (OCCT):** This software makes use of Open CASCADE Technology via `cadquery-ocp-novtk` under the **GNU Lesser General Public License (LGPL) version 2.1 with the Open CASCADE Exception (v1.0)**.
- **`build123d`:** Apache License 2.0.
- **`FastAPI`, `Pydantic`, `SQLAlchemy`, `Trimesh`, `React`, `Three.js`:** MIT License.
- **`Shapely`:** BSD-3-Clause (GEOS LGPL-2.1).
- Full audit: [dependency-inventory.md](docs/governance/dependency-inventory.md).
