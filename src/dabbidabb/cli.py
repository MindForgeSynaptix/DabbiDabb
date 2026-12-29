"""Příkazy pro terminál. Jen tady jde potvrdit souhlas, stahovat modely a připojit natrénovaný převodník."""

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

from dabbidabb import analyze, audio, catalog, engine, speech, voices
from dabbidabb.config import Settings, command, connect_golem, load_settings
from dabbidabb.errors import DabbiError
from dabbidabb.prosody import KINDS, chunks, plan


def _progress(percent: float, message: str) -> None:
    print(f"\r{percent:5.1f} %  {message:<50}", end="", file=sys.stderr, flush=True)


def _show(data: object) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=1))


def _typed(question: str) -> str:
    """Odpověď musí napsat člověk u klávesnice; agent ani roura potvrdit nesmí."""
    try:
        if sys.stdin.isatty():  # prázdný vstup (NUL) se ve Windows tváří jako terminál, proto i EOFError
            return input(question).strip()
    except EOFError:
        print()
    raise DabbiError("NEEDS_PERSON", "Tohle musí potvrdit člověk v terminálu.", "Spusť příkaz sám v okně terminálu.")


def cmd_status(s: Settings, _: argparse.Namespace) -> None:
    print(f"Engine audio.cpp: {'ano' if s.engine.exe.is_file() else 'chybí'} ({s.engine.exe})")
    print(f"Volná grafická paměť: {engine.free_vram_mib() or 'nezjištěno'} MiB")
    print("Modely:")
    for m in catalog.models().values():
        mark = "ano  " if m.installed(s) else "chybí"
        print(f"  {mark} {m.id:<14} {m.size / 1e9:5.2f} GB  {m.role:<9} {m.license}")
    print("Sady ke stažení: " + ", ".join(f"{k} ({', '.join(v)})" for k, v in catalog.sets().items()))
    for v in voices.list_all(s):
        rvc = ", převodník RVC" if v.rvc_model else ""
        print(f"Hlas {v.id}: {v.owner}, souhlas {v.consent.status}{rvc}")


def cmd_download(s: Settings, a: argparse.Namespace) -> None:
    want: list[str] = []
    for name in a.co:
        want += catalog.sets().get(name, [name])
    want = list(dict.fromkeys(want))
    unknown = [w for w in want if w != "engine" and w not in catalog.models()]
    if unknown:
        raise DabbiError("UNKNOWN_MODEL", f"Neznám: {', '.join(unknown)}.", f"Seznam vypíše: {command('stav')}")
    todo = [w for w in want if (not s.engine.exe.is_file() if w == "engine" else not catalog.models()[w].installed(s))]
    if not todo:
        print("Všechno už je stažené.")
        return
    total = 0
    for w in todo:
        size = catalog.engine_size() if w == "engine" else catalog.models()[w].size
        source = "github.com/0xShug0/audio.cpp" if w == "engine" else "huggingface.co/" + catalog.models()[w].repo
        terms = "Apache-2.0" if w == "engine" else catalog.models()[w].license
        total += size
        print(f"  {w:<14} {size / 1e9:5.2f} GB  {source}  licence: {terms}")
    if _typed(f"Stáhnout {total / 1e9:.2f} GB? Napiš ano: ").lower() != "ano":
        print("Nic jsem nestáhl.")
        return
    for w in todo:

        def report(done: int, size: int, w: str = w) -> None:
            _progress(100 * done / size, w)

        catalog.fetch_engine(s, report) if w == "engine" else catalog.fetch_model(catalog.models()[w], s, report)
        print(f"\n{w}: hotovo, otisk souhlasí")


def cmd_analyze(s: Settings, a: argparse.Namespace) -> None:
    _show(analyze.analyze(audio.local_file(str(Path(a.soubor).resolve()), s, audio.AUDIO)))


def cmd_clean(s: Settings, a: argparse.Namespace) -> None:
    source = audio.local_file(str(Path(a.soubor).resolve()), s, audio.AUDIO)
    m = catalog.pick("clean", s)
    with engine.workdir(s) as tmp, engine.Engine(s, [m]) as e:
        x, _ = audio.load(source, speech.SR)
        y = e.enhance(m, audio.save(Path(tmp) / "vstup.wav", x, speech.SR), speech.SR)
    out = audio.save(audio.free_path(source.with_name(f"{source.stem}-cisty.wav")), y, speech.SR)
    print(f"Vyčištěno: {out}. Původní nahrávka zůstala. Porovnej je sluchem, čištění umí ubrat i barvu hlasu.")


