"""Čtení textu vlastním hlasem ve více průchodech: pokusy → kontrola → převod barvy → kontrola → další kolo."""

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal

import numpy as np

from dabbidabb import analyze, audio, catalog, voices
from dabbidabb.catalog import Model
from dabbidabb.config import Settings
from dabbidabb.cs_text import char_error_rate
from dabbidabb.engine import Engine, workdir
from dabbidabb.errors import DabbiError
from dabbidabb.jobs import Progress
from dabbidabb.prosody import Chunk, Kind, chunks, plan
from dabbidabb.voices import Voice

log = logging.getLogger(__name__)
SR = 48000
Quality = Literal["rychla", "bezna", "nejlepsi"]
MAX_TEXT = 60_000


@dataclass(frozen=True)
class Preset:
    takes: int  # kolik pokusů na kus textu v jednom kole
    rounds: int  # kolikrát se opraví kusy, které neprošly
    convert: bool  # druhý průchod převodníkem barvy, když ho hlas má
    check: bool = True


PRESETS: dict[str, Preset] = {
    "rychla": Preset(1, 1, False, check=False),
    "bezna": Preset(2, 2, True),
    "nejlepsi": Preset(4, 3, True),
}


@dataclass
class Task:
    """Jeden kus řeči. U dabingu má každý svůj hlas a nejvyšší délku."""

    chunk: Chunk
    voice: Voice
    language: str = "cs"
    max_seconds: float | None = None


@dataclass
class Take:
    path: Path
    seconds: float
    seed: int
    clip: str
    converted: bool = False
    cer: float | None = None
    similarity: float | None = None
    lift: float | None = None  # o kolik půltónů je výkřik výš než běžná řeč
    score: float = 0.0

    def info(self) -> dict:
        keep = {"seconds": round(self.seconds, 2), "seed": self.seed, "clip": self.clip, "converted": self.converted}
        if self.cer is not None:
            keep["cer"] = round(self.cer, 3)
        if self.similarity is not None:
            keep["similarity"] = round(self.similarity, 3)
        if self.lift is not None:
            keep["lift"] = round(self.lift, 1)
        return keep


@dataclass
class Studio:
    """Modely a pracovní složka pro jednu úlohu."""

    s: Settings
    engine: Engine
    tmp: Path
    tts: Model
    preset: Preset
    asr: Model | None = None
    speaker: Model | None = None
    rvc: Model | None = None
    _prints: dict[str, np.ndarray] = field(default_factory=dict)
    _count: int = 0

    def _file(self) -> Path:
        self._count += 1
        return self.tmp / f"{self._count:05d}.wav"

    def _store(self, x: np.ndarray, **info) -> Take | None:
        x = audio.trim(x, SR)
        if len(x) < SR * 0.15:  # prázdný výstup modelu
            return None
        return Take(audio.save(self._file(), x, SR), len(x) / SR, **info)

    def _voiceprint(self, v: Voice) -> np.ndarray:
        """Průměrný otisk ukázek hlasu."""
        if v.id not in self._prints:
            folder = voices.folder(self.s, v)
            prints = [self.engine.voiceprint(self.speaker, self._mono16(folder / c.file, 30)) for c in v.clips]
            mean = np.mean(prints, axis=0)
            self._prints[v.id] = mean / (np.linalg.norm(mean) + 1e-9)
        return self._prints[v.id]

    def generate(self, task: Task, seed: int, turn: int, k: int = 0) -> Take | None:
        c = voices.clip(task.voice, task.chunk.style, turn)
        prompt = shout_prompt(task.chunk.prompt, k) if is_shout(task.chunk) else task.chunk.prompt
        x = self.engine.speak(self.tts, prompt, voices.folder(self.s, task.voice) / c.file, c.text,
                              task.language, seed, SR, squeeze(task))  # fmt: skip
        return self._store(x, seed=seed, clip=c.style)

    def convert(self, task: Task, take: Take) -> Take | None:
        folder = voices.folder(self.s, task.voice)
        index = folder / task.voice.rvc_index if task.voice.rvc_index else None
        x = self.engine.convert(self.rvc, take.path, SR, checkpoint=folder / task.voice.rvc_model, index=index)
        return self._store(x, seed=take.seed, clip=take.clip, converted=True)

    def score(self, pairs: list[tuple[Task, Take]], step: Callable[[float], None]) -> None:
        """Nejdřív všechny přepisy, pak všechny otisky: modely se na kartě vystřídají jen jednou."""
        for n, (task, t) in enumerate(pairs):
            step(0.7 * n / len(pairs))
            if self.asr:
                heard = self.engine.transcribe(self.asr, self._mono16(t.path), task.language)["text"]
                t.cer = char_error_rate(task.chunk.text, heard, task.language)
        for n, (task, t) in enumerate(pairs):
            step(0.7 + 0.3 * n / len(pairs))
            if self.speaker:
                own = self.engine.voiceprint(self.speaker, self._mono16(t.path, 30))  # otisk bere nejvýš 30 s
                t.similarity = float(self._voiceprint(task.voice) @ own)
            if is_shout(task.chunk):
                t.lift = self._lift(task.voice, t.path)
            t.score = score(t, task, self.s)

    def _lift(self, v: Voice, path: Path) -> float:
        usual = analyze.typical_pitch(*audio.load(voices.folder(self.s, v) / voices.clip(v, "neutral").file, 16000))
        now = analyze.typical_pitch(*audio.load(path, 16000))
        return float(12 * np.log2(now / usual)) if now and usual else 0.0

    def _mono16(self, path: Path, seconds: float | None = None) -> Path:
        x, sr = audio.load(path, 16000, seconds=seconds)
        return audio.save(self._file(), x, sr)


