# 04 Workflow dabingu

```
 video ─► 1 PŘÍPRAVA (dub_prepare)
          zvuk ─► řeč │ hudba + efekty
                  řeč ─► přepis s časy ─► kdo mluví ─► repliky
          ▼
          2 PŘEKLAD (agent: dub_script, dub_update)
          každá replika má původní text, mluvčího a kolik znaků se vejde
          ▼
          3 NAMLUVENÍ (dub_render)
          každá replika projde stejnými koly jako čtení textu
          ─► srovnání délky ─► hlasitost podle originálu ─► hudba a efekty zpět
          ▼
          video se stejným obrazem, novým zvukem, titulky .srt a záznamem
```

## 1. Příprava

- **Oddělení zvuku** modelem DBS na řeč, hudbu a efekty. Hudba a efekty se uloží jako `pozadi.wav`.
- **Přepis** modelem Parakeet s časem každého slova. Jazyk pozná sám.
- **Mluvčí** rozliší Nemotron, nejvýš 8.
- **Repliky:** nová začíná při změně mluvčího, po pauze 0,6 s, po konci věty a nejpozději po 10 s.
- **Místo pro repliku** je její délka a nejvýš sekunda z ticha za ní.

Projekt je v `data\dabing\<jméno>\projekt.json`. Dá se zavřít a pokračovat jindy.

## 2. Překlad

Překládá agent. Pravidla má v dovednosti [dabbidabb-dabing](../skills/dabbidabb-dabing/SKILL.md):

- přečíst celý dialog, teprve pak překládat,
- vejít se do `max_chars` (14 znaků na sekundu místa),
- psát mluvenou češtinu, zachovat vztahy (tykání, vykání) a jména,
- čísla psát slovy ve správném pádě,
- dát interpunkci podle toho, jak má věta znít: podle ní se hraje,
- přiřadit každému mluvčímu hlas se souhlasem.

**Délka je nejčastější potíž.** Čeština bývá delší než angličtina. Pomáhá vypustit slovo, které je vidět v obraze, použít
kratší synonymum nebo sloučit zdvořilosti.

| Potřebné zrychlení | Co se stane |
|---|---|
| do 1,12× | v pořádku, není to slyšet |
| 1,12 až 1,25× | namluví se, číslo repliky je ve `fast_lines` |
| nad 1,25× | zrychlí se jen na 1,25× a přeteče; `too_long` řekne, kolik znaků by se vešlo |

Po `too_long` stačí repliky zkrátit přes `dub_update` a znovu zavolat `dub_render`. Zatím se namlouvá znovu celý projekt,
jen změněné repliky umí až [F4](11-roadmapa.md).

## 3. Namluvení a míchání

- Kvalitu hlídají stejná kola jako v [03](03-workflow-hlasu.md).
- OmniVoice dostane cílovou délku rovnou, když by se věta jinak nevešla; nejvýš se stlačí na 80 % běžné délky. Krátké
  repliky se nenatahují. U MOSS se tempo upraví dodatečně.
- Každá replika má hlasitost podle toho, jak hlasitě tam mluvil originál (mezi −30 a −14 dB).
- Obraz se kopíruje beze změny, zvuk je AAC 192 kb/s, celková hlasitost −16 LUFS.
- Do souboru se zapíše, že hlas vytvořila AI.

## Známá omezení první verze

| Omezení | Důsledek | Kdy |
|---|---|---|
| DBS je mono | hudba bude v obou kanálech stejná | F4: stereo přes Mel-Band RoFormer |
| rty se nehýbou podle nového textu | u detailů obličeje je to vidět | F7 |
| překrývající se řeč | dvě postavy naráz se přepíšou jako jedna | F4 |
| zpěv | zůstane v řeči nebo v hudbě, nepředvídatelně | ručně |
| emoce se neberou z originálu | styl určuje jen interpunkce překladu | F5 |

## Práva

Dabovat a zveřejnit cizí video smíš jen se svolením autora. Hlas původního herce se nesmí klonovat bez jeho souhlasu,
proto program hlasy z videa sám nezakládá. Podrobně v [10](10-bezpecnost-a-souhlas.md).
