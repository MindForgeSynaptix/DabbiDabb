"""Nastavení: výchozí hodnoty → config.golem.toml (píše `nastav`) → config.toml → DABBIDABB_DATA_DIR a DABBIDABB_CONFIG."""

import json
import os
import sys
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
    tools_dir: Path | None = None  # složka s ffmpeg a ffprobe, když nejsou v systému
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


def command(*args: str) -> str:
    """Příkaz pro uživatele, který jde vložit do terminálu v kterékoli složce."""
    exe = Path(sys.executable).with_name("dabbidabb.exe")
    if not exe.is_file():
        return " ".join(["uv run dabbidabb", *args])
    program = f'& "{exe}"' if " " in str(exe) else str(exe)
    return " ".join([program, *args])


def golem_program(root: Path) -> Path | None:
    """Příkaz `golem`, který umí půjčit grafickou kartu: nainstalovaný, nebo sestavený ze zdrojů."""
    return next((p for p in (root / "golem.exe", root / "target/release/golem.exe") if p.is_file()), None)


def connect_golem(root: Path, data: Path, engine: Path, models: Path, tools: Path) -> Path:
    """Zapíše cesty pro program nainstalovaný z Golema. Vlastní config.toml uživatele zůstane a má přednost."""

    def q(p: Path) -> str:
        return json.dumps(os.path.abspath(p).replace("\\", "/"), ensure_ascii=False)

    lines = [
        "# Píše příkaz `dabbidabb nastav`, při instalaci z Golema se přepíše. Vlastní volby patří do config.toml.",
        f"data_dir = {q(data)}",
        f"tools_dir = {q(tools)}",
        "",
        "[engine]",
        f"exe = {q(engine / 'audiocpp_server.exe')}",
        f"models_dir = {q(models)}",
    ]
    if golem := golem_program(root):
        lines.append(f'wrapper = [{q(golem)}, "gpu", "run", "--kind", "sfx", "--vram", "{{vram}}", "--"]')
    path = BASE_DIR / "config.golem.toml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path


def _read(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    except tomllib.TOMLDecodeError as e:
        raise DabbiError("BAD_CONFIG", f"{path.name}: {e}", "Porovnej ho s config.example.toml.") from e


def load_settings() -> Settings:
    own = os.environ.get("DABBIDABB_CONFIG")
    path = Path(own or BASE_DIR / "config.toml")
    raw = {} if own else _read(BASE_DIR / "config.golem.toml")
    for key, value in _read(path).items():
        raw[key] = raw.get(key, {}) | value if isinstance(value, dict) else value
    try:
        s = Settings(**raw)
    except ValidationError as e:
        raise DabbiError("BAD_CONFIG", f"{path.name}: {e}", "Porovnej ho s config.example.toml.") from e
    if env := os.environ.get("DABBIDABB_DATA_DIR"):
        s.data_dir = Path(env)
    s.data_dir = BASE_DIR / s.data_dir.expanduser()
    s.allowed_dirs = [BASE_DIR / p.expanduser() for p in s.allowed_dirs]
    s.engine.exe = BASE_DIR / s.engine.exe.expanduser()
    s.engine.models_dir = BASE_DIR / s.engine.models_dir.expanduser()
    if s.tools_dir:
        s.tools_dir = BASE_DIR / s.tools_dir.expanduser()
        if str(s.tools_dir) not in os.environ.get("PATH", "").split(os.pathsep):
            os.environ["PATH"] = str(s.tools_dir) + os.pathsep + os.environ.get("PATH", "")
    return s