def squeeze(task: Task) -> float | None:
    """Délka, na kterou má model větu stlačit. Krátkou repliku nenatahuje a pod 80 % běžné délky nejde: polykal by slova."""
    usual = len(task.chunk.text) / 12  # OmniVoice čte česky 11 až 12 znaků za sekundu
    if task.max_seconds is None or usual <= task.max_seconds:
        return None
    return max(task.max_seconds, usual * 0.8)


def similarity_weight(seconds: float) -> float:
    """Podobnost na krátkých kusech kolísá (tentýž člověk, 3 s: 0,03–0,85), plnou váhu má od 8 s."""
    return float(np.clip((seconds - 2) / 6, 0, 1))


def is_shout(c: Chunk) -> bool:
    return c.style == "strong" and len(c.text) < 80 and c.text.rstrip('“”" ').endswith("!")


def shout_prompt(prompt: str, k: int) -> str:
    """Modely reagují na interpunkci různě, proto každý druhý pokus zkusí „!!!“ místo „?!“ nebo „!“."""
    return re.sub(r"[?!]+([“”\"]*\s*)$", r"!!!\1", prompt) if k % 2 else prompt


def score(t: Take, task: Task, s: Settings) -> float:
    value = 0.0
    if t.cer is not None:
        value -= 2.0 * t.cer
    if t.similarity is not None:
        value += t.similarity * similarity_weight(t.seconds)
    expected = max(len(task.chunk.text) / 14, 0.4)  # běžné české čtení je asi 14 znaků za sekundu
    off = abs(np.log2(max(t.seconds, 0.1) / expected))
    value -= 0.3 * max(0.0, off - 0.6)  # zaseknutí, zopakování nebo spolknutí konce
    if task.max_seconds and t.seconds > task.max_seconds:
        value -= 0.5 * (t.seconds / task.max_seconds - 1)
    if t.lift is not None:
        value += 0.04 * float(np.clip(t.lift, -4, 10))  # ze srozumitelných pokusů vyhraje ten, kde hlas vyletí
    return value


def good(t: Take, task: Task, s: Settings) -> bool:
    if t.cer is not None and t.cer > s.speech.max_cer and t.cer * len(task.chunk.text) > 2:
        return False
    limit = task.voice.min_similarity if task.voice.min_similarity is not None else s.speech.min_similarity
    return t.similarity is None or t.seconds < 8 or t.similarity >= limit


def _part(progress: Progress, start: float, width: float, message: str) -> Callable[[float], None]:
    return lambda x: progress(start + width * x, message)


