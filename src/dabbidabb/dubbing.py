"""Dabing videa: příprava (přepis, mluvčí, hudba zvlášť) → překlad od agenta → namluvení a smíchání."""

import json
from pathlib import Path

import numpy as np
from pydantic import BaseModel

from dabbidabb import audio, catalog, voices
from dabbidabb.config import Settings
from dabbidabb.engine import LANGUAGES, Engine, workdir
from dabbidabb.errors import DabbiError
from dabbidabb.jobs import Progress
from dabbidabb.prosody import Chunk, chunks, plan
from dabbidabb.speech import PRESETS, SR, Quality, Studio, Task, open_models, render, summary

CHARS_PER_S = 14.0  # běžné české čtení i s krátkými nádechy
SPEED_OK, SPEED_MAX = 1.12, 1.25
_STEMS = {"speech": ("speech", "vocals", "voice", "dialog"), "music": ("music",), "sfx": ("sfx", "effects", "effect")}


class Line(BaseModel):
    id: int
    start: float
    end: float
    slot: float  # kolik času je do další repliky
    speaker: str
    source: str
    target: str = ""

    @property
    def max_chars(self) -> int:
        return max(4, int(self.slot * CHARS_PER_S))


class Project(BaseModel):
    id: str
    media: str
    source_language: str | None
    target_language: str
    seconds: float
    voices: dict[str, str] = {}  # mluvčí → hlas
    lines: list[Line] = []


def _path(s: Settings, project_id: str) -> Path:
    return s.dubbing_dir / audio.slug(project_id)


