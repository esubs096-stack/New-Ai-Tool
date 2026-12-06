# A64 Architect AI — Dependency Inventory & License Audit

**Verification Policy:** No dependency is marked `Verified Locally` until installed and tested in the project environment. License metadata below was researched before installation and will be re-verified from installed package `METADATA` / `package.json` during T0 setup.

## 1. Local Toolchain & Inspected Workstation Hardware (Observed 2026-12-06)

| Item | Observed Value | Provenance / Notes | Status |
| :--- | :--- | :--- | :--- |
| OS | Microsoft Windows NT 10.0.26300.0 (64-bit) | `verified measurement` | Verified Locally |
| CPU | 13th Gen Intel(R) Core(TM) i5-1334U (12 logical processors) | `verified measurement` (Windows Registry) | Verified Locally |
| RAM | 15.69 GB total physical (2.44 GB free / 84% load at check) | `verified measurement` (`GlobalMemoryStatusEx`) | Verified Locally |
| GPU | Intel(R) Iris(R) Xe Graphics (integrated; no discrete CUDA GPU) | `verified measurement` (Display Driver Registry) | Verified Locally |
| Disk | 287.10 GB free / 456.52 GB total | `verified measurement` | Verified Locally |
| Python | `3.14.3` (`C:\Users\esubs\AppData\Local\Python\bin\python.exe`) | `verified measurement` (WindowsApps `python.exe` alias fails; use explicit path/venv) | Verified Locally |
| Node.js / pnpm / npm | `v24.19.0` / `12.10.1` / `11.17.0` | `verified measurement` | Verified Locally |
| Git | `2.56.0.windows.2` | `verified measurement` | Verified Locally |

## 2. Dependency-by-Dependency License Audit (Approved Policy: MIT, Apache-2.0, BSD, Compatible LGPL; No GPL/AGPL)

| Package / Component | Tier | Role | License | Commercial Distribution & Copyleft Obligations | Approval Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `build123d` | T0 | Parametric CAD Python API | **Apache-2.0** | Permissive; retain copyright/LICENSE notice & `NOTICE` file if present. No copyleft propagation to A64 source. | Approved (Planned) |
| `cadquery-ocp-novtk` (Python bindings) | T0 | Python-to-OCCT wrapper (VTK-free for Python 3.14) | **Apache-2.0** (wrapper) + bundles **OCCT** binaries | Wrapper scripts are Apache-2.0; bundled C++ binaries trigger OCCT LGPL-2.1 obligations below. | Approved (Planned — verify wheel install) |
| **Open CASCADE Technology (OCCT)** | T0 | Underlying C++ B-Rep kernel inside `cadquery-ocp-novtk` | **LGPL-2.1 with Open CASCADE Exception v1.0** | 1. Exception allows proprietary/commercial works to include OCCT headers/templates.<br>2. Must preserve dynamic library replaceability (standard LGPL-2.1 when using `cadquery-ocp-novtk` shared libs/wheels).<br>3. **Mandatory Obligation:** Include prominent notice in documentation & UI About screen acknowledging Open CASCADE Technology and ship LGPL-2.1 + Exception text. | Approved with Obligations |
| `shapely` | T0 | 2D polygon / plan topology validation (GEOS) | **BSD-3-Clause** (GEOS is **LGPL-2.1**) | Retain BSD-3 copyright notice; GEOS shared lib inside wheel follows LGPL-2.1 relinking/notice rules. | Approved (Planned) |
| `trimesh` | T0 | Mesh analysis & GLB/glTF export | **MIT** | Retain MIT license notice. Optional extras (e.g., `python-fcl`/`blender` bridges) must NOT pull GPL deps. | Approved (Planned) |
| `fastapi` / `starlette` / `uvicorn` | T0 | Async REST/WS API server | **MIT** / **BSD-3-Clause** | Retain copyright/license notices. | Approved (Planned) |
| `pydantic` (>=2.x) | T0 | Strict schema validation & JSON Schema | **MIT** | Retain copyright/license notices. | Approved (Planned) |
| `sqlalchemy` + `alembic` | T0 | Database ORM & schema migrations | **MIT** | Retain copyright/license notices. | Approved (Planned) |
| `httpx` | T0 | Async HTTP client for `ModelGateway` & API tests | **BSD-3-Clause** | Retain BSD-3 notice. | Approved (Planned) |
| `pytest` | T0 | Automated unit/integration/acceptance runner | **MIT** | Dev/test dependency only; retain MIT notice. | Approved (Planned) |
| `react` / `react-dom` | T0 | Frontend UI framework | **MIT** | Retain MIT notice. | Approved (Planned) |
| `three` (`Three.js`) + `@types/three` | T0 | Interactive WebGL2 3D viewer | **MIT** | Retain MIT notice. | Approved (Planned) |
| `vite` / `typescript` | T0 | Frontend build toolchain | **MIT** / **Apache-2.0** | Dev/build dependency; retain notices. | Approved (Planned) |
| `ifcopenshell` (>=0.9.0) | T1 | IFC 4.3 & IDS validation/import/export | **LGPL-3.0-or-later** | Dynamic/library import permitted; if `ifcopenshell` itself is modified, modifications must be LGPL-3.0. **Strictly exclude** GPL-3.0 add-ons (e.g., Bonsai/BlenderBIM). | Approved with Obligations (T1) |
| `ezdxf` | T1 | Open DXF CAD parsing & export | **MIT** | Permissive; retain MIT notice. | Approved (Planned T1) |
| `pypdf` + `pdfplumber` | T1 | Permissive PDF text/vector extraction | **BSD-3-Clause** / **MIT** | Preferred over `PyMuPDF` (`AGPL-3.0` — **rejected** unless commercial license bought). | Approved (Planned T1) |
| `LibreDWG` / `PyMuPDF` | — | Proprietary DWG / AGPL PDF | **GPL-3.0** / **AGPL-3.0** | **REJECTED / BLOCKED** under current licensing policy. | Rejected |
| Cloud LLM APIs (Gemini/OpenAI/Anthropic) | T0 | Remote multimodal/tool-calling inference | Commercial API Terms | Per-token usage cost (`estimate`, TBD by provider); no training/redistribution rights unless explicitly contracted; keep prompts free of secrets. | Pending API Key & Provider Config |