def render(studio: Studio, tasks: list[Task], progress: Progress) -> list[Take]:
    """Nejlepší pokus pro každý kus. Práce jde po modelech, aby se na kartě zbytečně nestřídaly."""
    best: dict[int, Take] = {}
    p = studio.preset
    for turn in range(p.rounds):
        todo = [i for i, t in enumerate(tasks) if i not in best or not good(best[i], t, studio.s)]
        if not todo:
            break
        takes: dict[int, list[Take]] = {i: [] for i in todo}
        base, part = 100 * turn / p.rounds, 100 / p.rounds
        label = "Mluvím" if not turn else f"Opravuji, kolo {turn + 1}"
        for n, i in enumerate(todo):
            tries = p.takes * 3 if p.check and is_shout(tasks[i].chunk) else p.takes
            for k in range(tries):
                progress(base + part * 0.6 * (n + k / tries) / len(todo), f"{label}: {n + 1}/{len(todo)}")
                if take := studio.generate(tasks[i], 1000 * (turn + 1) + k, turn, k):
                    takes[i].append(take)
        if p.check:
            pairs = [(tasks[i], t) for i in todo for t in takes[i]]
            studio.score(pairs, _part(progress, base + part * 0.6, part * 0.15, "Kontroluji výslovnost a barvu"))
        with_rvc = [i for i in todo if studio.rvc and tasks[i].voice.rvc_model and takes[i]]
        converted: list[tuple[int, Take, Take]] = []
        for n, i in enumerate(with_rvc):
            progress(base + part * (0.75 + 0.15 * n / len(with_rvc)), f"Ladím barvu: {n + 1}/{len(with_rvc)}")
            top = max(takes[i], key=lambda t: t.score)
            if new := studio.convert(tasks[i], top):
                converted.append((i, top, new))
        studio.score([(tasks[i], new) for i, _, new in converted],
                     _part(progress, base + part * 0.9, part * 0.1, "Kontroluji převedené kusy"))  # fmt: skip
        for i, top, new in converted:
            # převod smí zlepšit barvu, ale nesmí zhoršit srozumitelnost
            if new.cer is None or top.cer is None or new.cer <= top.cer + 0.02:
                takes[i].append(new)
        for i in todo:
            options = takes[i] + ([best[i]] if i in best else [])
            if options:
                best[i] = max(options, key=lambda t: t.score)
    missing = [t.chunk.text[:40] for i, t in enumerate(tasks) if i not in best]
    if missing:
        raise DabbiError("EMPTY_OUTPUT", f"Model nic nevyslovil u {len(missing)} úseků, první: „{missing[0]}“.",
                         "Zkus jiný model nebo text přeformuluj.")  # fmt: skip
    return [best[i] for i in range(len(tasks))]


def open_models(s: Settings, model: str | None, quality: Quality, used: list[Voice]) -> dict[str, Model | None]:
    preset = PRESETS[quality]
    got: dict[str, Model | None] = {"tts": catalog.pick("speech", s, model or s.speech.model)}
    got["asr"] = catalog.pick("asr", s) if preset.check else None
    got["speaker"] = catalog.pick("speaker", s) if preset.check else None
    got["rvc"] = catalog.pick("convert", s, "rvc") if preset.convert and any(v.rvc_model for v in used) else None
    return got


def assemble(tasks: list[Task], takes: list[Take]) -> np.ndarray:
    """Vyrovná hlasitost kusů, přidá tempo a zesílení z plánu a vloží pauzy."""
    level = -20.0
    parts: list[np.ndarray] = []
    for task, take in zip(tasks, takes, strict=True):
        x, _ = audio.load(take.path, SR)
        x = audio.stretch(x, SR, task.chunk.speed)
        x = x * 10 ** ((level - audio.rms_db(x, SR) + task.chunk.gain_db) / 20)
        parts += [x, np.zeros(int(task.chunk.pause_s * SR), dtype=np.float32)]
    out = np.concatenate(parts[:-1])
    peak = np.abs(out).max()
    return out / peak * 0.98 if peak > 0.98 else out


def summary(tasks: list[Task], takes: list[Take], s: Settings) -> dict:
    cers = [t.cer for t in takes if t.cer is not None]
    long_ = [(t.similarity, t.seconds) for t in takes if t.similarity is not None and t.seconds >= 4]
    weak = [t.chunk.text[:60] for t, k in zip(tasks, takes, strict=True) if not good(k, t, s)]
    return {
        "pieces": len(takes),
        "cer": round(float(np.mean(cers)), 3) if cers else None,
        "similarity": round(float(np.average([a for a, _ in long_], weights=[b for _, b in long_])), 3) if long_ else None,
        "converted": sum(t.converted for t in takes),
        "check_by_ear": weak,
    }


