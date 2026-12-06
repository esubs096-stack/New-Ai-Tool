# ADR-0005: Hardware-Aware Resource Allocation & Workstation Profile

- **Status:** Accepted (Phase 2 Pre-Implementation)
- **Date:** 2026-12-06
- **Tier Scope:** T0–T3
- **Related:** [ADR-0001](ADR-0001-tech-stack-and-monorepo.md), [ADR-0003](ADR-0003-ai-brain-and-authority-boundary.md)

## Context
Workstation inspection performed on 2026-12-06 verified the following local environment (`verified measurement`):
- **OS:** Microsoft Windows NT 10.0.26300.0 (64-bit)
- **CPU:** 13th Gen Intel(R) Core(TM) i5-1334U (12 logical processors)
- **System RAM:** 15.69 GB physical total (2.44 GB free / 84% load observed at inspection)
- **GPU:** Intel(R) Iris(R) Xe Graphics (integrated GPU; no discrete CUDA/NVIDIA GPU detected)
- **Disk:** 287.10 GB free of 456.52 GB
- **Runtimes:** Python 3.14.3, Node.js v24.19.0, pnpm 12.10.1, Git 2.56.0.windows.2

Because available RAM headroom is tight (~2.4 GB free under normal desktop load) and no discrete GPU is present, A64 Architect AI cannot assume high-VRAM GPUs or unbounded memory for geometry tessellation, worker pools, or local LLM inference.

## Decision
1. **Hardware Capability Probe (`ResourceGovernor`):** At startup, the backend probes logical CPU cores, total/available physical RAM, and optional GPU availability (`CUDA`/`DirectML`/`WebGL2` capabilities) without failing on CPU-only hosts.
2. **Selected Baseline Profile (`CPU-Only Adaptive Desktop`):**
   - **Inference:** Cloud API via `ModelGateway` for T0 (zero local LLM VRAM footprint).
   - **Geometry Worker Pool:** Bounded to `max(1, min(2, cpu_count // 4))` when available RAM is `< 4 GB`, scaling up to `max(1, cpu_count // 2)` when `>= 6 GB` is free.
   - **Mesh Tessellation & Memory Guard:** Adaptive linear/angular deflection for `trimesh`/GLB export and LRU bounding on cached meshes so memory consumption stays bounded under low-RAM conditions.
   - **Graceful Degradation:** On low memory (`< 1.5 GB` available) or missing discrete GPU, the 3D viewer degrades shadow/antialiasing quality and disables local heavy inference while preserving exact B-Rep geometric accuracy in the backend.
3. **Optional GPU Acceleration:** When a compatible GPU is detected in future T1–T3 environments, `ModelGateway` and CV/spatial modules can enable GPU execution via explicit capability flags without changing core APIs.

## Consequences
- **Positive:** Reliable execution on standard laptops (16 GB RAM / integrated graphics) as well as multi-core/GPU workstations; zero OOM crashes from unbounded worker spawning.
- **Negative / Risks:** Concurrent heavy multi-building boolean batches are serialized/throttled under low free RAM (`RSK-13`).
