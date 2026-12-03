from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    adapter_id: str = "muratmexe/axion-14b"
    base_model_id: str | None = None
    backend: str = os.getenv("AXION_BACKEND", "ollama")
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
            backend=os.getenv("AXION_BACKEND", "ollama").strip().lower(),
            ollama_model=os.getenv("AXION_OLLAMA_MODEL", "axion-14b:latest"),
            workspace=Path(os.getenv("AXION_WORKSPACE", "./axion_workspace")).expanduser().resolve(),
            max_steps=max(1, min(int(os.getenv("AXION_MAX_STEPS", "8")), 20)),
            offline=os.getenv("AXION_OFFLINE", "0").strip().lower() in {"1", "true", "yes"},
            save_runs=os.getenv("AXION_SAVE_RUNS", "0").strip().lower() in {"1", "true", "yes"},
        )


def load_or_init_user_config() -> dict:
    cfg_dir = Path.home() / ".axion"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cfg_file = cfg_dir / "config.json"
    default_cfg = {
        "backend": "ollama",
        "ollama_url": "http://127.0.0.1:11434",
        "ollama_model": "muratmexe/axion-14b",
        "workspace": str(Path.cwd() / "axion_workspace"),
        "sandbox_mode": "auto",
    }
    if not cfg_file.exists():
        import json
        cfg_file.write_text(json.dumps(default_cfg, indent=2), encoding="utf-8")
        return default_cfg
    try:
        import json
        loaded = json.loads(cfg_file.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            return {**default_cfg, **loaded}
    except Exception:
        pass
    return default_cfg
