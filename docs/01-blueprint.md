# 01 Blueprint

## Cíl

Program, který z nahrávky člověka udělá hlas, tím hlasem čte české texty tak, aby se to dobře poslouchalo, a umí jím
nadabovat video. Ovládá ho člověk z terminálu nebo agent (Golem, Claude Code) přes MCP.

**Měřítka úspěchu** (měří se podle [09](09-kvalita-a-testy.md)):

| Co | Cíl |
|---|---|
| srozumitelnost: chybné znaky po zpětném přepisu | do 3 % v průměru, žádný kus nad 10 % |
| podobnost hlasu u kusů nad 8 s | nejvýš o 0,2 pod tím, jak se člověk podobá sám sobě |
| poslech naslepo: „je to on?“ | průměr aspoň 4 z 5 |
| intonace: otázky, zvolání a pauzy sedí | aspoň 9 z 10 vět |
| dabing: repliky, které se vešly bez zrychlení nad 1,12× | aspoň 90 % |
| běží na RTX 4060 s 8 GB | bez pádu na nedostatek paměti |

**Co to není:** hlasový asistent v reálném čase, náhrada studia, nástroj na napodobování lidí bez jejich vědomí.

## Architektura

```
 Golem / Claude Code            člověk v terminálu
        │ MCP (stdio)                  │ příkazy, souhlas, stahování
        ▼                              ▼
 ┌──────────────┐               ┌─────────────┐
 │ mcp_server   │               │ cli         │
 └──────┬───────┘               └──────┬──────┘
        │ úlohy na pozadí (jobs)       │
        ▼                              ▼
 ┌───────────────────────────────────────────────┐
 │ speech: čtení ve více průchodech              │
 │ dubbing: příprava videa, repliky, míchání     │
 ├──────────────┬──────────────┬─────────────────┤
 │ prosody      │ voices       │ analyze         │
 │ cs_text      │ souhlasy     │ rozbor nahrávky │
 │ plán intonace│ ukázky, RVC  │ řezání datasetu │
 └──────┬───────┴──────┬───────┴────────┬────────┘
        ▼              ▼                ▼
 ┌──────────────┐ ┌───────────┐  ┌──────────────┐
 │ engine       │ │ catalog   │  │ audio        │
 │ server       │ │ modely,   │  │ ffmpeg, numpy│
 │ audio.cpp    │ │ stahování │  │              │
 └──────┬───────┘ └───────────┘  └──────────────┘
        ▼
  audiocpp_server.exe (127.0.0.1, náhodný port, jen po dobu práce)
```

| Modul | Odpovídá za |
|---|---|
| `mcp_server.py` | 13 nástrojů pro agenty, kontrola vstupů, úlohy na pozadí |
| `cli.py` | příkazy pro člověka; jen tady jde dát souhlas, stahovat a připojit RVC |
| `speech.py` | pokusy, hodnocení, druhý průchod, složení, záznam o výsledku |
| `dubbing.py` | projekt dabingu, dělení na repliky, časování, míchání, titulky |
| `prosody.py`, `cs_text.py` | interpunkce → pauzy a styl; čísla a zkratky → slova |
| `voices.py` | knihovna hlasů a souhlasy |
| `analyze.py` | kvalita nahrávky, výběr ukázek, řezání pro trénink |
| `engine.py` | spuštění a zavření audio.cpp, volání modelů, zámek karty |
| `catalog.py`, `modely.toml` | jaké modely jsou, odkud, licence, otisky |

## Data

```
data\
├── hlasy\vypravec\
│   ├── hlas.json            jméno, komu patří, jazyk, souhlas, ukázky, práh podobnosti
│   ├── ukazka-neutral.wav   a -lively, -strong, -calm
│   ├── rvc.pth  rvc.index   když je převodník natrénovaný
│   └── dataset\             kusy pro trénink
├── vystupy\2026-12-28-pohadka.wav a .json
├── dabing\<video>\
│   ├── projekt.json         repliky, časy, překlad, kdo koho mluví
│   ├── rec-original.wav  pozadi.wav
│   ├── dabing.wav  titulky.srt  <video>-cs.mp4
│   └── zaznam.json
└── engine.log
```

