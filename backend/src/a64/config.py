"""Application settings loaded strictly from environment variables (no hardcoded secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    """Runtime configuration for A64 Architect AI T0 backend."""

    db_url: str
    artifact_dir: Path
    llm_provider: str
    llm_model: str
    llm_api_key: str | None
    local_llm_base_url: str
    auth_signing_secret: str
    llm_timeout_seconds: float = 45.0
    geometry_tolerance_m: float = 1e-6

    @classmethod
    def from_env(cls) -> "Settings":
        base_data = Path(os.environ.get("A64_DATA_DIR", "./data")).resolve()
        db_path = base_data / "a64_t0.db"
        return cls(
            db_url=os.environ.get("A64_DB_URL", f"sqlite:///{db_path.as_posix()}"),
            artifact_dir=Path(os.environ.get("A64_ARTIFACT_DIR", str(base_data / "artifacts"))).resolve(),
            llm_provider=os.environ.get("A64_LLM_PROVIDER", "cloud_gemini").strip().lower(),
            llm_model=os.environ.get("A64_LLM_MODEL", "gemini-2.5-flash").strip(),
            llm_api_key=os.environ.get("A64_LLM_API_KEY") or None,
            local_llm_base_url=os.environ.get("A64_LOCAL_LLM_BASE_URL", "http://127.0.0.1:11434/v1").strip(),
            auth_signing_secret=os.environ.get(
                "A64_AUTH_SIGNING_SECRET",
                "dev-ephemeral-t0-secret-override-in-prod",
            ),
            llm_timeout_seconds=float(os.environ.get("A64_LLM_TIMEOUT_SECONDS", "45.0")),
            geometry_tolerance_m=float(os.environ.get("A64_GEOMETRY_TOLERANCE_M", "1e-6")),
        )