def load(s: Settings, project_id: str) -> Project:
    try:
        return Project.model_validate_json((_path(s, project_id) / "projekt.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        known = ", ".join(p.parent.name for p in s.dubbing_dir.glob("*/projekt.json")) or "zatím žádný"
        raise DabbiError("NO_PROJECT", f"Dabing {project_id!r} neexistuje.", f"Uložené: {known}.") from None


def save(s: Settings, p: Project) -> None:
    folder = _path(s, p.id)
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "projekt.tmp"
    tmp.write_text(p.model_dump_json(indent=1), encoding="utf-8")
    tmp.replace(folder / "projekt.json")


def _speaker_at(turns: list[dict], start: float, end: float) -> str:
    best = max(turns, key=lambda t: min(end, t["end"]) - max(start, t["start"]), default=None)
    return best["speaker"] if best else "mluvci-1"


def split_lines(words: list[dict], turns: list[dict], total: float) -> list[Line]:
    """Slova → repliky: dělí se u konce věty, pauzy, změny mluvčího a po 10 sekundách."""
    groups: list[tuple[str, list[dict]]] = []
    for w in words:
        who = _speaker_at(turns, w["start"], w["end"])
        last = groups[-1] if groups else None
        if last:
            prev = last[1][-1]
            sentence_end = prev["text"].rstrip().endswith((".", "!", "?", "…")) and w["end"] - last[1][0]["start"] > 1.5
            if who == last[0] and w["start"] - prev["end"] < 0.6 and not sentence_end and (
                    w["end"] - last[1][0]["start"] < 10):  # fmt: skip
                last[1].append(w)
                continue
        groups.append((who, [w]))
    lines = []
    for n, (who, g) in enumerate(groups):
        start, end = g[0]["start"], g[-1]["end"]
        following = groups[n + 1][1][0]["start"] if n + 1 < len(groups) else total
        slot = max(end - start, min(following - start - 0.08, end - start + 1.0))  # nejvýš 1 s do následující pauzy
        lines.append(Line(id=n + 1, start=round(start, 3), end=round(end, 3), slot=round(slot, 3), speaker=who,
                          source=" ".join(w["text"].strip() for w in g)))  # fmt: skip
    return lines


def prepare(s: Settings, media: Path, target: str, source: str | None, name: str, progress: Progress) -> dict:
    if target not in LANGUAGES:
        raise DabbiError("BAD_LANGUAGE", f"Jazyk {target!r} neznám.", "Kódy: " + ", ".join(LANGUAGES))
    sep, asr, diar = (catalog.pick(r, s) for r in ("separate", "asr", "diarize"))
    pid = audio.slug(name or media.stem)
    if (_path(s, pid) / "projekt.json").exists():
        raise DabbiError(
            "PROJECT_EXISTS", f"Dabing {pid} už existuje.", f'Pokračuj přes dub_script("{pid}"), nebo zadej jiné jméno.'
        )  # noqa: E501
    folder = _path(s, pid)
    progress(2, "Vytahuji zvuk z videa")
    x, _ = audio.load(media, 44100)
    with workdir(s) as tmp:
        full = audio.save(Path(tmp) / "zvuk.wav", x, 44100)
        with Engine(s, [sep, asr, diar]) as engine:
            progress(10, "Odděluji řeč od hudby a efektů")
            stems = engine.separate(sep, full, SR)
            picked = {k: next((v for n, v in stems.items() if any(a in n for a in names)), None)
                      for k, names in _STEMS.items()}  # fmt: skip
            if picked["speech"] is None:
                raise DabbiError("SEPARATION_FAILED", f"{sep.name} nevrátil stopu s řečí (vrátil: {list(stems)}).")
            background = [v for k, v in picked.items() if k != "speech" and v is not None]
            size = max([len(v) for v in background], default=len(picked["speech"]))
            mix = sum((np.pad(v, (0, size - len(v))) for v in background), np.zeros(size, dtype=np.float32))
            audio.save(folder / "pozadi.wav", mix, SR)
            speech = audio.save(folder / "rec-original.wav", picked["speech"], SR)
            mono, _ = audio.load(speech, 16000)
            mono16 = audio.save(Path(tmp) / "rec16.wav", mono, 16000)
            progress(45, "Přepisuji řeč")
            heard = engine.transcribe(asr, mono16, source)
            progress(80, "Rozlišuji mluvčí")
            turns = engine.speakers(diar, mono16)
    if not heard["words"]:
        raise DabbiError("NO_SPEECH", "Ve videu jsem nenašel žádnou řeč.")
    p = Project(id=pid, media=str(media), source_language=source or heard["language"], target_language=target,
                seconds=round(len(x) / 44100, 2), lines=split_lines(heard["words"], turns, len(x) / 44100))  # fmt: skip
    p.voices = dict.fromkeys(sorted({line.speaker for line in p.lines}), "")
    save(s, p)
    return {"project": pid, "folder": str(folder), "lines": len(p.lines), "speakers": list(p.voices),
            "next_step": f'dub_script("{pid}")'}  # fmt: skip


def script(s: Settings, project_id: str, offset: int = 0, limit: int = 40) -> dict:
    p = load(s, project_id)
    page = p.lines[offset : offset + limit]
    more = offset + limit < len(p.lines)
    return {
        "project": p.id, "source_language": p.source_language, "target_language": p.target_language,
        "voices": p.voices, "total": len(p.lines), "untranslated": sum(not x.target for x in p.lines),
        "next_offset": offset + limit if more else None,
        "lines": [{"id": x.id, "speaker": x.speaker, "start": x.start, "source": x.source, "target": x.target,
                   "max_chars": x.max_chars} for x in page],
    }  # fmt: skip


def update(s: Settings, project_id: str, lines: list[dict], chosen: dict[str, str]) -> dict:
    p = load(s, project_id)
    by_id = {x.id: x for x in p.lines}
    unknown = [x["id"] for x in lines if x["id"] not in by_id] + [k for k in chosen if k not in p.voices]
    if unknown:
        raise DabbiError("UNKNOWN_LINE", f"Tyhle repliky nebo mluvčí v dabingu nejsou: {unknown}.")
    for speaker, voice in chosen.items():
        p.voices[speaker] = voices.load(s, voice).id
    for x in lines:
        by_id[x["id"]].target = " ".join(x["target"].split())
    save(s, p)
    changed = [by_id[x["id"]] for x in lines]
    return {
        "saved": len(lines), "untranslated": sum(not x.target for x in p.lines), "voices": p.voices,
        "too_long": [{"id": x.id, "chars": len(x.target), "max_chars": x.max_chars}
                     for x in changed if len(x.target) > x.max_chars * SPEED_OK],
    }  # fmt: skip


def _srt_time(t: float) -> str:
    ms = round(t * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def finish(s: Settings, project_id: str, quality: Quality, model: str | None, progress: Progress) -> dict:
    p = load(s, project_id)
    if empty := [x.id for x in p.lines if not x.target]:
        raise DabbiError(
            "NOT_TRANSLATED", f"Chybí překlad {len(empty)} replik, první je {empty[0]}.", "Doplň je přes dub_update."
        )  # noqa: E501
    if unset := [k for k, v in p.voices.items() if not v]:
        raise DabbiError("NO_VOICE", f"Mluvčí bez hlasu: {', '.join(unset)}.", "Přiřaď je přes dub_update.")
    cast = {k: voices.load(s, v) for k, v in p.voices.items()}
    for v in cast.values():
        voices.require_consent(v)
    media, folder = Path(p.media), _path(s, p.id)
    if not media.is_file():
        raise DabbiError("NOT_FOUND", f"Původní video {media} zmizelo.")
    used = open_models(s, model, quality, list(cast.values()))
    tasks = []
    for x in p.lines:
        units = plan(x.target, "rozhovor", p.target_language)[0]
        whole = " ".join(u.text for u in units)
        first = max(chunks(units, used["tts"]), key=lambda c: len(c.text))
        # replika se namluví celá najednou, délku hlídá místo ve videu, ne plán pauz
        tasks.append(Task(Chunk(whole, whole, first.style, 0, 0, 1.0), cast[x.speaker], p.target_language, x.slot))
    with workdir(s) as tmp:
        progress(0, "Spouštím engine")
        with Engine(s, [m for m in used.values() if m]) as engine:
            studio = Studio(s, engine, Path(tmp), preset=PRESETS[quality], **used)
            takes = render(studio, tasks, progress)
        progress(96, "Míchám zvuk")
        voice_track = np.zeros(int((p.seconds + 5) * SR), dtype=np.float32)
        original, _ = audio.load(folder / "rec-original.wav", SR)
        fast, too_long = [], []
        for x, take in zip(p.lines, takes, strict=True):
            y, _ = audio.load(take.path, SR)
            need = take.seconds / x.slot
            if need > SPEED_MAX:
                too_long.append({"id": x.id, "chars": len(x.target), "fits_about": int(len(x.target) / need)})
            elif need > SPEED_OK:
                fast.append(x.id)
            y = audio.stretch(y, SR, min(max(need, 1.0), SPEED_MAX))
            was = original[int(x.start * SR) : int(x.end * SR)]
            level = audio.rms_db(was, SR) if len(was) else -20.0
            y = y * 10 ** ((np.clip(level, -30, -14) - audio.rms_db(y, SR)) / 20)
            a = int(x.start * SR)
            y = y[: len(voice_track) - a]
            voice_track[a : a + len(y)] += y
        back, _ = audio.load(folder / "pozadi.wav", SR)
        size = int(p.seconds * SR)
        mix = np.pad(back, (0, max(0, size - len(back))))[:size] + voice_track[:size]
        peak = np.abs(mix).max()
        rough = audio.save(Path(tmp) / "mix.wav", mix / peak * 0.98 if peak > 0.98 else mix, SR)
        sound = audio.master(rough, audio.free_path(folder / "dabing.wav"), s.speech.loudness_lufs)
        progress(99, "Skládám video")
        srt = folder / "titulky.srt"
        srt.write_text("\n".join(f"{n}\n{_srt_time(x.start)} --> {_srt_time(x.start + x.slot)}\n{x.target}\n"
                                 for n, x in enumerate(p.lines, 1)), encoding="utf-8")  # fmt: skip
        out = sound
        if any(t["codec_type"] == "video" and not t.get("disposition", {}).get("attached_pic")
               for t in audio.probe(media)["streams"]):  # fmt: skip
            out = audio.free_path(folder / f"{p.id}-{p.target_language}.mp4")
            audio.ffmpeg("-y", "-i", str(media), "-i", str(sound), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                         "-c:a", "aac", "-b:a", "192k", "-metadata", f"comment={audio.LABEL}", "-movflags",
                         "+faststart", str(out))  # fmt: skip
    result = {"file": str(out), "sound": str(sound), "subtitles": str(srt), "model": used["tts"].name,
              "license": used["tts"].license, **summary(tasks, takes, s), "fast_lines": fast, "too_long": too_long}  # fmt: skip
    record = result | {"synthetic": True, "voices": {k: v.consent.model_dump(mode="json") for k, v in cast.items()},
                       "parts": [{"id": x.id, **t.info()} for x, t in zip(p.lines, takes, strict=True)]}  # fmt: skip
    (folder / "zaznam.json").write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    return result
