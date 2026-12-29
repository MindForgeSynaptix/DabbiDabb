# 05 Intonace

Podkladem jsou běžná pravidla hlasitého předčítání. Tady je, co z každého pravidla program udělá. Čísla jsou výchozí nastavení
podle úsudku, doladí se [poslechem](09-kvalita-a-testy.md#poslechový-test). Upravují se v `src/dabbidabb/prosody.py`.

## Znaménka

| Znak | Pravidlo | Co udělá program | Pauza | Síla | Tempo | Ukázka |
|---|---|---|---|---|---|---|
| `.` | klesavě, delší pauza | klesavý konec | 0,60 s | 0 dB | 1,00 | neutral |
| `,` | lehce stoupavě, krátká pauza | nechá na modelu uvnitř věty | model | 0 | 1,00 | – |
| `?` zjišťovací | na konci nahoru | `rise` | 0,65 s | 0 | 1,00 | lively |
| `?` doplňovací (kdo, kde, proč…) | vrchol na tázacím slově, pak dolů | `wh_fall` | 0,65 s | 0 | 1,00 | lively |
| `!` | důrazně, hlasitěji | `emphatic` | 0,70 s | +2,5 dB | 1,02 | strong |
| `…` | do ztracena, pomaleji | `fade` | 1,00 s | −1,5 dB | 0,92 | calm |
| `;` | delší než čárka | `slight_rise` | 0,40 s | 0 | 1,00 | neutral |
| `:` | mírně nahoru, krátká pauza | `slight_rise` | 0,30 s | 0 | 1,00 | neutral |
| `„ “` | jiná barva, postava | role `character` | podle znaku | 0 | 1,00 | lively |
| `– … –` | tišeji, pauzy kolem | role `aside` | krátká | −2,5 dB | 1,03 | calm |
| `( )` | tišeji, stranou | role `aside` | krátká | −2,5 dB | 1,03 | calm |
| `?!` | šokovaně | `shock` | 0,80 s | +3,5 dB | 1,06 | strong |

Za přímou řečí, na kterou navazuje „zeptal se“, je pauza jen 0,25 s, i když řeč končí otazníkem.
Po výkřiku je to 0,4 s.

**Výkřiky** se namlouvají zvlášť, aby nesplynuly s klidným vypravěčem („Ty mluvíš?!“ | vykřikl hajný). Program zkusí
třikrát víc pokusů, půlku z nich s „!!!“, a ze srozumitelných vybere ten, kde hlas nejvíc vyletí nad běžnou výšku.

## Druh textu

| `kind` | Tempo | Pauzy | Navíc |
|---|---|---|---|
| `pohadka` | 0,93× | × 1,25 | mezi odstavci 1,4 s |
| `poezie` | 0,90× | × 1,35 | 0,45 s na konci verše, 1,8 s mezi slokami |
| `odborny` | 1,00× | × 1 | 1,0 s mezi odstavci |
| `rozhovor` | 1,05× | × 0,8 | pro dabing a dialogy |
| `neutralni` | 0,97× | × 1 | když se nic nehodí |

## Jak se plán dostane do hlasu

Řečové modely neposlouchají pokyn „teď klesni“. Program proto používá čtyři cesty:

1. **Interpunkce zůstane v textu.** Modely se naučily číst podle ní, takže klesnutí i stoupnutí obstará hlavně model.
2. **Ukázka hlasu ve správném stylu.** Model napodobí nejen barvu, ale i náladu ukázky. Proto jsou čtyři.
3. **Značky,** pokud je model zná: `[pause 0.8s]` u MOSS, emoce u Higgs.
4. **Úprava hotového zvuku:** pauzy mezi kusy, síla a tempo jsou přesné vždy.

Krátké úseky se spojují se sousedy (aspoň 45 znaků), protože slovo o samotě model přečte špatně. Spojený kus se řídí podle
svého nejdelšího úseku (poznámky stranou a „zeptal se“ se nepočítají), takže krátké zvolání vypravěče uprostřed klidného odstavce svou
sílu navíc nedostane. Když na něm záleží, dej ho do vlastního odstavce. Výkřik postavy v uvozovkách zůstane samostatný vždy.

## Česká výslovnost

| V textu | Přečte se |
|---|---|
| `1 250 Kč` | tisíc dvě stě padesát korun |
| `24. 12. 2026` | dvacátého čtvrtého prosince dva tisíce dvacet šest |
| `14:30` | čtrnáct třicet |
| `3,5 %` | tři celé pět procenta |
| `atd.`, `tj.`, `č.` | a tak dále, to jest, číslo |

Pády čísel program neumí odvodit z věty („se 3 psy“ → „se tři psy“). Každé místo, kde něco přepsal, vypíše
v `check_text`. Jistota je napsat číslo slovy.

## Vyzkoušej hned

Nepotřebuje engine ani modely:

```powershell
uv run dabbidabb plan --druh pohadka --text "Vlk zaklepal... „Kdo je tam?“ zeptala se babička. Utíkej!"
```