def say(s: Settings, text: str, voice_id: str, kind: Kind, quality: Quality, model: str | None, name: str,
        progress: Progress) -> dict:  # fmt: skip
    v = voices.load(s, voice_id)
    voices.require_consent(v)
    if len(text) > MAX_TEXT:
        raise DabbiError("TOO_LONG", f"Text má {len(text)} znaků, nejvýš {MAX_TEXT}.", "Rozděl ho po kapitolách.")
    units, notes = plan(text, kind, v.language)
    if not units:
        raise DabbiError("NO_TEXT", "Text je prázdný.")
    used = open_models(s, model, quality, [v])
    tasks = [Task(c, v, v.language) for c in chunks(units, used["tts"])]
    with workdir(s) as tmp:
        progress(0, "Spouštím engine")
        with Engine(s, [m for m in used.values() if m]) as engine:
            studio = Studio(s, engine, Path(tmp), preset=PRESETS[quality], **used)
            takes = render(studio, tasks, progress)
        progress(97, "Skládám a vyrovnávám hlasitost")
        rough = audio.save(Path(tmp) / "slozeno.wav", assemble(tasks, takes), SR)
        stem = f"{datetime.now():%Y-%m-%d}-{audio.slug(name or text[:40])}"
        out = audio.master(rough, audio.free_path(s.outputs_dir / f"{stem}.wav"), s.speech.loudness_lufs)
    result = {"file": str(out), "seconds": round(float(audio.probe(out)["format"]["duration"]), 1),
              "voice": v.id, "model": used["tts"].name, "license": used["tts"].license,
              **summary(tasks, takes, s), "check_text": notes}  # fmt: skip
    record = result | {"synthetic": True, "consent": v.consent.model_dump(mode="json"), "kind": kind, "quality": quality,
                       "parts": [{"text": t.chunk.text, "pause_s": t.chunk.pause_s, **k.info()}
                                 for t, k in zip(tasks, takes, strict=True)]}  # fmt: skip
    out.with_suffix(".json").write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def recolor(s: Settings, source: Path, voice_id: str, progress: Progress) -> dict:
    """Převede hotovou řeč na uložený hlas, intonace zůstane z originálu."""
    v = voices.load(s, voice_id)
    voices.require_consent(v)
    m = catalog.pick("convert", s, "rvc" if v.rvc_model else "seed-vc")
    with workdir(s) as tmp:
        progress(5, "Spouštím engine")
        x, _ = audio.load(source, SR)
        clean = audio.save(Path(tmp) / "vstup.wav", x, SR)
        folder = voices.folder(s, v)
        with Engine(s, [m]) as engine:
            progress(20, "Převádím hlas")
            y = engine.convert(m, clean, SR, reference=folder / voices.clip(v, "neutral").file,
                               checkpoint=folder / v.rvc_model if v.rvc_model else None,
                               index=folder / v.rvc_index if v.rvc_index else None)  # fmt: skip
        progress(90, "Vyrovnávám hlasitost")
        rough = audio.save(Path(tmp) / "prevod.wav", y, SR)
        target = audio.free_path(s.outputs_dir / f"{datetime.now():%Y-%m-%d}-{audio.slug(source.stem)}-{v.id}.wav")
        out = audio.master(rough, target, s.speech.loudness_lufs)
    return {"file": str(out), "seconds": round(len(y) / SR, 1), "voice": v.id, "model": m.name, "license": m.license}


def finish_voice(s: Settings, v: Voice, progress: Progress) -> Voice:
    """Doplní přepis ukázek a z jejich vzájemné podobnosti odhadne práh pro kontrolu."""
    asr, speaker = catalog.pick("asr", s), catalog.pick("speaker", s)
    folder = voices.folder(s, v)
    with workdir(s) as tmp, Engine(s, [asr, speaker]) as engine:
        prints = []
        for n, c in enumerate(v.clips):
            progress(100 * n / len(v.clips), f"Přepisuji ukázky: {n + 1}/{len(v.clips)}")
            x, sr = audio.load(folder / c.file, 16000)
            mono = audio.save(Path(tmp) / f"{n}.wav", x, sr)
            c.text = c.text or engine.transcribe(asr, mono, v.language)["text"]
            prints.append(engine.voiceprint(speaker, mono))
    if len(prints) > 1:
        same = [float(a @ b) for i, a in enumerate(prints) for b in prints[i + 1 :]]
        # klon se nikdy nepodobá víc než člověk sám sobě, proto rezerva
        v.min_similarity = round(max(s.speech.min_similarity, float(np.median(same)) - 0.2), 2)
    voices.save(s, v)
    return v
