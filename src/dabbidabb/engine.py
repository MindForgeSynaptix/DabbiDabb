"""Ovládání programu audio.cpp: spustí jeho server, pošle práci a po ní ho zase zavře."""

import atexit
import base64
import ctypes
import json
import logging
import os
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
from filelock import FileLock, Timeout

from dabbidabb import audio
from dabbidabb.catalog import Model
from dabbidabb.config import Settings, command
from dabbidabb.errors import DabbiError

log = logging.getLogger(__name__)


def free_vram_mib() -> int | None:
    try:
        out, _ = audio.run_tool("nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits")
        return int(out.decode().split()[0])
    except (DabbiError, ValueError, IndexError):
        return None


def fits_at_once(models: list[Model], limit: int, free: int | None) -> int:
    """Kolik modelů smí zůstat v grafické paměti naráz, aby se tam vešly i ty největší."""
    sizes = sorted((m.vram_mib for m in models), reverse=True)
    while limit > 1 and free is not None and sum(sizes[:limit]) > free:
        limit -= 1
    return limit


def child_pids(parent: int) -> list[int]:
    """Přímí potomci procesu (jen Windows): engine spuštěný přes program, který půjčuje kartu."""
    if os.name != "nt":
        return []

    class Entry(ctypes.Structure):  # PROCESSENTRY32W
        _fields_ = [("size", ctypes.c_uint32), ("usage", ctypes.c_uint32), ("pid", ctypes.c_uint32),
                    ("heap", ctypes.c_size_t), ("module", ctypes.c_uint32), ("threads", ctypes.c_uint32),
                    ("parent", ctypes.c_uint32), ("priority", ctypes.c_long), ("flags", ctypes.c_uint32),
                    ("name", ctypes.c_wchar * 260)]  # fmt: skip

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    snapshot = ctypes.c_void_p(k.CreateToolhelp32Snapshot(2, 0))  # TH32CS_SNAPPROCESS
    if snapshot.value == ctypes.c_void_p(-1).value:
        return []
    entry, found = Entry(size=ctypes.sizeof(Entry)), []
    try:
        more = k.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if entry.parent == parent:
                found.append(entry.pid)
            more = k.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        k.CloseHandle(snapshot)
    return found


def _kill(pid: int) -> None:
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=audio.NO_WINDOW)


