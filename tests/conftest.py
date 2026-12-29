import subprocess
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from dabbidabb import audio, catalog, voices
from dabbidabb.config import EngineSettings, Settings, SpeechSettings


def speechlike(seconds: float, sr: int = 44100, seed: int = 1, hz: float = 120) -> np.ndarray:
    """Signál podobný řeči: tón s harmonickými, slabiky, pauzy po větách a kolísání výšky."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * sr)) / sr
    f0 = hz * 2 ** (3 * np.sin(2 * np.pi * t / 5.3) / 12)
    phase = 2 * np.pi * np.cumsum(f0) / sr
    x = sum(np.sin(k * phase) / k for k in range(1, 30))
    x = x * (0.55 + 0.45 * np.sin(2 * np.pi * 4 * t)) + rng.normal(0, 0.3, len(t))
    x[(t % 4.5) > 4.0] = 0
    return (0.12 * x * (1 + 0.3 * np.sin(2 * np.pi * t / 41)) + rng.normal(0, 1e-4, len(t))).astype(np.float32)


@pytest.fixture
def cfg(tmp_path: Path, monkeypatch) -> Settings:
    """Nastavení s náhradním enginem a prázdnými soubory místo modelů."""
    exe = tmp_path / "engine" / "audiocpp_server.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"")
    s = Settings(
        data_dir=tmp_path / "data",
        speech=SpeechSettings(model="moss-local"),
        engine=EngineSettings(exe=exe, models_dir=tmp_path / "models", backend="cpu", start_timeout_s=30, request_timeout_s=30,
                              wrapper=[sys.executable, str(Path(__file__).with_name("fake_engine.py"))]),
    )  # fmt: skip
    for m in catalog.models().values():
        m.path(s).parent.mkdir(parents=True, exist_ok=True)
        with m.path(s).open("wb") as f:
            f.truncate(0)
    monkeypatch.setattr(catalog.Model, "installed", lambda self, st: self.path(st).is_file())
    return s


@pytest.fixture
def voice(cfg: Settings) -> voices.Voice:
    """Hlas se souhlasem; jeho ukázky mají „barvu“, tedy tón 3 kHz."""
    v = voices.Voice(id="vypravec", name="Vypravěč", owner="Jan Zkušební", created=datetime.now().astimezone())
    t = np.arange(48000 * 9) / 48000
    for style in ("neutral", "strong"):
        x = 0.2 * np.sin(2 * np.pi * 150 * t) + 0.1 * np.sin(2 * np.pi * 3000 * t)
        audio.save(voices.folder(cfg, v) / f"ukazka-{style}.wav", x, 48000)
        v.clips.append(voices.RefClip(file=f"ukazka-{style}.wav", style=style, seconds=9))
    return voices.grant(cfg, v, ["test"], None, "")


@pytest.fixture
def video(tmp_path):
    sound = audio.save(tmp_path / "zvuk.wav", speechlike(7), 44100)
    out = tmp_path / "Moje video.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10:duration=7",
                    "-i", str(sound), "-c:v", "libx264", "-c:a", "aac", "-shortest", str(out)], check=True)  # fmt: skip
    return out
