# ADR-0003: AI Brain Model Strategy & Deterministic Authority Boundary

- **Status:** Accepted (Phase 1 Baseline — Provider Selection Pending User Brief)
- **Date:** 2026-12-06
- **Tier Scope:** T0–T3

## Context
A64 Architect AI must interpret natural-language instructions, identify missing engineering/architectural information, and emit structured design operations without ever acting as the authoritative source for dimensions, calculations, regulatory clauses, or permissions.

## Decision
1. **Provider-Agnostic Adapter (`ModelGateway`):** Implement an abstract `LLMClient` interface supporting structured JSON-schema tool calling with strict Pydantic validation, enabling interchangeable backends:
   - *Cloud API option:* Gemini / OpenAI / Anthropic tool-calling multimodal endpoints (low local hardware requirement, per-token cost, requires privacy/confidentiality review).
   - *Local Open-Weights option:* Qwen2.5 / Qwen3 / Llama-3.x / Mistral via `vLLM` or `llama.cpp` / `Ollama` (requires local/cloud GPU VRAM; avoids external data egress).
2. **Strict Separation of Concerns:**
   - The AI Brain emits **Operation Proposals** (`CreateBuilding`, `CreateFloor`, `AddWall`, `AddOpening`, `ModifyElement`, `QueryMissingInfo`), never raw Python code or unvalidated SQL/shell commands.
   - A deterministic **Operation Validator & Policy Guard** checks RBAC permissions, unit normalization, schema validity, and structural/destructive confirmation gates before calling the Geometry Engine.
3. **No Premature Pre-training:** Defer custom pre-training (`R` tier). Focus on structured prompting + schema-constrained tool calling (T0), RAG over verified metadata/codes (T1), and PoC evaluation benchmarks before any domain fine-tuning (T1/T2).

## Consequences
- **Positive:** Keeps AI swappable, auditable, testable with deterministic fixtures alongside live inference tests, and immune to prompt-injected code execution.
- **Negative / Risks:** Live inference behavior depends on user decision on local GPU vs. cloud API budget/privacy constraints.

## Approved Decisions Addendum (2026-12-06)
- **Approved Provider Direction (Decision 1 — Option C):** T0 uses a **Cloud API** adapter behind `ModelGateway` (for structured tool calling on this CPU-only 15.69 GB RAM workstation) alongside a ready **local OpenAI-compatible/open-weights adapter interface** (`LocalModelAdapter`) and deterministic test/offline fallback handling when no API key or network is configured.
- **Unresolved Assumptions & External API Costs:** Exact Cloud API provider/tier (e.g., Gemini vs. OpenAI vs. Anthropic) and monthly token budget are not yet locked; requires user-supplied API key in environment variables (`A64_LLM_API_KEY`) for live cloud inference. Live API calls incur external vendor per-token charges (`estimate`, TBD per provider rate card).

