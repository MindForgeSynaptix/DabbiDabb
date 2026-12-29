"""Seznam modelů a jejich stažení s kontrolou otisku."""

import hashlib
import logging
import tomllib
import urllib.request
import zipfile
from collections.abc import Callable
from functools import lru_cache
from importlib.resources import files
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from dabbidabb.config import Settings, command
from dabbidabb.errors import DabbiError

log = logging.getLogger(__name__)
_REPO = "audio-cpp/audio.cpp-gguf"
_REVISION = "b0cc520b36ebcf0434a97184224a670677379895"


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    role: str
    name: str
    family: str
    task: str
    file: str
    size: int
    sha256: str
    vram_mib: int
    license: str
    commercial: bool
    repo: str = _REPO
    revision: str = _REVISION
    language_tag: str = ""  # name | code | prázdné = jazyk se neposílá
    pause_tag: str = ""
    style_tags: dict[str, str] = {}
    session_options: dict[str, str] = {}
    uses_reference_text: bool = False
    supports_duration: bool = False

    def path(self, s: Settings) -> Path:
        return s.engine.models_dir / self.file

    def installed(self, s: Settings) -> bool:
        p = self.path(s)
        return p.is_file() and p.stat().st_size == self.size

    @property
    def url(self) -> str:
        inside = self.file.split("/", 1)[1] if self.repo != _REPO else self.file
        return f"https://huggingface.co/{self.repo}/resolve/{self.revision}/{inside}"


@lru_cache
def _raw() -> dict:
    return tomllib.loads(files("dabbidabb").joinpath("modely.toml").read_text(encoding="utf-8"))


@lru_cache
def models() -> dict[str, Model]:
    return {k: Model(id=k, **v) for k, v in _raw()["models"].items()}


def sets() -> dict[str, list[str]]:
    return _raw()["sets"]


def pick(role: str, s: Settings, model_id: str | None = None) -> Model:
    """Nainstalovaný model pro danou roli; konkrétní, když ho někdo chce."""
    all_ = models()
    if model_id:
        if model_id not in all_ or all_[model_id].role != role:
            known = ", ".join(m.id for m in all_.values() if m.role == role)
            raise DabbiError("UNKNOWN_MODEL", f"Model {model_id!r} neznám.", f"Na výběr: {known}.")
        if all_[model_id].installed(s):
            return all_[model_id]
    else:
        for m in all_.values():
            if m.role == role and m.installed(s):
                return m
    want = model_id or next(m.id for m in all_.values() if m.role == role)
    raise DabbiError(
        "MODEL_MISSING",
        f"Chybí model {all_[want].name} ({all_[want].size / 1e9:.2f} GB).",
        f"Uživatel ho stáhne příkazem: {command('stahni', want)}",
    )


Report = Callable[[int, int], None]


def fetch(url: str, size: int, sha256: str, target: Path, report: Report) -> None:
    """Stáhne soubor vedle cíle (naváže na přerušené stahování) a přejmenuje ho až po kontrole otisku."""
    part = target.with_name(target.name + ".part")
    part.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.exists() else 0
    if have > size:
        part.unlink()
        have = 0
    if have < size:
        req = urllib.request.Request(url, headers={"User-Agent": "dabbidabb"})
        if have:
            req.add_header("Range", f"bytes={have}-")
        with urllib.request.urlopen(req, timeout=60) as r:
            if have and r.status != 206:  # server navázat neumí
                have = 0
            with part.open("ab" if have else "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
                    have += len(chunk)
                    if have > size:
                        break
                    report(have, size)
    digest = hashlib.sha256()
    with part.open("rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    if part.stat().st_size != size or digest.hexdigest() != sha256:
        part.unlink()
        raise DabbiError("BAD_DOWNLOAD", f"{target.name} nesedí s otiskem, soubor jsem smazal.", "Zkus to znovu.")
    part.replace(target)


def fetch_model(m: Model, s: Settings, report: Report) -> None:
    if not m.installed(s):
        fetch(m.url, m.size, m.sha256, m.path(s), report)


def fetch_engine(s: Settings, report: Report) -> None:
    folder = s.engine.exe.parent
    for f in _raw()["engine"]["file"]:
        name = f["url"].rsplit("/", 1)[1]
        archive = folder / name
        fetch(f["url"], f["size"], f["sha256"], archive, report)
        unpack(archive, folder)
        archive.unlink()
    if not s.engine.exe.exists():
        found = next(folder.rglob(s.engine.exe.name), None)
        hint = f"Našel jsem ho v {found}, zapiš cestu do config.toml jako engine.exe." if found else ""
        raise DabbiError("ENGINE_LAYOUT", f"Po rozbalení chybí {s.engine.exe}.", hint)


def engine_size() -> int:
    return sum(f["size"] for f in _raw()["engine"]["file"])


def unpack(archive: Path, folder: Path) -> None:
    root = folder.resolve()
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if not (root / name).resolve().is_relative_to(root):
                raise DabbiError("BAD_ARCHIVE", f"Archiv {archive.name} chce zapisovat mimo svou složku.")
        z.extractall(root)
