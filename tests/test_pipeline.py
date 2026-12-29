import argparse
import io
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from conftest import speechlike

from dabbidabb import audio, catalog, cli, dubbing, engine, speech, voices
from dabbidabb.engine import Engine, fits_at_once
from dabbidabb.errors import DabbiError
from dabbidabb.prosody import Chunk


def quiet(*_):
    pass


def calls(cfg):
    return [json.loads(x) for x in (cfg.data_dir / "calls.jsonl").read_text(encoding="utf-8").splitlines()]


TEXT = "Byl jednou jeden král a ten měl tři dcery, všechny krásné. „Kdo mi přinese živou vodu?“ zeptal se. Nikdo neodpověděl!"


def test_say_picks_the_understandable_take(cfg, voice):
    r = speech.say(cfg, TEXT, "vypravec", "pohadka", "bezna", None, "král", quiet)
    assert r["cer"] == 0 and r["check_by_ear"] == []  # první pokus (seed 1000) je schválně nesrozumitelný
    record = json.loads(Path(r["file"]).with_suffix(".json").read_text(encoding="utf-8"))
    assert all(p["seed"] % 1000 for p in record["parts"]) and record["synthetic"] and record["consent"]["status"] == "granted"
    assert audio.loudness(Path(r["file"]))["lufs"] == pytest.approx(-16, abs=1.5)
    tags = audio.probe(r["file"])["format"].get("tags", {})
    assert "Synthetic" in json.dumps(tags)
    assert not list(cfg.data_dir.glob(".prace-*"))


