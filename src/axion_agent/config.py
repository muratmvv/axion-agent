from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    adapter_id: str = "muratmexe/axion-14b"
    base_model_id: str | None = None
    backend: str = "transformers"
    ollama_model: str = "axion-14b:latest"
    workspace: Path = Path("./axion_workspace")
    max_steps: int = 8
    max_file_bytes: int = 250_000
    offline: bool = False
    save_runs: bool = False

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(
            adapter_id=os.getenv("AXION_ADAPTER", "muratmexe/axion-14b"),
            base_model_id=os.getenv("AXION_BASE_MODEL") or None,
            backend=os.getenv("AXION_BACKEND", "transformers").strip().lower(),
            ollama_model=os.getenv("AXION_OLLAMA_MODEL", "axion-14b:latest"),
            workspace=Path(os.getenv("AXION_WORKSPACE", "./axion_workspace")).expanduser().resolve(),
            max_steps=max(1, min(int(os.getenv("AXION_MAX_STEPS", "8")), 20)),
            offline=os.getenv("AXION_OFFLINE", "0").strip().lower() in {"1", "true", "yes"},
            save_runs=os.getenv("AXION_SAVE_RUNS", "0").strip().lower() in {"1", "true", "yes"},
        )
