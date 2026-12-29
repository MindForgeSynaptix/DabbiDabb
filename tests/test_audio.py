import hashlib
import os
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest
from conftest import speechlike

from dabbidabb import analyze, audio, catalog, config, voices
from dabbidabb.errors import DabbiError


def test_analysis_finds_references_and_measures_pitch(tmp_path):
    x = speechlike(60)
    path = audio.save(tmp_path / "hlas.wav", x, 44100)
    r = analyze.analyze(path)
    assert 110 < r["pitch_median_hz"] < 132
    assert r["seconds"] == 60 and 45 < r["speech_seconds"] < 60
    assert r["clipped_samples"] == 0 and r["bandwidth_hz"] >= 16000
    assert r["verdict"] == "dobrá"
    refs = r["references"]
    assert {x["style"] for x in refs} == {"neutral", "lively", "strong", "calm"}
    spans = sorted((x["start_s"], x["start_s"] + x["seconds"]) for x in refs)
    assert all(b[0] >= a[1] - 0.11 for a, b in zip(spans, spans[1:], strict=False))
    assert all(8 <= x["seconds"] <= 20.2 for x in refs)


def test_analysis_reports_bad_recordings(tmp_path):
    x = speechlike(30)
    loud = analyze.analyze(audio.save(tmp_path / "a.wav", np.clip(x * 12, -1, 1), 44100))
    assert any("Přebuzení" in f for f in loud["findings"]) and loud["verdict"] == "špatná"
    phone = analyze.analyze(audio.save(tmp_path / "b.wav", speechlike(30, 8000), 8000))
    assert any("Chybí výšky" in f for f in phone["findings"])
    noise = np.random.default_rng(0).normal(0, 0.02, len(x))
    noisy = analyze.analyze(audio.save(tmp_path / "c.wav", x + noise, 44100))
    assert any("Šum" in f for f in noisy["findings"])


def test_dataset_is_cut_in_pauses(tmp_path):
    path = audio.save(tmp_path / "hlas.wav", speechlike(45), 44100)
    r = analyze.cut_dataset(path, tmp_path / "dataset")
    files = sorted((tmp_path / "dataset").glob("*.wav"))
    lengths = [len(audio.load(f)[0]) / 44100 for f in files]
    assert r["files"] == len(files) == 10 and max(lengths) <= 12.3 and sum(lengths) > 38


def test_stretch_trim_and_master(tmp_path):
    x = np.pad(speechlike(3), 44100)
    cut = audio.trim(x, 44100)
    assert 2.9 < len(cut) / 44100 < 3.2
    assert len(audio.stretch(cut, 44100, 1.2)) == pytest.approx(len(cut) / 1.2, rel=0.03)
    out = audio.master(audio.save(tmp_path / "a.wav", speechlike(12), 44100), tmp_path / "b.wav", -16)
    got = audio.loudness(out)
    assert got["lufs"] == pytest.approx(-16, abs=1) and got["peak_db"] <= -1


@pytest.mark.parametrize("path", ["\\\\server\\x.wav", "//server/x.wav", "https://a.cz/x.wav", "hlas.wav"])
def test_only_local_absolute_paths(cfg, path):
    with pytest.raises(DabbiError, match="cest"):
        audio.local_file(path, cfg, audio.AUDIO)


def test_allowed_dirs_and_extension(cfg, tmp_path):
    f = audio.save(tmp_path / "x" / "a.wav", speechlike(1), 44100)
    assert audio.local_file(str(f), cfg, audio.AUDIO) == f.resolve()
    cfg.allowed_dirs = [tmp_path / "jinam"]
    with pytest.raises(DabbiError, match="není povolená"):
        audio.local_file(str(f), cfg, audio.AUDIO)
    (tmp_path / "x.exe").write_bytes(b"")
    cfg.allowed_dirs = []
    with pytest.raises(DabbiError, match="Přípona"):
        audio.local_file(str(tmp_path / "x.exe"), cfg, audio.AUDIO)