class Engine:
    """`with Engine(s, [modely]) as e:` drží server jen po dobu práce, aby grafická karta nezůstala obsazená."""

    def __init__(self, s: Settings, models: list[Model]) -> None:
        self.s, self.models = s, list({m.id: m for m in models}.values())
        self._proc: subprocess.Popen | None = None
        self._url = ""
        s.data_dir.mkdir(parents=True, exist_ok=True)
        self._lock = FileLock(s.data_dir / ".engine.lock")

    def __enter__(self) -> "Engine":
        try:
            # Golem i Claude Code mají každý svůj server; na kartě smí pracovat jen jeden
            self._lock.acquire(timeout=self.s.engine.request_timeout_s)
        except Timeout:
            raise DabbiError("ENGINE_BUSY", "Engine už dlouho používá jiná úloha.", "Zkus to později.") from None
        try:
            self._start()
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_: object) -> None:
        self._stop()
        self._lock.release()

    def _start(self) -> None:
        cfg = self.s.engine
        if not cfg.exe.is_file():
            raise DabbiError("ENGINE_MISSING", f"Chybí program {cfg.exe.name}.",
                             f"Uživatel ho stáhne příkazem: {command('stahni', 'engine')}")  # fmt: skip
        need = max(m.vram_mib for m in self.models)
        free = free_vram_mib() if cfg.backend == "cuda" else None
        if free is not None and free < need and not cfg.wrapper:
            raise DabbiError("NO_VRAM", f"Na grafické kartě je volných {free} MiB, potřeba je asi {need} MiB.",
                             "Zavři program, který kartu používá, vyber menší model (omnivoice), nebo nastav "
                             "engine.wrapper, aby kartu půjčil Golem.")  # fmt: skip
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        config = {
            "host": "127.0.0.1", "port": port, "backend": cfg.backend, "threads": cfg.threads, "lazy_load": True,
            "max_loaded_models": fits_at_once(self.models, cfg.max_loaded_models, need if cfg.wrapper else free),
            "models": [{"id": m.id, "family": m.family, "path": str(m.path(self.s)), "task": m.task, "mode": "offline",
                        **({"session_options": m.session_options} if m.session_options else {})}
                       for m in self.models],
        }  # fmt: skip
        path = self.s.data_dir / ".engine.json"
        path.write_text(json.dumps(config, indent=1), encoding="utf-8")
        self._url = f"http://127.0.0.1:{port}"
        direct = [str(cfg.exe), "--config", str(path)]
        if not cfg.wrapper:
            return self._launch(direct, cfg.start_timeout_s)
        try:
            # s půjčováním karty se čeká i na to, než ji Golem uvolní
            self._launch([a.replace("{vram}", str(need)) for a in cfg.wrapper] + direct, cfg.request_timeout_s)
        except DabbiError as e:
            if e.code != "ENGINE_FAILED" or cfg.backend != "cuda":
                raise
            # Golem neběží, takže není kdo by kartu půjčil: stačí, když je volná
            free = free_vram_mib()
            if free is not None and free < need:
                raise DabbiError(
                    "NO_VRAM",
                    f"Kartu se nepodařilo půjčit a volných je jen {free} MiB z {need} MiB.",
                    f"Spusť Golema, nebo zavři program, který kartu používá. {e.message}",
                ) from e
            log.warning("kartu se nepodařilo půjčit, engine startuje přímo: %s", e.message)
            self._launch(direct, cfg.start_timeout_s)

    def _launch(self, command: list[str], limit_s: float) -> None:
        cfg = self.s.engine
        logfile = (self.s.data_dir / "engine.log").open("wb")
        self._proc = subprocess.Popen(command, cwd=cfg.exe.parent, stdin=subprocess.DEVNULL, stdout=logfile,
                                      stderr=subprocess.STDOUT, creationflags=audio.NO_WINDOW)  # fmt: skip
        logfile.close()
        atexit.register(self._stop)
        deadline = time.monotonic() + limit_s
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                raise DabbiError("ENGINE_FAILED", "Engine se nespustil: " + self._log_tail(), "Celý záznam: engine.log")
            try:
                with urllib.request.urlopen(self._url + "/health", timeout=2) as r:
                    if json.load(r).get("status") == "ok":
                        return
            except OSError:
                time.sleep(0.2)
        raise DabbiError("ENGINE_FAILED", "Engine nenaběhl včas: " + self._log_tail())

    def _stop(self) -> None:
        proc, self._proc = self._proc, None
        atexit.unregister(self._stop)
        if proc and proc.poll() is None:
            if os.name == "nt":
                # nejdřív jen engine: program, který kartu půjčil, ji pak vrátí sám a hned
                children = child_pids(proc.pid)
                for pid in children:
                    _kill(pid)
                try:
                    proc.wait(timeout=20 if children else 0)
                except subprocess.TimeoutExpired:
                    _kill(proc.pid)
            else:
                proc.terminate()
            proc.wait(timeout=20)

    def _log_tail(self) -> str:
        try:
            return (self.s.data_dir / "engine.log").read_text("utf-8", "replace").strip()[-400:]
        except OSError:
            return ""

    def run(self, model: Model, options: dict[str, Any] | None = None, **request: Any) -> dict[str, Any]:
        body = {"model": model.id, "request": {k: v for k, v in request.items() if v is not None}}
        if options:
            body["request"]["options"] = options
        req = urllib.request.Request(self._url + "/v1/tasks/run", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})  # fmt: skip
        try:
            with urllib.request.urlopen(req, timeout=self.s.engine.request_timeout_s) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")
            try:
                text = json.loads(text)["error"]["message"]
            except (ValueError, KeyError, TypeError):
                pass
            raise DabbiError("ENGINE_REFUSED", f"{model.name}: {text[:400]}") from e
        except OSError as e:
            raise DabbiError("ENGINE_FAILED", f"{model.name}: spojení spadlo ({e}). {self._log_tail()}") from e

    # ---- jednotlivé práce ----
    def speak(self, m: Model, prompt: str, reference: Path, reference_text: str, language: str, seed: int, sr: int,
              seconds: float | None = None) -> np.ndarray:  # fmt: skip
        opts: dict[str, Any] = {"seed": seed}
        if seconds and m.supports_duration:
            opts["duration_sec"] = round(seconds, 2)
        out = self.run(m, opts, text=prompt, voice_ref=str(reference), language=self._language(m, language),
                       reference_text=reference_text or None if m.uses_reference_text else None)  # fmt: skip
        return self._audio(m, out, sr)

    def convert(self, m: Model, source: Path, sr: int, reference: Path | None = None, checkpoint: Path | None = None,
                index: Path | None = None) -> np.ndarray:  # fmt: skip
        if m.family == "rvc":
            if not checkpoint:
                raise DabbiError("NO_RVC", "Hlas nemá natrénovaný převodník RVC.", "Postup: docs/07-navod.md, část 5.")
            opts: dict[str, Any] = {"voice_model_path": str(checkpoint)}
            if index:
                opts |= {"retrieval_index_file": str(index), "retrieval_blend": 0.5}
            return self._audio(m, self.run(m, opts, audio=str(source)), sr)
        return self._audio(m, self.run(m, audio=str(source), voice_ref=str(reference), task_route="v2_vc"), sr)

    def enhance(self, m: Model, source: Path, sr: int) -> np.ndarray:
        return self._audio(m, self.run(m, audio=str(source)), sr)

    def transcribe(self, m: Model, source: Path, language: str | None = None) -> dict[str, Any]:
        out = self.run(m, audio=str(source), language=self._language(m, language))
        rate = out.get("sample_rate") or 16000
        words = [{"text": w["word"], "start": w["start_sample"] / rate, "end": w["end_sample"] / rate}
                 for w in out.get("words") or []]  # fmt: skip
        return {"text": out.get("text", ""), "words": words, "language": out.get("language")}

    def speakers(self, m: Model, source: Path) -> list[dict[str, Any]]:
        out = self.run(m, audio=str(source))
        rate = out.get("sample_rate") or 16000
        return [{"speaker": t["speaker_id"], "start": t["start_sample"] / rate, "end": t["end_sample"] / rate}
                for t in out.get("speaker_turns") or []]  # fmt: skip

    def separate(self, m: Model, source: Path, sr: int) -> dict[str, np.ndarray]:
        stems = {}
        for item in self.run(m, audio=str(source)).get("named_audio_outputs") or []:
            # dokumentace enginu pole neuvádí, proto se berou obě obvyklá jména
            name = str(item.get("id") or item.get("name") or "").lower()
            data = item.get("audio") or item.get("payload")
            if data:
                stems[name] = audio.from_wav_bytes(base64.b64decode(data), sr)
        return stems

    def voiceprint(self, m: Model, source: Path) -> np.ndarray:
        for a in self.run(m, audio=str(source)).get("artifacts") or []:
            if a.get("kind") == "speaker_embedding":
                v = np.frombuffer(base64.b64decode(a["payload"]), dtype="<f4")
                return v / (np.linalg.norm(v) + 1e-9)
        raise DabbiError("ENGINE_REFUSED", f"{m.name} nevrátil otisk hlasu.")

    @staticmethod
    def _language(m: Model, code: str | None) -> str | None:
        """Každý model chce jazyk jinak: celým jménem, kódem, nebo si ho pozná sám."""
        return {"name": LANGUAGES.get(code or "", code), "code": code}.get(m.language_tag)

    def _audio(self, m: Model, out: dict[str, Any], sr: int) -> np.ndarray:
        if not out.get("audio"):
            raise DabbiError("ENGINE_REFUSED", f"{m.name} nevrátil žádný zvuk.")
        return audio.from_wav_bytes(base64.b64decode(out["audio"]), sr)


LANGUAGES = {"cs": "Czech", "sk": "Slovak", "en": "English", "de": "German", "pl": "Polish", "fr": "French",
             "es": "Spanish", "it": "Italian", "uk": "Ukrainian", "ru": "Russian"}  # fmt: skip


def workdir(s: Settings) -> tempfile.TemporaryDirectory:
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(prefix=".prace-", dir=s.data_dir, ignore_cleanup_errors=True)