def cmd_new_voice(s: Settings, a: argparse.Namespace) -> None:
    v, report = voices.create(s, a.jmeno, a.clovek, audio.local_file(str(Path(a.nahravka).resolve()), s, audio.AUDIO), a.jazyk)
    print(f"Hlas {v.id} je založený, nahrávka je {report['verdict']}.")
    for f in report["findings"]:
        print(" -", f)
    print(f"Další krok: {command('souhlas', v.id)}")


def _date(text: str) -> date | None:
    """2028-01-01, 20280101 i 1. 1. 2028; překlep vrátí None."""
    text = text.strip(" ,.;")
    if m := re.fullmatch(r"(\d{1,2})[. ]+(\d{1,2})[. ]+(\d{4})", text):
        text = f"{m[3]}-{int(m[2]):02}-{int(m[1]):02}"
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _until() -> date | None:
    while True:
        text = _typed("Platí do (třeba 1. 1. 2028, prázdné = dokud ho neodvolá): ")
        if not text:
            return None
        day = _date(text)
        if day and day >= date.today():
            print(f"Platí do {day.day}. {day.month}. {day.year}.")
            return day
        print("To už je v minulosti." if day else "Tomuhle datu nerozumím.", "Napiš ho třeba takhle: 1. 1. 2028")


def cmd_consent(s: Settings, a: argparse.Namespace) -> None:
    v = voices.load(s, a.hlas)
    if voices.is_example_name(v.owner):
        owner = _typed(f"U hlasu je jen vzor „{v.owner}“. Napiš skutečné celé jméno člověka, kterému patří: ")
        if not owner or voices.is_example_name(owner):
            print("Bez skutečného jména souhlas neuložím.")
            return
        v.owner = owner
        voices.save(s, v)
    print(f"Hlas „{v.name}“ patří: {v.owner}")
    print("Potvrzuješ, že tento člověk ví, že jeho hlas bude napodobovat počítač, ví k čemu, a souhlasí s tím.")
    print("Vzor písemného souhlasu: sablony/souhlas-s-hlasem.md")
    if _typed(f"Pro potvrzení opiš celé jméno ({v.owner}): ") != v.owner:
        print("Jméno nesouhlasí, souhlas jsem neuložil.")
        return
    purposes = [p.strip() for p in _typed("K čemu se smí použít (oddělené čárkou): ").split(",") if p.strip()]
    if not purposes:
        print("Bez účelu souhlas neuložím.")
        return
    until = _until()
    note = _typed("Poznámka, třeba kde leží podepsaný souhlas (nemusí být): ")
    voices.grant(s, v, purposes, until, note)
    print(f"Uloženo. Odvolat ho jde kdykoli: {command('odvolat', v.id)}")
    print(f"Další krok: {command('dokoncit-hlas', v.id)}")


def cmd_revoke(s: Settings, a: argparse.Namespace) -> None:
    v = voices.revoke(s, voices.load(s, a.hlas))
    print(f"Souhlas je odvolaný, hlas {v.id} už nic neřekne. Jeho soubory jsou v {voices.folder(s, v)}, smazat je musíš sám.")


def cmd_finish(s: Settings, a: argparse.Namespace) -> None:
    v = voices.load(s, a.hlas)
    voices.require_consent(v)
    v = speech.finish_voice(s, v, _progress)
    print(f"\nUkázky přepsané, práh podobnosti {v.min_similarity}. Texty zkontroluj v {voices.folder(s, v) / 'hlas.json'}.")


def cmd_dataset(s: Settings, a: argparse.Namespace) -> None:
    v = voices.load(s, a.hlas)
    target = voices.folder(s, v) / "dataset"
    if target.exists():
        raise DabbiError("EXISTS", f"Složka {target} už existuje.", "Přejmenuj ji nebo smaž a spusť příkaz znovu.")
    _show(analyze.cut_dataset(audio.local_file(str(Path(a.nahravka).resolve()), s, audio.AUDIO), target))


def cmd_rvc(s: Settings, a: argparse.Namespace) -> None:
    v = voices.load(s, a.hlas)
    if _typed("Natrénoval jsi tenhle .pth sám? Cizí soubor může obsahovat škodlivý kód. Napiš ano: ").lower() != "ano":
        return
    voices.attach_rvc(s, v, Path(a.model).resolve(), Path(a.index).resolve() if a.index else None)
    print(f"Převodník je připojený k hlasu {v.id}.")