def test_failed_piece_gets_another_round_with_another_clip(cfg, voice):
    r = speech.say(cfg, "ROZBITY kus, který napoprvé nejde přečíst a musí se zopakovat znovu.", "vypravec", "neutralni", "bezna",
                   None, "", quiet)  # fmt: skip
    spoken = [c["request"] for c in calls(cfg) if c["model"] == "moss-local"]
    assert {x["options"]["seed"] // 1000 for x in spoken} == {1, 2}
    assert len({x["voice_ref"] for x in spoken}) == 2
    assert r["cer"] == 0


def test_converter_pass_wins_when_it_improves_the_colour(cfg, voice, tmp_path):
    (tmp_path / "v.pth").write_bytes(b"x")
    text = "Tohle je dost dlouhá věta na to, aby se dala spolehlivě změřit podobnost hlasu, a proto ještě chvíli pokračuje dál."
    before = speech.say(cfg, text, "vypravec", "neutralni", "bezna", None, "", quiet)
    voices.attach_rvc(cfg, voice, tmp_path / "v.pth", None)
    after = speech.say(cfg, text, "vypravec", "neutralni", "bezna", None, "", quiet)
    assert before["converted"] == 0 and after["converted"] == after["pieces"]
    assert after["similarity"] > before["similarity"]
    assert before["file"] != after["file"]


def test_finish_voice_transcribes_clips(cfg, voice):
    v = speech.finish_voice(cfg, voice, quiet)
    assert all(c.text for c in v.clips) and 0.55 <= v.min_similarity <= 0.85


def test_recolor_uses_reference_without_training(cfg, voice, tmp_path):
    src = audio.save(tmp_path / "ja.wav", speechlike(5), 44100)
    r = speech.recolor(cfg, src, "vypravec", quiet)
    assert r["model"] == "Seed-VC" and r["seconds"] == pytest.approx(5, abs=0.1)


def test_engine_stops_and_reports_refusal(cfg):
    m = catalog.models()["parakeet"]
    with Engine(cfg, [m]) as e:
        proc = e._proc
        with pytest.raises(DabbiError, match="AssertionError"):
            e.transcribe(m, audio.save(cfg.data_dir / "x.wav", speechlike(1), 44100))
    assert proc.poll() is not None


def lender(*args):
    # python z .venv je jen spouštěč dalšího pythonu; golem.exe je program sám
    return [sys._base_executable, str(Path(__file__).with_name("fake_lender.py")), *args]


def test_borrowed_card_is_returned_right_away(cfg, tmp_path):
    returned = tmp_path / "vraceno.txt"
    cfg.engine.wrapper = lender(str(returned)) + cfg.engine.wrapper
    with Engine(cfg, [catalog.models()["omnivoice"]]):
        assert not returned.exists()
    assert returned.exists()  # program, který kartu půjčil, se nesmí zabít dřív, než ji vrátí


def test_without_golem_a_free_card_is_enough(cfg, tmp_path, monkeypatch):
    start = tmp_path / "engine" / "primo.cmd"
    start.write_text(f'@"{sys.executable}" "{Path(__file__).with_name("fake_engine.py")}" %*\n', encoding="utf-8")
    cfg.engine.exe, cfg.engine.backend, cfg.engine.wrapper = start, "cuda", lender("nikdo")
    monkeypatch.setattr(engine, "free_vram_mib", lambda: 8000)
    with Engine(cfg, [catalog.models()["omnivoice"]]) as e:
        assert e._proc and e._proc.args[0] == str(start)
    monkeypatch.setattr(engine, "free_vram_mib", lambda: 500)
    with pytest.raises(DabbiError, match="půjčit") as err, Engine(cfg, [catalog.models()["omnivoice"]]):
        pass
    assert err.value.code == "NO_VRAM" and "démon neběží" in err.value.hint


def test_models_take_turns_and_fit_the_card(cfg, voice, tmp_path):
    (tmp_path / "v.pth").write_bytes(b"x")
    voices.attach_rvc(cfg, voice, tmp_path / "v.pth", None)
    long_text = " ".join(
        f"Tohle je věta číslo {w} a má dost slov na to, aby stála sama." for w in ("jedna", "dvě", "tři", "čtyři") * 3
    )
    r = speech.say(cfg, long_text, "vypravec", "neutralni", "bezna", None, "", quiet)
    order = [c["model"] for c in calls(cfg)]
    switches = sum(a != b for a, b in zip(order, order[1:], strict=False))
    assert r["pieces"] > 2 and switches == 5  # řeč, přepis, otisk, převod, přepis, otisk
    big, small = catalog.models()["moss-local"], catalog.models()["parakeet"]
    assert fits_at_once([big, small], 2, 7700) == 1 and fits_at_once([big, small], 2, 12000) == 2
    assert fits_at_once([small, small], 2, None) == 2


def test_clean_command_writes_a_new_file(cfg, tmp_path, monkeypatch, capsys):
    src = audio.save(tmp_path / "hluk.wav", speechlike(2), 44100)
    cli.cmd_clean(cfg, argparse.Namespace(soubor=str(src)))
    assert (tmp_path / "hluk-cisty.wav").is_file() and src.is_file()


def test_consent_cannot_be_given_by_a_program(cfg, voice, monkeypatch):
    voices.revoke(cfg, voice)
    pipe, empty = io.StringIO("Jan Zkušební\ntest\n\n\n"), io.StringIO("")
    empty.isatty = lambda: True  # takhle vypadá NUL ve Windows
    for stdin in (pipe, empty):
        monkeypatch.setattr("sys.stdin", stdin)
        with pytest.raises(DabbiError, match="člověk"):
            cli.cmd_consent(cfg, argparse.Namespace(hlas="vypravec"))
    assert voices.load(cfg, "vypravec").consent.status == "revoked"


def test_consent_survives_typos(cfg, voice, monkeypatch, capsys):
    voices.revoke(cfg, voice)
    voice.owner = "Jméno Příjmení"  # opsaný vzor z návodu
    voices.save(cfg, voice)
    answers = iter(["Karel Zkušební", "Karel Zkušební", "dabing, čtení", "zítra", "1. 1. 2020", "20990101,", ""])
    monkeypatch.setattr(cli, "_typed", lambda _: next(answers))
    cli.cmd_consent(cfg, argparse.Namespace(hlas="vypravec"))
    v = voices.load(cfg, "vypravec")
    assert v.owner == v.consent.person == "Karel Zkušební" and v.consent.status == "granted"
    assert str(v.consent.until) == "2099-01-01" and v.consent.purposes == ["dabing", "čtení"]
    assert "Platí do 1. 1. 2099" in capsys.readouterr().out
    with pytest.raises(DabbiError, match="jen vzor"):
        voices.create(cfg, "Jiný", "Jméno Příjmení", cfg.data_dir / "nic.wav")


def test_missing_parts_have_a_command(cfg):
    catalog.models()["parakeet"].path(cfg).unlink()
    with pytest.raises(DabbiError) as e:
        catalog.pick("asr", cfg)
    assert "stahni parakeet" in e.value.hint
    cfg.engine.exe.unlink()
    with pytest.raises(DabbiError, match="Chybí program"), Engine(cfg, [catalog.models()["dbs"]]):
        pass


def test_dubbing_end_to_end(cfg, voice, video):
    r = dubbing.prepare(cfg, video, "cs", None, "", quiet)
    assert r["project"] == "moje-video" and r["speakers"] == ["speaker_0", "speaker_1"]
    page = dubbing.script(cfg, "moje-video")
    assert [x["source"] for x in page["lines"]] == ["Good morning everyone.", "How are you today?", "I am fine."]
    with pytest.raises(DabbiError, match="Chybí překlad"):
        dubbing.finish(cfg, "moje-video", "bezna", None, quiet)
    lines = [
        {"id": 1, "target": "Dobré ráno."},
        {"id": 2, "target": "Jak se dnes máte?"},
        {"id": 3, "target": "Mám se výborně, " * 6},
    ]
    saved = dubbing.update(cfg, "moje-video", lines, {"speaker_0": "vypravec", "speaker_1": "vypravec"})
    assert saved["untranslated"] == 0 and [x["id"] for x in saved["too_long"]] == [3]
    done = dubbing.finish(cfg, "moje-video", "bezna", None, quiet)
    assert [x["id"] for x in done["too_long"]] == [3]
    info = audio.probe(done["file"])
    assert {t["codec_type"] for t in info["streams"]} == {"video", "audio"}
    assert float(info["format"]["duration"]) == pytest.approx(7, abs=0.2)
    assert "Dobré ráno." in Path(done["subtitles"]).read_text(encoding="utf-8")
    with pytest.raises(DabbiError, match="už existuje"):
        dubbing.prepare(cfg, video, "cs", None, "", quiet)


def test_dubbing_needs_consent(cfg, voice, video):
    dubbing.prepare(cfg, video, "cs", None, "", quiet)
    voices.revoke(cfg, voice)
    lines = [{"id": i, "target": "Ano."} for i in (1, 2, 3)]
    dubbing.update(cfg, "moje-video", lines, {"speaker_0": "vypravec", "speaker_1": "vypravec"})
    with pytest.raises(DabbiError, match="odvolán"):
        dubbing.finish(cfg, "moje-video", "rychla", None, quiet)


def test_only_long_lines_are_squeezed(voice):
    def limit(text, seconds):
        return speech.squeeze(speech.Task(Chunk(text, text, "neutral", 0, 0, 1), voice, "cs", seconds))

    assert limit("Ano.", 3) is None and limit("Ano.", None) is None
    assert limit("x" * 60, 4.5) == 4.5  # běžně 5 s
    assert limit("x" * 60, 2) == 4  # víc už by polykal slova, zbytek nahlásí too_long


def test_line_splitting():
    words = [{"text": t, "start": a, "end": a + 0.3} for t, a in (("Jedna", 0), ("dvě.", 0.4), ("Po", 3), ("pauze", 3.4))]
    turns = [{"speaker": "a", "start": 0, "end": 3.35}, {"speaker": "b", "start": 3.35, "end": 5}]
    lines = dubbing.split_lines(words, turns, 5)
    assert [(x.speaker, x.source) for x in lines] == [("a", "Jedna dvě."), ("a", "Po"), ("b", "pauze")]
    assert lines[0].slot == pytest.approx(1.7) and lines[0].max_chars == 23
    assert np.isclose(lines[1].slot, 0.32)
