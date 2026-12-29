# 07 Návod krok za krokem

Všechny příkazy spouštěj ve složce programu:

```powershell
cd C:\DabbiDabb
```

## 1. Příprava počítače

Potřebuješ Windows 11, grafickou kartu NVIDIA s 8 GB a ovladačem pro CUDA 13, [uv](https://docs.astral.sh/uv/), [ffmpeg](https://ffmpeg.org/) a aspoň
5 GB místa, se všemi modely asi 25 GB. Obojí doplní `Instalovat.cmd`, tady je postup ručně.

```powershell
uv sync
Copy-Item config.example.toml config.toml
```

Stáhne 4 malé knihovny Pythonu. Pak zkontroluj stav:

```powershell
uv run dabbidabb stav
```

## 2. Stažení enginu a modelů

Začni malou sadou, má i s enginem 3,2 GB:

```powershell
uv run dabbidabb stahni engine rychly
```

Program vypíše velikosti, zdroje a licence a počká, až napíšeš `ano`. Přerušené stahování naváže tam, kde skončilo. Soubor,
který nesedí s otiskem, smaže. Engine pak nech projít antivirem, postup je v
[10](10-bezpecnost-a-souhlas.md#stažené-programy).

Výchozí OmniVoice je jen pro osobní použití. Na komerční věci je MOSS ze sady `hlas` (8,45 GB), na 8GB kartě ale počítej asi se
šesti minutami na minutu řeči a zavři všechno ostatní, co kartu používá. Vybere se přes `--model moss-local`.

## 3. První hlas

Rozbor nahrávky:

```powershell
uv run dabbidabb rozbor "Hlas\vypraveni.wav"
```

Založení hlasu. Místo „Jméno Příjmení“ napiš celé jméno člověka, kterému hlas patří:

```powershell
uv run dabbidabb novy-hlas "Vypravěč" "Hlas\vypraveni.wav" --clovek "Jméno Příjmení"
```

Souhlas. Nejdřív si s tím člověkem promluv a nech ho podepsat [souhlas](../sablony/souhlas-s-hlasem.md), pak ho potvrď. Program
chce opsat jeho jméno a napsat, k čemu se hlas smí použít:

```powershell
uv run dabbidabb souhlas vypravec
```

Přepis ukázek a vlastní práh podobnosti:

```powershell
uv run dabbidabb dokoncit-hlas vypravec
```

Potom otevři `data\hlasy\vypravec\hlas.json` a u každé ukázky zkontroluj `text`. Musí to být přesně to, co je slyšet. OmniVoice
a Higgs se podle toho učí.

## 4. První čtení

Podívej se na plán, pak nech text přečíst:

```powershell
uv run dabbidabb plan --druh pohadka --soubor pohadka.txt
```
```powershell
uv run dabbidabb rekni vypravec --soubor pohadka.txt --druh pohadka --kvalita bezna
```

Výsledek je v `data\vystupy`. Nejdřív si pusť kusy z `check_by_ear`, pak začátek a konec. Co dělat, když něco nesedí, je
v [03](03-workflow-hlasu.md#když-výsledek-není-dobrý).

## 5. Trénink převodníku RVC

Vyplatí se u hlasu, který budeš používat často. Trénuje se v programu **Applio** (vlastní instalace, zdarma, má svoje
podmínky použití, přečti si je).

1. Nařež nahrávku na kusy 3 až 12 s:

   ```powershell
   uv run dabbidabb dataset vypravec "Hlas\vypraveni.wav"
   ```

2. V Appliu otevři **Training** a zadej jméno modelu, vzorkování 48k (nahrávka má plné výšky) a cestu k
   `data\hlasy\vypravec\dataset`.
3. **Preprocess**, pak **Extract** s metodou výšky `rmvpe`.
4. **Train:** batch 6 (při nedostatku paměti 4), 200 až 400 epoch, ukládat každých 25 epoch, zapnout hlídání přetrénování.
   Golem i jiné programy na grafické kartě mezitím zavři.
5. **Generate index.**
6. Poslechni si několik uložených epoch, ne jen poslední. Když hlas chraptí nebo kovově zní, vezmi dřívější.
7. Připoj hotové soubory (jména se mohou lišit):

   ```powershell
   uv run dabbidabb rvc vypravec "C:\Applio\logs\vypravec\vypravec_300e.pth" "C:\Applio\logs\vypravec\vypravec.index"
   ```

Od té chvíle se převod zkouší sám u kvality `bezna` a `nejlepsi`. Kolikrát vyhrál, je ve výsledku jako `converted`. Když je to
pořád nula, model RVC nepotřebuje a převodník klidně odpoj smazáním `rvc_model` v `hlas.json`.

Připojuj jen soubory, které jsi natrénoval sám. Soubor `.pth` může spustit cizí program.

## 6. Dabing videa

Pohodlně to jde přes Golema nebo Claude Code (část 7), protože překládá agent:

```powershell
uv run dabbidabb stahni dabing
```

Pak napiš: „Nadabuj mi do češtiny video D:\Videa\ukazka.mp4, mluví vypravěč.“ Agent video připraví, přeloží, zeptá se na hlasy
a namluví. Zkoušej nejdřív na minutovém úryvku.

## 7. Připojení ke Golemovi a Claude Code

Postup je v [08](08-mcp-a-api.md#ruční-připojení-ke-golemovi).

## 8. Když něco nejde

| Hláška | Co s ní |
|---|---|
| `ENGINE_MISSING`, `MODEL_MISSING` | spusť příkaz, který je v radě za `Hint:` |
| `NO_VRAM` | zavři hru, prohlížeč s videem nebo Golemův model; nebo nastav `engine.wrapper` ([08](08-mcp-a-api.md#společná-grafická-karta)) |
| `ENGINE_FAILED` | přečti konec `data\engine.log`; zkus `max_loaded_models = 1` |
| `NO_CONSENT` | spusť `souhlas`, bez něj to nejde schválně |
| `BAD_RECORDING` | [06](06-nahravani.md#jak-nahrávat) |
| `ENGINE_BUSY` | běží jiná úloha, počkej |
| `NEEDS_PERSON` | příkaz musíš spustit sám v okně terminálu |

Odstranění: smaž složku `DabbiDabb`. Nic jiného do systému neinstaluje. Hlasy a výsledky jsou v `data`, ty si předtím
zkopíruj.