def _text(a: argparse.Namespace) -> str:
    return Path(a.soubor).read_text(encoding="utf-8-sig") if a.soubor else a.text or ""


def cmd_plan(s: Settings, a: argparse.Namespace) -> None:
    units, notes = plan(_text(a), a.druh)
    for u in units:
        print(f"{u.contour:<11} {u.role:<9} {u.style:<8} {u.speed:.2f}× {u.gain_db:+.1f} dB  pauza {u.pause_s:.2f} s | {u.text}")
    print(f"\nModel dostane {len(chunks(units, catalog.models()[s.speech.model]))} částí.")
    for n in notes:
        print("Zkontroluj pád:", n)


def cmd_say(s: Settings, a: argparse.Namespace) -> None:
    result = speech.say(s, _text(a), a.hlas, a.druh, a.kvalita, a.model, a.nazev, _progress)
    print()
    _show(result)


def cmd_connect(_: Settings, a: argparse.Namespace) -> None:
    path = connect_golem(Path(a.golem), Path(a.data), Path(a.engine), Path(a.modely), Path(a.nastroje))
    load_settings()  # chybu v cestách nebo ve vlastním config.toml ukázat hned
    print(f"Zapsáno do {path}.")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dabbidabb", description="Vlastní hlasy, čtení textu a dabing na vlastním počítači.")
    sub = p.add_subparsers(required=True, metavar="příkaz")

    def add(name: str, run, about: str, *args: tuple) -> argparse.ArgumentParser:
        c = sub.add_parser(name, help=about, description=about)
        for names, options in args:
            c.add_argument(*names.split(), **options)
        c.set_defaults(run=run)
        return c

    voice = ("hlas", {"help": "id hlasu"})
    text = [("--text", {}), ("--soubor", {"help": "textový soubor v UTF-8"}),
            ("--druh", {"choices": list(KINDS), "default": "neutralni"})]  # fmt: skip
    add("stav", cmd_status, "Co je nainstalované a jaké hlasy jsou uložené")
    add(
        "stahni",
        cmd_download,
        "Stáhne engine, modely nebo sady (předem ukáže velikost a zeptá se)",
        ("co", {"nargs": "+"}),
    )
    add("rozbor", cmd_analyze, "Zkontroluje kvalitu nahrávky hlasu", ("soubor", {}))
    add("vycisti", cmd_clean, "Odstraní šum z nahrávky do nového souboru", ("soubor", {}))
    add("novy-hlas", cmd_new_voice, "Založí hlas z nahrávky", ("jmeno", {}), ("nahravka", {}),
        ("--clovek", {"required": True, "help": "celé jméno člověka, kterému hlas patří"}),
        ("--jazyk", {"default": "cs"}))  # fmt: skip
    add("souhlas", cmd_consent, "Potvrdí souhlas člověka s použitím jeho hlasu", voice)
    add("odvolat", cmd_revoke, "Odvolá souhlas, hlas přestane fungovat", voice)
    add("dokoncit-hlas", cmd_finish, "Přepíše ukázky hlasu a nastaví práh podobnosti", voice)
    add("dataset", cmd_dataset, "Nařeže nahrávku pro trénink převodníku RVC", voice, ("nahravka", {}))
    add("rvc", cmd_rvc, "Připojí k hlasu natrénovaný převodník", voice, ("model", {}), ("index", {"nargs": "?"}))
    add("plan", cmd_plan, "Ukáže, jak by se text přečetl", *text)
    add("rekni", cmd_say, "Přečte text uloženým hlasem", voice, *text,
        ("--kvalita", {"choices": list(speech.PRESETS), "default": "bezna"}),
        ("--model", {}), ("--nazev", {"default": ""}))  # fmt: skip
    add("nastav", cmd_connect, "Zapíše cesty při instalaci z Golema",
        *[(f"--{n}", {"required": True}) for n in ("golem", "data", "engine", "modely", "nastroje")])  # fmt: skip
    return p


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args()
    try:
        args.run(load_settings(), args)
    except DabbiError as e:
        sys.exit(e.describe())
    except KeyboardInterrupt:
        sys.exit("Přerušeno.")


if __name__ == "__main__":
    main()