Ke každému výsledku patří `.json`: text, model, licence, souhlas, číslo pokusu a naměřené hodnoty každého kusu. Podle něj jde
zjistit, proč něco zní špatně, a zopakovat to. Výsledky se nikdy nepřepisují, další dostane číslo.

## Grafická paměť (8 GB)

- V jednu chvíli pracuje jedna úloha, hlídá to zámek `data/.engine.lock` i mezi Golemem a Claude Code.
- Práce jde po modelech: nejdřív všechny pokusy řeči, pak všechny přepisy, pak otisky hlasu. Modely se tak nestřídají
  u každé věty.
- Program sečte odhad paměti a podle volného místa nechá nahraný jeden nebo dva modely.
- Když kartu drží Golemův model, `engine.wrapper` si ji od něj půjčí (`golem gpu run`): Golem model odloží a po práci vrátí.
- Čísla `vram_mib` jsou změřená u modelů sady `rychly`, u ostatních jde o odhad z velikosti souborů.

## Rozhodnutí

| # | Rozhodnutí | Proč | Co by ho změnilo |
|---|---|---|---|
| R1 | Všechny modely přes **jeden engine audio.cpp** | Nahradí XTTS WebUI, RVC WebUI, Whisper i oddělovač hudby. Bez PyTorche a střetů verzí. Umí XTTS v2, RVC i Seed-VC, takže jde zopakovat i postup z videa. | projekt přestane žít nebo F1 ukáže horší zvuk než originál |
| R2 | Výchozí model **OmniVoice**, MOSS na komerční věci a větší karty | Původně měl být výchozí MOSS. Měření ukázalo, že na 8 GB přetéká a je 11krát pomalejší při stejné přesnosti. | poslechový test v F2, komerční použití nebo karta s 12 GB |
| R3 | **Více pokusů + kontrola** místo slepého řetězení | Řetězení z videa zlepší barvu, ale chyby ve výslovnosti nese dál. Kontrola je najde. | – |
| R4 | **RVC jen když pomůže** | U moderních modelů není jisté, že převod něco přidá. Program porovná obě verze a nechá lepší. | – |
| R5 | Intonaci řídí **plán + ukázka hlasu ve správném stylu** | Funguje u každého modelu. Značky emocí umí jen některé. | Drama 3 v F5 |
| R6 | **Pauzy vkládá program**, ne model | Jsou přesné a opakovatelné. | – |
| R7 | **Překládá agent**, ne DabbiDabb | Golem už jazykový model má. Vidí celý dialog a umí větu zkrátit. | – |
| R8 | **Souhlas jen člověk v terminálu** | Agent by si ho jinak mohl „potvrdit“ sám, třeba podle textu na webu. | nezmění se |
| R9 | RVC se trénuje v **Appliu**, mimo program | Trénink potřebuje PyTorch, udělá se jednou za hlas. | F6, pokud to bude překážet |
| R10 | **Python** jen řídí, počítá C++ | Těžká práce je v audio.cpp, Python má 4 malé knihovny. | – |

## Rizika

| Riziko | Co s tím |
|---|---|
| Čeština bude horší než v tabulkách výrobců | poslechový test tří modelů dřív, než se cokoli staví dál |
| audio.cpp je mladý projekt a rychle se mění | pevná verze 0.9.9 s otiskem, přechod až po testech |
| 8 GB nebude stačit | menší kvantizace, jeden model naráz, malý OmniVoice |
| Zneužití hlasu | souhlas, označení výsledku, záznam; viz [10](10-bezpecnost-a-souhlas.md) |
| Jednotvárný výsledek | ukázky ve čtyřech stylech, doplňující nahrávka podle [šablony](../sablony/text-k-namluveni.md) |
