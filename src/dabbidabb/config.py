"""Nastavení: výchozí hodnoty → config.toml → proměnné DABBIDABB_DATA_DIR a DABBIDABB_CONFIG."""

import os
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from dabbidabb.errors import DabbiError

_REPO = Path(__file__).resolve().parents[2]
# Nezávisí na složce, ze které MCP klient program spustil.
BASE_DIR = _REPO if (_REPO / "pyproject.toml").exists() else Path.cwd()


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EngineSettings(_Strict):
    exe: Path = Path("engine/audiocpp_server.exe")
    models_dir: Path = Path("models")
    backend: Literal["cuda", "vulkan", "cpu"] = "cuda"
    threads: int = Field(6, ge=1, le=64)
    max_loaded_models: int = Field(2, ge=1, le=8)
    start_timeout_s: float = Field(60, gt=0)
    request_timeout_s: float = Field(1800, gt=0)
    wrapper: list[str] = []  # program, který enginu půjčí grafickou kartu


class SpeechSettings(_Strict):
    model: str = "omnivoice"
    max_cer: float = Field(0.10, ge=0, le=1)
    min_similarity: float = Field(0.55, ge=-1, le=1)
    loudness_lufs: float = Field(-16.0, ge=-40, le=-8)


class Settings(_Strict):
    data_dir: Path = Path("data")
    allowed_dirs: list[Path] = []
    engine: EngineSettings = EngineSettings()
    speech: SpeechSettings = SpeechSettings()

    @property
    def voices_dir(self) -> Path:
        return self.data_dir / "hlasy"

    @property
    def outputs_dir(self) -> Path:
        return self.data_dir / "vystupy"

    @property
    def dubbing_dir(self) -> Path:
        return self.data_dir / "dabing"


def load_settings() -> Settings:
    path = Path(os.environ.get("DABBIDABB_CONFIG") or BASE_DIR / "config.toml")
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
        s = Settings(**raw)
    except (tomllib.TOMLDecodeError, ValidationError) as e:
        raise DabbiError("BAD_CONFIG", f"{path.name}: {e}", "Porovnej ho s config.example.toml.") from e
    if env := os.environ.get("DABBIDABB_DATA_DIR"):
        s.data_dir = Path(env)
    s.data_dir = BASE_DIR / s.data_dir.expanduser()
    s.allowed_dirs = [BASE_DIR / p.expanduser() for p in s.allowed_dirs]
    s.engine.exe = BASE_DIR / s.engine.exe.expanduser()
    s.engine.models_dir = BASE_DIR / s.engine.models_dir.expanduser()
    return s
