<div align="center">

<img src="assets/dabbidabb.webp" alt="Logo DabbiDabb" width="220">

# DabbiDabb

**Vlastní hlas. Čtení s intonací. Dabing videa. Všechno na vašem počítači.**

[![CI](https://github.com/MindForgeSynaptix/DabbiDabb/actions/workflows/ci.yml/badge.svg)](https://github.com/MindForgeSynaptix/DabbiDabb/actions/workflows/ci.yml)
[![Stáhnout](https://img.shields.io/github/v/release/MindForgeSynaptix/DabbiDabb?label=st%C3%A1hnout)](https://github.com/MindForgeSynaptix/DabbiDabb/releases/latest)
[![Licence](https://img.shields.io/badge/licence-Apache--2.0-blue.svg)](LICENSE)
![Platforma](https://img.shields.io/badge/platforma-Windows%2011-0078D6.svg)
![Python](https://img.shields.io/badge/python-3.12-3776AB.svg)
![MCP](https://img.shields.io/badge/protokol-MCP-23A8FF.svg)

[Funkce](#funkce) · [Instalace](#instalace) · [Použití](#použití) · [Agenti](#zapojení-do-agenta) · [Souhlas](#souhlas-a-soukromí) · [Výkon](#výkon) · [Dokumentace](#dokumentace) · [English](#english)

</div>

---

DabbiDabb udělá z nahrávky člověka hlas, tím hlasem přečte český text s intonací podle interpunkce a nadabuje jím video.
Každou větu namluví víckrát, zkontroluje, jestli je srozumitelná a podobná předloze, a nepovedené kusy zopakuje.
Funguje z příkazové řádky a jako MCP server, takže ho umí používat i váš agent, třeba
[Golem](https://github.com/MindForgeSynaptix/Golem) nebo Claude Code.

## Funkce

| Oblast | Co DabbiDabb umí |
|---|---|
| **Vlastní hlas** | Zkontroluje nahrávku, vybere z ní čtyři ukázky podle nálady (klidná, živá, silná, tichá) a založí hlas bez trénování. |
| **Čtení** | Pohádka, báseň, odborný text nebo rozhovor. Pauzy, tempo i síla se řídí interpunkcí, výkřiky a přímá řeč znějí jinak než vypravěč. |
| **Čeština** | Čísla, data, časy, měny a zkratky převede na slova a vypíše místa, kde je dobré zkontrolovat pád. |
| **Kontrola kvality** | Zpětný přepis a otisk hlasu u každého kusu, opravné kolo s jinou ukázkou, seznam míst k poslechu. |
| **Dabing** | Oddělí řeč od hudby a efektů, rozliší mluvčí, hlídá délku replik a složí video s novým zvukem a titulky. Překládá agent. |
| **Agenti** | MCP server s 13 nástroji a hotové dovednosti pro [čtení](skills/dabbidabb-hlas/SKILL.md) a [dabing](skills/dabbidabb-dabing/SKILL.md). |
| **Souhlas** | Hlas nepromluví, dokud člověk v terminálu nepotvrdí, čí je a k čemu smí sloužit. Agent to za něj udělat nemůže. |
| **Jeden engine** | Všechny modely běží přes [audio.cpp](https://github.com/0xShug0/audio.cpp), bez PyTorche. Po práci je grafická karta zase volná. |

## Jak vzniká kvalita

```
text ─► plán intonace ─► několik pokusů ─► přepis a porovnání ─► převod barvy ─► kontrola ─► složení
                              ▲                    │              (volitelně)        │
                              └── nepovedené kusy znovu, s jinou ukázkou hlasu ◄─────┘
```

Podrobně v [cestě od nahrávky k řeči](docs/03-workflow-hlasu.md).

## Požadavky

| | Minimum | Testováno |
|---|---|---|
| Systém | Windows 11 | Windows 11 Pro |
| Grafika | NVIDIA s ovladačem pro CUDA 13 | GeForce RTX 4060 Laptop, 8 GB |
| Místo na disku | 5 GB pro engine a základní modely | asi 25 GB se všemi modely |

Rozbor nahrávky a plán intonace grafickou kartu ani modely nepotřebují.

## Instalace

1. **[Stáhněte DabbiDabb](https://github.com/MindForgeSynaptix/DabbiDabb/releases/latest)** (soubor `DabbiDabb-<verze>.zip`) a rozbalte ho tam, kde má zůstat.
2. Spusťte **`Instalovat.cmd`**.

Instalace doplní, co chybí ([uv](https://docs.astral.sh/uv/) a [ffmpeg](https://ffmpeg.org/)), stáhne knihovny a nabídne
stažení enginu s modely (3,2 GB) a zapojení do Claude Code. Práva správce nejsou potřeba. Soubor není podepsaný, Windows
může zobrazit varování SmartScreen: *Další informace → Přesto spustit*.

### Ze zdrojového kódu

```powershell
git clone https://github.com/MindForgeSynaptix/DabbiDabb.git
cd DabbiDabb
uv sync
Copy-Item config.example.toml config.toml
uv run dabbidabb stahni engine rychly   # nejdřív vypíše velikost, zdroj a licenci a zeptá se
```

## Použití

Příkazy se spouštějí ve složce programu. První hlas:

```powershell
uv run dabbidabb rozbor "D:\Nahravky\vypraveni.wav"                                                  # je nahrávka dobrá?
uv run dabbidabb novy-hlas "Vypravěč" "D:\Nahravky\vypraveni.wav" --clovek "Celé jméno člověka"       # založí hlas
uv run dabbidabb souhlas vypravec                                                                    # potvrdí jen člověk
uv run dabbidabb dokoncit-hlas vypravec                                                              # přepis ukázek
```

Čtení:

```powershell
uv run dabbidabb plan --druh pohadka --soubor pohadka.txt                                 # kde budou pauzy a důraz
uv run dabbidabb rekni vypravec --text "Dobrý večer. Copak dnes budeme číst?"             # krátký text
uv run dabbidabb rekni vypravec --soubor pohadka.txt --druh pohadka --kvalita nejlepsi    # celý soubor
uv run dabbidabb stav                                                                     # co je nainstalované
```

Hotové nahrávky jsou v `data\vystupy`, ke každé patří `.json` s textem, modelem, licencí a naměřenou kvalitou. Všechny volby
popisuje [`config.example.toml`](config.example.toml), celý postup [návod](docs/07-navod.md).

## Zapojení do agenta

**Claude Code** zapojí instalace. Ručně (cestu změňte podle sebe):

```powershell
claude mcp add dabbidabb --scope user -- uv --directory "C:\DabbiDabb" run --no-dev dabbidabb-mcp
```

**Golem** (novější než 1.5.1) si DabbiDabb nainstaluje sám v části *Moduly*. Ruční zapojení a půjčování grafické karty popisuje
[Konektor a API](docs/08-mcp-a-api.md).

Pak stačí napsat: *„Přečti mým hlasem tuhle pohádku…“* nebo *„Nadabuj mi do češtiny video D:\Videa\ukazka.mp4“*.
Na dabing je potřeba ještě `uv run dabbidabb stahni dabing` (navíc asi 220 MB).

## Souhlas a soukromí

- **Používejte jen hlas člověka, který o tom ví a souhlasí.** V programu je [vzor souhlasu](sablony/souhlas-s-hlasem.md)
  a souhlas jde kdykoli odvolat.
- Nahrávky, hlasy a výsledky zůstávají na vašem disku. K internetu se program připojuje jen při stahování modelů.
- Každý výsledek je v souboru označený jako umělý hlas. Při zveřejnění to uveďte i v popisu, v EU to u nahrávek, které
  znějí jako skutečné, vyžaduje AI Act.
- Program neslouží k vydávání se za někoho jiného ani k obcházení ověření hlasem.

Podrobnosti jsou v části [Bezpečnost a souhlas](docs/10-bezpecnost-a-souhlas.md).

## Výkon

Měřeno na notebooku s GeForce RTX 4060 Laptop (8 GB VRAM), model OmniVoice. Na jiném hardwaru se budou výsledky lišit.

| Úloha | Trvalo | Chybné znaky |
|---|---|---|
| Pohádka 104 s, kvalita `rychla` | 34 s | neměří se |
| Pohádka 104 s, kvalita `bezna` | 71 s | 0,6 % |
| Pohádka 104 s, kvalita `nejlepsi` | 132 s | 0,1 % |
| Dabing půlminutového rozhovoru dvou lidí | 56 s bez překladu | 0 % |

Nejvyšší spotřeba grafické paměti byla 4,7 GB. Jde o jednotlivé běhy s umělou předlohou, celé měření je
v části [Kvalita a testy](docs/09-kvalita-a-testy.md).

## Stav projektu

Čtení vlastním hlasem a dabing krátkého videa fungují. Známá omezení:

- Testovaný je jen Windows 11 s grafikou NVIDIA. Instalace na čistém počítači zatím ověřená není.
- Převod barvy hlasu (RVC, Seed-VC) a čištění šumu prošly jen testy s náhradním enginem, ne se skutečným.
- Dabing je vyzkoušený na půlminutovém rozhovoru s čistou řečí. Překrývající se hlasy se přepíšou jako jeden.
- Hudba a efekty jsou po dabingu mono a rty se nehýbou podle nového textu.
- Velmi krátká zvolání nemusí znít dost silně, když ve vzorové nahrávce žádný výkřik není.
- Výchozí OmniVoice má nekomerční licenci. Pro komerční použití je MOSS, na 8GB kartě je ale asi 11× pomalejší.

Co bude dál, je v [roadmapě](docs/11-roadmapa.md).

## Architektura

```
 Příkazová řádka · MCP server (agent)
                 │
      ┌──────────┴──────────┐
    čtení                 dabing
 plán intonace        řeč │ hudba │ efekty
 pokusy, kontrola     mluvčí, repliky, titulky
      └──────────┬──────────┘
                 │
     audio.cpp (jen po dobu práce)
                 │
 řeč · přepis · otisk hlasu · převod barvy
```

| Složka | Obsah |
|---|---|
| `src/dabbidabb/` | program |
| `skills/` | dovednosti pro agenty |
| `sablony/` | vzor souhlasu a text k namluvení |
| `tests/` | testy s náhradním enginem |
| `scripts/` | instalace |
| `docs/` | návrh a dokumentace |

## Dokumentace

| Téma | Dokumenty |
|---|---|
| Začínáme | [Návod](docs/07-navod.md) · [Nahrávání hlasu](docs/06-nahravani.md) · [Text k namluvení](sablony/text-k-namluveni.md) |
| Jak to funguje | [Cesta hlasu](docs/03-workflow-hlasu.md) · [Cesta dabingu](docs/04-workflow-dabingu.md) · [Intonace](docs/05-intonace.md) |
| Agenti | [Konektor a API](docs/08-mcp-a-api.md) · [Dovednost čtení](skills/dabbidabb-hlas/SKILL.md) · [Dovednost dabing](skills/dabbidabb-dabing/SKILL.md) |
| Návrh | [Blueprint](docs/01-blueprint.md) · [Technologie](docs/02-technologie.md) · [Kvalita a testy](docs/09-kvalita-a-testy.md) · [Pravidla pro vývoj](CLAUDE.md) |
| Bezpečnost | [Bezpečnost a souhlas](docs/10-bezpecnost-a-souhlas.md) · [Vzor souhlasu](sablony/souhlas-s-hlasem.md) |
| Vydání | [Změny](CHANGELOG.md) · [Roadmapa](docs/11-roadmapa.md) · [Zdroje](docs/ZDROJE.md) |

## Vývoj

```powershell
uv run ruff check
uv run ruff format --check
uv run pytest
```

Stejné kontroly běží na GitHubu při každé změně větve `main`. Grafickou kartu ani modely nepotřebují.

## English

DabbiDabb turns a recording of a person into a voice, reads Czech text aloud in that voice with intonation driven by
punctuation, and dubs videos. Every sentence is generated several times, transcribed back and compared with the
reference voice, and the parts that fail are redone. Everything runs locally on an NVIDIA card through
[audio.cpp](https://github.com/0xShug0/audio.cpp). Use it from the command line, or as an MCP server for Claude Code and other
local agents. A voice stays silent until a person confirms in the terminal whose voice it is and what it may be used for.

To install it on Windows 11, download `DabbiDabb-<version>.zip` from the
[latest release](https://github.com/MindForgeSynaptix/DabbiDabb/releases/latest), extract it and run `Instalovat.cmd`.
The interface and documentation are in Czech; the MCP tool descriptions are in English.

## Licence

DabbiDabb je dostupný pod licencí [Apache 2.0](LICENSE), viz také [NOTICE](NOTICE). Engine a modely se stahují zvlášť, nejsou
součástí repozitáře a mají vlastní licence. **Výchozí model OmniVoice je jen pro nekomerční použití**, přehled je
v části [Technologie](docs/02-technologie.md#licence).
