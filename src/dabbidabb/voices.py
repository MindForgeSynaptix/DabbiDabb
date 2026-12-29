"""Knihovna hlasů. Hlas se smí použít, až když souhlas člověka potvrdí uživatel sám v terminálu."""

import shutil
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from dabbidabb import analyze, audio
from dabbidabb.config import Settings
from dabbidabb.errors import DabbiError

_LOCK = threading.Lock()


class Consent(BaseModel):
    status: Literal["missing", "granted", "revoked"] = "missing"
    person: str = ""  # kdo souhlas dal
    confirmed: datetime | None = None
    purposes: list[str] = []
    until: date | None = None
    note: str = ""


class RefClip(BaseModel):
    file: str
    style: str
    seconds: float
    text: str = ""  # doslovný přepis ukázky


class Voice(BaseModel):
    id: str
    name: str
    owner: str  # čí hlas to je
    language: str = "cs"
    created: datetime
    consent: Consent = Consent()
    clips: list[RefClip] = []
    rvc_model: str = ""
    rvc_index: str = ""
    min_similarity: float | None = None
    source_seconds: float = 0


def _folder(s: Settings, voice_id: str) -> Path:
    return s.voices_dir / audio.slug(voice_id, "hlas")


def folder(s: Settings, v: Voice) -> Path:
    return _folder(s, v.id)


def save(s: Settings, v: Voice) -> None:
    path = folder(s, v) / "hlas.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(v.model_dump_json(indent=1), encoding="utf-8")
    tmp.replace(path)


def load(s: Settings, voice_id: str) -> Voice:
    path = _folder(s, voice_id) / "hlas.json"
    try:
        return Voice.model_validate_json(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        known = ", ".join(v.id for v in list_all(s)) or "zatím žádný"
        raise DabbiError("NO_VOICE", f"Hlas {voice_id!r} neexistuje.", f"Uložené hlasy: {known}.") from None
    except ValidationError as e:
        raise DabbiError("BAD_VOICE", f"Soubor {path} je poškozený: {e}") from e


def list_all(s: Settings) -> list[Voice]:
    return [load(s, p.parent.name) for p in sorted(s.voices_dir.glob("*/hlas.json"))]


def require_consent(v: Voice) -> None:
    c = v.consent
    if c.status == "granted" and (c.until is None or c.until >= date.today()):
        return
    reason = {"missing": "chybí souhlas", "revoked": "souhlas byl odvolán", "granted": "souhlas vypršel"}[c.status]
    raise DabbiError("NO_CONSENT", f"Hlas {v.name} zatím nejde použít: {reason} ({v.owner}).",
                     f"Souhlas potvrzuje jen uživatel v terminálu: uv run dabbidabb souhlas {v.id}")  # fmt: skip


def is_example_name(owner: str) -> bool:
    """„Jméno Příjmení“ z návodu není ničí jméno."""
    return audio.slug(owner) in ("jmeno-prijmeni", "cele-jmeno", "jmeno")


def create(s: Settings, name: str, owner: str, recording: Path, language: str = "cs") -> tuple[Voice, dict]:
    """Rozebere nahrávku, vystřihne ukázky a založí hlas bez souhlasu. Původní nahrávku nechá na místě."""
    if not owner.strip():
        raise DabbiError("NO_OWNER", "Chybí jméno člověka, kterému hlas patří.")
    if is_example_name(owner):
        raise DabbiError("NO_OWNER", f"„{owner}“ je jen vzor z návodu.", "Napiš skutečné jméno člověka, kterému hlas patří.")
    v = Voice(id=audio.slug(name, "hlas"), name=name.strip(), owner=owner.strip(), language=language,
              created=datetime.now().astimezone())  # fmt: skip
    with _LOCK:
        if (folder(s, v) / "hlas.json").exists():
            raise DabbiError("VOICE_EXISTS", f"Hlas {v.id} už je uložený, znovu ho zakládat nemusíš.",
                             f"Chybí-li souhlas, pokračuj: uv run dabbidabb souhlas {v.id}. Jinak zvol jiné jméno.")  # fmt: skip
        report = analyze.analyze(recording)
        if not report["references"]:
            raise DabbiError("BAD_RECORDING", " ".join(report["findings"]), "Jak nahrávat: docs/06-nahravani.md")
        for r in report["references"]:
            x, sr = audio.load(recording, start=r["start_s"], seconds=r["seconds"])
            clip = f"ukazka-{r['style']}.wav"
            audio.save(folder(s, v) / clip, audio.trim(x, sr), sr)
            v.clips.append(RefClip(file=clip, style=r["style"], seconds=r["seconds"]))
        v.source_seconds = report["speech_seconds"]
        save(s, v)
    return v, report


def grant(s: Settings, v: Voice, purposes: list[str], until: date | None, note: str) -> Voice:
    v.consent = Consent(status="granted", person=v.owner, confirmed=datetime.now().astimezone(), purposes=purposes,
                        until=until, note=note)  # fmt: skip
    save(s, v)
    return v


def revoke(s: Settings, v: Voice) -> Voice:
    v.consent.status = "revoked"
    save(s, v)
    return v


def attach_rvc(s: Settings, v: Voice, checkpoint: Path, index: Path | None) -> Voice:
    """Zkopíruje natrénovaný převodník k hlasu. Soubor .pth umí spustit cizí kód, proto jen vlastní a jen z terminálu."""
    if checkpoint.suffix.lower() != ".pth" or (index and index.suffix.lower() != ".index"):
        raise DabbiError("BAD_FORMAT", "Čekám soubor .pth a k němu případně .index.")
    v.rvc_model = Path(shutil.copy2(checkpoint, folder(s, v) / "rvc.pth")).name
    v.rvc_index = Path(shutil.copy2(index, folder(s, v) / "rvc.index")).name if index else ""
    save(s, v)
    return v


def clip(v: Voice, style: str, turn: int = 0) -> RefClip:
    """Ukázka pro daný styl; při dalších pokusech se zkouší i ostatní, vždy začíná vyrovnaným stylem."""
    first = [c for c in v.clips if c.style == style] or [c for c in v.clips if c.style == "neutral"] or v.clips
    rest = sorted((c for c in v.clips if c is not first[0]), key=lambda c: c.style != "neutral")
    order = [first[0], *rest]
    return order[turn % len(order)]
