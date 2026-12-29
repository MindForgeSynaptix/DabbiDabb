# 03 Workflow: od nahrávky k hotové řeči

## Celá cesta

```
A. JEDNOU ZA HLAS
   nahrávka ─► rozbor ─► 4 ukázky (klidná, živá, silná, tichá) ─► souhlas člověka
                                   │
                                   ├─► přepis ukázek a vlastní práh podobnosti
                                   └─► (volitelně) dataset ─► trénink RVC v Appliu ─► připojení

B. PŘI KAŽDÉM ČTENÍ
   text
    │ 1  čísla a zkratky na slova
    │ 2  plán intonace: pauzy, tempo, síla, styl
    │ 3  kusy do 280 znaků
    ▼
   ┌────────────────────── kolo 1 až 3 ──────────────────────┐
   │ 4  každý kus řekne model víckrát                        │
   │ 5  přepis zpátky na text ─► kolik znaků nesedí          │
   │ 6  otisk hlasu ─► jak moc je to on                      │
   │ 7  nejlepší pokus projde převodem barvy (RVC)           │
   │ 8  znovu 5 a 6; převedená verze vyhraje, jen když       │
   │    je lepší a srozumitelnost se nezhoršila              │
   └── neprošlo? další kolo s jinou ukázkou hlasu ───────────┘
    │ 9  ořez ticha, srovnání hlasitosti, tempo, přesné pauzy
    │ 10 hlasitost −16 LUFS, označení „umělý hlas“
    ▼
   .wav + .json se záznamem
```

## Čím se to liší od postupu z videa

Ve videu jde zvuk XTTS → RVC a hotovo. To zlepší barvu, ale když první program slovo spolkne, druhý ho spolkne taky.
Tady se po každém průchodu měří. Opakuje se jen to, co neprošlo, a pokaždé se změní něco podstatného: náhoda (seed) a od
druhého kola i ukázka hlasu.

## Stupně kvality

| Stupeň | Pokusů na kus | Kol | Kontrola | RVC | Na co |
|---|---|---|---|---|---|
| `rychla` | 1 | 1 | ne | ne | rychlý poslech, jak text vyzní |
| `bezna` | 2 | až 2 | ano | když ho hlas má | běžné použití |
| `nejlepsi` | 4 | až 3 | ano | když ho hlas má | audiokniha, video ven |

## A. Příprava hlasu

1. **Rozbor** (`rozbor`) změří délku řeči, šum, přebuzení, rozsah výšek, melodii a pauzy. Vysvětlení hodnot je v
   [06](06-nahravani.md).
2. **Ukázky** vybere program sám: úseky 8 až 20 s, které začínají a končí v pauze a nejsou přebuzené.

   | Styl | Jak se pozná | Kdy se použije |
   |---|---|---|
   | `neutral` | průměrná síla i melodie | vypravěč |
   | `lively` | hodně pohyblivá melodie | přímá řeč, otázky |
   | `strong` | nejsilnější hlas | zvolání, údiv |
   | `calm` | tichý a vyrovnaný | poznámky stranou, nedořečené věty |

3. **Souhlas** potvrdí člověk v terminálu. Bez něj hlas nepromluví.
4. **`dokoncit-hlas`** přepíše ukázky a porovná je mezi sebou. Z toho vyjde, jak moc se člověk podobá sám sobě, a tedy
   jaká podobnost se dá po kopii chtít.
5. **RVC** se vyplatí u hlasu, který budeš používat často. Postup je v [návodu, část 5](07-navod.md#5-trénink-převodníku-rvc).

**Proč ne dotrénování celého modelu** jako u XTTS ve videu: MOSS i Higgs klonují z ukázky bez tréninku a na 8 GB by se
dotrénovat nedaly. Když nebude podobnost stačit ani s RVC, je to úkol pro pronajatou grafickou kartu, a tím pádem pro tvé
rozhodnutí, protože by nahrávka opustila počítač.

## B. Hodnocení pokusu

```
body = podobnost × váha podle délky − 2 × chybné znaky − pokuta za podivnou délku
```

- **Chybné znaky:** přepis i text se převedou na malá písmena bez interpunkce, čísla na slova. Projde do 10 %,
  u krátkých kusů se dva znaky odpouštějí.
- **Podobnost:** na krátkých kusech hodně kolísá, proto má plnou váhu až od 8 s. Měření na živém člověku je v
  [09](09-kvalita-a-testy.md#podobnost-hlasu).
- **Délka:** české čtení má asi 14 znaků za sekundu. Kus, který je víc než 1,5× delší nebo kratší, dostane pokutu.
  Tak se najde zaseknutí i spolknutý konec.

Kusy, které neprošly ani napodruhé, jsou ve výsledku v `check_by_ear`: ty si pusť jako první.

## Když výsledek není dobrý

| Slyšíš | Zkus |
|---|---|
| jiný člověk | delší a čistší ukázka, pak RVC |
| jednotvárné čtení | správný `kind`, interpunkci v textu, živější nahrávku |
| špatně vyslovené jméno | napiš ho foneticky („Šekspír“) |
| špatný pád u čísla | napiš číslo slovy, seznam míst je v `check_text` |
| kovový nebo chraplavý zvuk | vypni RVC (kvalita `rychla` pro srovnání), zkontroluj trénink |
| divný přechod mezi větami | rozděl text do odstavců, pauza se vloží přesně |
