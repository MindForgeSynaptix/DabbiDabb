# 08 Konektor (MCP) a API

DabbiDabb má MCP server `dabbidabb-mcp`. Běží přes standardní vstup a výstup, spouští ho Golem nebo Claude Code sám.

Příklady počítají s programem v `C:\DabbiDabb` a Golemem v `C:\Golem`, cesty změň podle sebe.

## Ruční připojení ke Golemovi

Potřebuješ ho jen u starší verze Golema nebo při vývoji. Jinak použij [obchod s moduly](#obchod-s-moduly).

1. V programu proběhla instalace nebo `uv sync` ([návod, část 1](07-navod.md#1-příprava-počítače)).
2. Do `config\mcp.local.json` ve složce Golema přidej server:

   ```json
   {
     "mcpServers": {
       "dabbidabb": {
         "command": "uv",
         "args": ["--directory", "C:/DabbiDabb", "run", "--no-dev", "dabbidabb-mcp"],
         "timeout_s": 3600
       }
     }
   }
   ```

3. Dovednosti: do `external_dirs` v části `[skills]` v `config\local.toml` přidej `C:/DabbiDabb/skills`, ostatní složky nech.
4. Potvrď důvěru a restartuj Golema. Každá změna `mcp.local.json` ruší potvrzení pro všechny servery v něm, a potvrdit ho smí
   jen člověk, ne agent:

   ```powershell
   golem mcp trust
   ```

5. Zkouška: napiš Golemovi „Jaké hlasy máš uložené?“ Měl by zavolat `list_voices`.

### Povolení

Bez pravidla se Golem ptá na každý nástroj; v režimu Automaticky se neptá. Návrh pravidel:

```toml
# DabbiDabb: čtení vlastním hlasem se souhlasem a stav úloh bez ptaní. Nástroje, které čtou soubory z disku
# (analyze_recording, create_voice, convert_voice, dub_prepare), se dál ptají.
[[rule]]
id = "dabbidabb"
tool = "mcp__dabbidabb__status|mcp__dabbidabb__list_voices|mcp__dabbidabb__plan_speech|mcp__dabbidabb__speak|mcp__dabbidabb__dub_update|mcp__dabbidabb__dub_render|mcp__dabbidabb__job_status|mcp__dabbidabb__cancel_job"
action = "allow"

# text repliky pochází z cizího videa
[[rule]]
id = "dabbidabb-script"
tool = "mcp__dabbidabb__dub_script"
action = "allow"
taints = true
```

### Společná grafická karta

Když Golem běží, drží na kartě svůj model. DabbiDabb si kartu půjčí přes řádek `wrapper` v `config.toml`,
v ukázce je zakomentovaný. Golemův model se odloží a po práci se vrátí. Golem mezitím neodpovídá, na model čeká nejdéle 15 minut. Dlouhou knihu proto namlouvej, když
s Golemem nepracuješ. Když Golem neběží, spustí se engine přímo, stačí volná karta.

Změřeno 29. 12. 2026 v odděleném Golemovi s modelem ISTA: agent po pokynu, ať přečte text uloženým hlasem,
zavolal správné nástroje bez chyby. Model se odložil za 4 s, 7 s řeči zabralo i s kontrolou 24 s a karta se vrátila hned. Celá odpověď trvala 89 s včetně
návratu modelu.

### Obchod s moduly

Novější Golem (po verzi 1.5.1) nainstaluje DabbiDabb sám: **Moduly → DabbiDabb → Nainstalovat**, nebo `golem module install dabbidabb`.
Stáhne program, engine, modely pro čtení i dabing a ffmpeg do `data\modules`, do systému nic nepřidá. Cesty a půjčování
karty zapíše příkazem `dabbidabb nastav` do `config.golem.toml`; vlastní volby patří do `config.toml`, ten má přednost.
Hlasy a výsledky jsou v `data\dabbidabb` ve složce Golema a odebrání modulu přežijí. Příkaz pro souhlas dostaneš od Golema
celý, stačí ho vložit do terminálu.

## Připojení ke Claude Code

```powershell
claude mcp add dabbidabb --scope user -- uv --directory "C:\DabbiDabb" run --no-dev dabbidabb-mcp
```

Dovednosti zkopíruj ze `skills\` do `%USERPROFILE%\.claude\skills\`.

## Nástroje

V Golemovi i Claude Code mají předponu `mcp__dabbidabb__`.

| Nástroj | Vstup | Co vrátí | Potřebuje engine |
|---|---|---|---|
| `status` | – | co je nainstalované, volná paměť, co chybí a příkaz pro uživatele | ne |
| `list_voices` | – | hlasy, komu patří, stav souhlasu | ne |
| `analyze_recording` | `path` | kvalita nahrávky a nejlepší ukázky | ne |
| `create_voice` | `name`, `owner`, `recording`, `language` | založený hlas **bez souhlasu** a příkaz pro uživatele | ne |
| `plan_speech` | `text`, `kind` | pauzy, melodie, odhad délky, čísla ke kontrole | ne |
| `speak` | `text`, `voice`, `kind`, `quality`, `model`, `file_name` | `job_id` | ano |
| `convert_voice` | `path`, `voice` | `job_id` | ano |
| `dub_prepare` | `path`, `target_language`, `source_language`, `name` | `job_id` | ano |
| `dub_script` | `project`, `offset` | 40 replik na stránku s `max_chars` | ne |
| `dub_update` | `project`, `lines`, `voices_by_speaker` | co je moc dlouhé a co chybí | ne |
| `dub_render` | `project`, `quality`, `model` | `job_id` | ano |
| `job_status` | `job_id`, `wait_s` | průběh, výsledek nebo chyba, další krok | ne |
| `cancel_job` | `job_id` | stav | ne |

**Úlohy na pozadí** žijí, jen dokud běží server. Když se Golem zavře, nedokončená úloha skončí a spustí se znovu.
Stejná úloha se podruhé nespustí, vrátí se ta běžící.

**Výsledek `speak`:**

```json
{
  "file": "C:\\DabbiDabb\\data\\vystupy\\2026-12-28-pohadka.wav",
  "seconds": 92.4,
  "voice": "vypravec",
  "model": "OmniVoice",
  "license": "CC-BY-NC (váhy), Apache-2.0 (kód)",
  "pieces": 9,
  "cer": 0.012,
  "similarity": 0.71,
  "converted": 6,
  "check_by_ear": [],
  "check_text": ["„3“ → „tři“"]
}
```

(Čísla jsou vymyšlený příklad, ne měření.)

**Chyby** mají tvar `KÓD: zpráva Hint: rada`. Agent se má řídit radou a stejné volání neopakovat dokola.

## Pro další programy

Kdo chce hlas použít mimo MCP, má dvě možnosti:

- **příkazová řádka** `uv run dabbidabb rekni …`, výsledek je JSON na výstupu,
- **Python:** `from dabbidabb import speech`, funkce `speech.say(...)`.

Samotný audio.cpp má i rozhraní podobné OpenAI (`/v1/audio/speech`). Přímo ho nepoužívej: obejdeš tím souhlas, kontrolu
kvality i záznam. DabbiDabb ho proto spouští jen na dobu práce, na náhodném portu a jen pro tenhle počítač.