def test_voice_needs_consent(cfg, tmp_path):
    path = audio.save(tmp_path / "hlas.wav", speechlike(60), 44100)
    v, _ = voices.create(cfg, "Strýc Karel", "Karel Novák", path)
    assert v.id == "stryc-karel" and v.consent.status == "missing" and len(v.clips) == 4
    with pytest.raises(DabbiError, match="chybí souhlas"):
        voices.require_consent(voices.load(cfg, "stryc-karel"))
    voices.require_consent(voices.grant(cfg, v, ["pohádky"], None, ""))
    with pytest.raises(DabbiError, match="odvolán"):
        voices.require_consent(voices.revoke(cfg, v))
    with pytest.raises(DabbiError, match="už je uložený"):
        voices.create(cfg, "Strýc Karel", "Karel Novák", path)
    assert voices.load(cfg, "../stryc-karel").id == "stryc-karel"  # cesta ven ze složky hlasů nejde


def test_download_resumes_and_checks_hash(tmp_path):
    data = bytes(range(256)) * 9000
    src, sha = tmp_path / "zdroj.bin", hashlib.sha256(data).hexdigest()
    src.write_bytes(data)
    target = tmp_path / "models" / "m.gguf"
    catalog.fetch(src.as_uri(), len(data), sha, target, lambda *_: None)
    assert target.read_bytes() == data
    with pytest.raises(DabbiError, match="nesedí s otiskem"):
        catalog.fetch(src.as_uri(), len(data), "0" * 64, tmp_path / "zly.gguf", lambda *_: None)
    assert not (tmp_path / "zly.gguf").exists() and not (tmp_path / "zly.gguf.part").exists()


def test_archive_cannot_escape(tmp_path):
    with zipfile.ZipFile(tmp_path / "a.zip", "w") as z:
        z.writestr("../ven.txt", "x")
    with pytest.raises(DabbiError, match="mimo svou složku"):
        catalog.unpack(tmp_path / "a.zip", tmp_path / "in")


def test_catalog_is_consistent():
    all_ = catalog.models()
    assert all(len(m.sha256) == 64 and m.size > 0 for m in all_.values())
    assert all(x in all_ for members in catalog.sets().values() for x in members)
    assert {"speech", "asr", "speaker", "separate", "diarize"} <= {all_[x].role for x in catalog.sets()["dabing"]}


def test_golem_module_settings(tmp_path, monkeypatch):
    """Instalace z Golema zapíše cesty a půjčení karty; config.toml uživatele má přednost a zůstane."""
    golem, home = tmp_path / "Můj Golem", tmp_path / "program"
    home.mkdir()
    golem.mkdir()
    (golem / "golem.exe").write_bytes(b"")
    monkeypatch.setattr(config, "BASE_DIR", home)
    monkeypatch.setenv("PATH", "C:/jinde")
    for name in ("DABBIDABB_CONFIG", "DABBIDABB_DATA_DIR"):
        monkeypatch.delenv(name, raising=False)
    places = [golem / "data" / "dabbidabb", home / ".." / "engine", home / ".." / "models", golem / "tools"]
    config.connect_golem(golem, *places)
    s = config.load_settings()
    assert s.data_dir == golem / "data" / "dabbidabb" and s.engine.exe == tmp_path / "engine" / "audiocpp_server.exe"
    assert Path(s.engine.wrapper[0]) == golem / "golem.exe" and "{vram}" in s.engine.wrapper
    assert os.environ["PATH"].split(os.pathsep)[0] == str(golem / "tools")
    (home / "config.toml").write_text("[engine]\nthreads = 3\n", encoding="utf-8")
    config.connect_golem(tmp_path / "bez-programu", *places)
    s = config.load_settings()
    assert s.engine.threads == 3 and s.engine.wrapper == [] and s.engine.models_dir == tmp_path / "models"


def test_commands_for_the_user_work_from_any_folder(tmp_path, monkeypatch):
    scripts = tmp_path / "s mezerou"
    scripts.mkdir()
    monkeypatch.setattr(sys, "executable", str(scripts / "python.exe"))
    assert config.command("stav") == "uv run dabbidabb stav"
    (scripts / "dabbidabb.exe").write_bytes(b"")
    assert config.command("souhlas", "vypravec") == f'& "{scripts / "dabbidabb.exe"}" souhlas vypravec'
