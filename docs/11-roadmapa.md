# 11 Roadmapa

Každá fáze končí ověřením. Bez něj se nezačíná další.

## F0 Příprava (hotovo 28. 12. 2026)

- [x] průzkum technologií, licencí a češtiny
- [x] rozbor nahrávky a výběr ukázek
- [x] program: čtení ve více průchodech, dabing, hlasy se souhlasem, MCP konektor, příkazová řádka
- [x] 69 testů s náhradním enginem
- [x] dokumentace, šablony, dovednosti

## F1 První skutečný hlas

Engine a sada `rychly` jsou stažené a vyzkoušené, [výsledky](09-kvalita-a-testy.md#první-měření-se-skutečným-enginem).

- [x] `uv sync`, uložit `uv.lock`
- [x] stáhnout engine, projít antivirem (0 nálezů), spustit
- [x] porovnat přepis, otisk hlasu a řeč s `tests/fake_engine.py`
- [x] změřit grafickou paměť OmniVoice, Parakeetu a WeSpeakeru
- [x] totéž pro DBS a diarizaci, první dabing krátkého rozhovoru
- [x] totéž pro MOSS
- [ ] totéž pro RVC a Seed-VC
- [x] první čtení hlasem z nahrávky
- [x] vyzkoušet půjčení karty od Golema (29. 12. 2026, [výsledek](08-mcp-a-api.md#společná-grafická-karta))
- [x] stáhnout sadu `hlas` a vyzkoušet MOSS: na 8 GB funguje, ale pomalu, `q4_k` engine neumí

**Splněno, když** jde na 8GB kartě přečíst dvouminutový text bez pádu, s chybou znaků do 5 %, a po práci je karta volná.

## F2 Který model je nejlepší

- [ ] [poslechový test](09-kvalita-a-testy.md#poslechový-test) MOSS, Higgs a OmniVoice, k tomu XTTS v2 jako zástupce videí
- [ ] doladit pauzy a tempa z [05](05-intonace.md) podle poslechu
- [ ] nastavit práh podobnosti pro WeSpeaker

**Splněno, když** má vítěz „je to on“ aspoň 4 z 5 a jeho výsledek je zapsaný v dokumentaci.

## F3 Druhý průchod

- [x] výkřiky zvlášť od vypravěče (první poslech 28. 12. 2026: „hodně podobný“, výkřik byl slabý; po opravě 29. 12. 2026 schválený)
- [ ] doplňující nahrávka podle [šablony](../sablony/text-k-namluveni.md)
- [ ] trénink RVC v Appliu
- [ ] naslepo: s RVC a bez něj; k tomu dva průchody za sebou, jako ve videu

**Splněno, když** víme, jestli RVC pomáhá. Když ne, zůstane vypnuté.

## F4 Dabing

- [ ] minutový úryvek, pak pětiminutové video se dvěma mluvčími
- [ ] namluvit znovu jen změněné repliky
- [ ] stereo hudba přes Mel-Band RoFormer
- [ ] překrývající se řeč

**Splněno, když** se 90 % replik vejde bez slyšitelného zrychlení a postavy nejsou zaměněné.

## F5 Herectví

- [ ] emoce u Higgs, případně Drama 3 přes speech.cpp
- [ ] převzít sílu a náladu z originální repliky

## F6 Aplikace a obchod s moduly

- [x] zvolit licenci programu (Apache-2.0)
- [ ] okno: hlasy, čtení, dabing s časovou osou a poslechem jednotlivých kusů
- [ ] balíček pro Obchod s moduly v Golemovi
- [ ] hlas pro Golema v reálném čase: vyzkoušet ZONOS3-Mini, Pokka a pocket-tts-czech

## F7 Navíc

- [ ] neslyšitelný vodoznak (kandidát AudioSeal, ověřit licenci a odolnost)
- [ ] pohyb rtů (MuseTalk)
- [ ] audioknihy s kapitolami
