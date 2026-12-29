# 09 Kvalita a testy

## Co program měří sám

### Srozumitelnost

Podíl chybných znaků (CER) mezi textem a tím, co z nahrávky přepsal Parakeet. Do 3 % je výborné, nad 10 % se kus opakuje.
Přepis se sám někdy splete, hlavně u jmen. Proto jsou kusy v `check_by_ear` podezřelé, ne nutně špatné.

### Podobnost hlasu

Číslo od −1 do 1, jak se otisk nového hlasu podobá průměru ukázek. Samo o sobě nic neříká, musí se porovnat s tím, jak se
člověk podobá sám sobě. Změřeno na nahrávce živého člověka mezi dvojicemi jeho vlastních úseků:

| Délka úseku | Střed | Nejhorších 5 % | Nejhorší dvojice |
|---|---|---|---|
| 3 s | 0,67 | 0,20 | 0,03 |
| 8 s | 0,83 | 0,69 | 0,59 |
| 15 s | 0,89 | 0,76 | 0,67 |

Plyne z toho:

- u kratších kusů než 8 s je číslo k ničemu, program podle něj nic nezamítá,
- chtít po kopii 0,9 je nesmysl, na to nedosáhne vždycky ani sám člověk,
- měřeno modelem CAM++; program používá WeSpeaker, ten má jinou stupnici. Proto `dokoncit-hlas` spočítá práh znovu:
  střed podobnosti ukázek mínus 0,2, nejméně 0,55.

### Co program neměří

Přirozenost, emoce a jestli se to dobře poslouchá. Na to jsou uši.

## První měření se skutečným enginem

28. 12. 2026, RTX 4060 Laptop 8 GB, audio.cpp 0.9.9, OmniVoice, umělý hlas jako předloha. Vlastní pohádka, 1 034 znaků,
výsledek 104 s. Jeden běh, takže rychlosti ber jako orientační.

| Kvalita | Trvalo | Chybné znaky | Podobnost | Kusy k poslechu |
|---|---|---|---|---|
| `rychla` | 34 s | neměří se | neměří se | – |
| `bezna` | 71 s | 0,6 % | 0,88 | 0 z 11 |
| `nejlepsi` | 132 s | 0,1 % | 0,89 | 0 z 11 |

| Model | Grafická paměť | První spuštění | Další |
|---|---|---|---|
| Parakeet | 1,9 GB | 4,4 s | 0,4 s |
| WeSpeaker | 0,26 GB | 0,6 s | 0,3 s |
| OmniVoice | 2,2 až 2,8 GB podle délky | 5,4 s | 2,5 s na 6,4 s řeči |
| celá úloha | nejvýš 4,7 GB | | |

Po práci byla karta vždy prázdná a zrušená úloha skončila do 2 s.

**Délka repliky:** při zadání 3,4, 2,6 a 2,0 s vyšlo 3,34, 2,62 a 2,06 s. Při 1,5 s, tedy 43 % běžné délky, model spolkl konec
věty. Program proto pod 80 % běžné délky nejde.

Měření říká, že řeč je srozumitelná a podobná předloze. **Neříká, že zní hezky.** Umělá předloha je navíc snazší než živý
člověk.

### První dabing

Anglický rozhovor dvou umělých hlasů s tichým podkresem, 30 s, 8 promluv, OmniVoice v běžné kvalitě. Do češtiny přeložil Claude.

| Co | Výsledek |
|---|---|
| příprava (oddělení, přepis, mluvčí) | 14 s |
| rozlišení mluvčích | všech 8 promluv správně |
| rozdělení | 10 replik, všechny překlady se vešly bez zrychlení |
| namluvení a složení videa | 42 s, nejvýš 3,9 GB |
| zpětný přepis hotového videa | bez chyby |
| podkres, délka, titulky, označení AI | zůstalo nebo doplněno |

Byl to snadný případ: čistá řeč, nikdo se nepřekrýval a podkres byl jen pár tónů. Skutečný film bude horší.

### MOSS a OmniVoice

Stejný úryvek pohádky, jeden pokus na kus, hlas z nahrávky skutečného člověka.

| Model | Řeč | Trvalo | Chybné znaky | Podobnost | Paměť |
|---|---|---|---|---|---|
| OmniVoice | 25 s | 16 s | 0,3 % | 0,79 | do 2,8 GB |
| MOSS (q8) | 30 s | 186 s, z toho první načtení až 110 s | 0,5 % | 0,78 | 7,6 GB |

Typ `q4_k`, se kterým návrh počítal, engine 0.9.9 u MOSS odmítá a `native` spadl. Celá pohádka (86 s) s OmniVoice vyšla
v běžné kvalitě za 75 s s chybou 0,2 % a podobností 0,80, v nejlepší za 142 s se stejnou chybou a podobností 0,81.

## Poslechový test

Dělá se ve fázi F2, rozhodne o výchozím modelu a jestli má RVC smysl. Trvá asi půl hodiny.

1. **Texty:** 10 vět ze [šablony](../sablony/text-k-namluveni.md): 3 oznamovací, 3 otázky, 2 zvolání, 1 s přímou řečí,
   1 nedořečená.
2. **Verze:** MOSS, MOSS + RVC, Higgs, OmniVoice, každá v kvalitě `bezna`. K tomu 3 skutečné věty toho člověka jako kontrola.
3. **Naslepo:** někdo jiný soubory přejmenuje na čísla a zamíchá. Kdo hodnotí, neví, co poslouchá.
4. **Hodnotí** aspoň dva lidé, kteří toho člověka znají. Sluchátka, stejná hlasitost.

| Otázka | 1 | 5 |
|---|---|---|
| Je to on? | cizí člověk | nepoznám rozdíl |
| Zní to přirozeně? | robot | živý člověk |
| Rozuměl jsem všemu? | ne | každému slovu |
| Sedí melodie na větu? | vůbec | přesně |

**Vyhodnocení:** průměr za každou otázku a verzi. Skutečné nahrávky mají mít kolem 4,5 až 5; když nemají, je test udělaný
špatně. Vyhrává nejvyšší průměr „je to on“ a „přirozeně“, u rozdílu pod 0,3 rozhodne licence. Výsledek zapiš do
[02](02-technologie.md) a změň `model` v nastavení.

## Automatické testy programu

```powershell
uv run pytest -q
```

Je jich 71 a trvají asi minutu. Grafickou kartu ani modely nepotřebují.

| Soubor | Hlídá |
|---|---|
| `test_text.py` | čísla, zkratky, pravidla intonace, žádné ztracené slovo |
| `test_audio.py` | rozbor nahrávky, výběr ukázek, souhlas, cesty, stahování s otiskem |
| `test_pipeline.py` | opravná kola, druhý průchod RVC, střídání modelů, celý dabing krátkého videa |
| `test_mcp.py` | skutečné spojení přes MCP, všech 13 nástrojů, odmítnutí bez souhlasu, celé čtení i dabing tak, jak je volá agent |

**Co tyhle testy nedokazují:** že části, které se skutečným enginem ještě neběžely (RVC, Seed-VC, čištění),
odpovídají stejně jako náhrada `tests/fake_engine.py`, a jak to zní. To je práce pro [F1 a F2](11-roadmapa.md).
