# 02 Technologie: co je dnes lepší než programy z videí

Stav k 28. 12. 2026. Odkazy jsou v [ZDROJE.md](ZDROJE.md). Ve skutečném provozu jsou vyzkoušené OmniVoice, MOSS,
Parakeet, WeSpeaker, DBS a Nemotron ([měření](09-kvalita-a-testy.md#první-měření-se-skutečným-enginem)). Zbytek vychází
z dokumentace, měření výrobců a licencí.

## Co ukazovala videa

**Aitrepreneur, „RIP ELEVENLABS!“** popisuje pět postupů, od nejslabšího po nejlepší:

1. XTTS z krátké ukázky (asi 10 s),
2. XTTS dotrénovaný na 2 až 10 minutách řeči,
3. XTTS a za ním RVC natrénované na témž hlasu,
4. totéž v jednom okně automaticky,
5. dotrénované XTTS **a** RVC téhož člověka. Tady je ten nápad s několika programy za sebou.

**AI Search, F5-TTS** ukazuje klonování z ukázky do 15 s, přepis ukázky pro přesnější výsledek a **jinou ukázku pro každou
emoci**. To druhé jsme převzali jako styly hlasu.

| Program z videí | Dnešní stav |
|---|---|
| xtts-webui | poslední změna leden 2025 |
| xtts-finetune-webui | poslední změna duben 2025 |
| xtts-rvc-ui | repozitář už není k nalezení |
| Coqui TTS (základ XTTS) | firma skončila, originál stojí od srpna 2024; žije kopie `idiap/coqui-ai-TTS` |
| RVC WebUI | nahrazuje ho udržované Applio |
| F5-TTS | žije, ale oficiálně jen angličtina a čínština |

## Čím je nahrazujeme

| Krok | Ve videích | V DabbiDabb | Co se zlepší |
|---|---|---|---|
| klonování hlasu | XTTS v2, F5-TTS | OmniVoice, na výběr MOSS-TTS-Local v1.5 a Higgs TTS 3 | dobrá čeština bez dotrénování, zadaná délka věty |
| barva hlasu | RVC WebUI | RVC přes audio.cpp, bez tréninku Seed-VC | jeden program, spustí se jen když pomůže |
| kontrola | poslech | Parakeet v3 (přepis) a WeSpeaker (otisk hlasu) | chybné kusy se opraví samy |
| emoce | jiná ukázka ručně | styl vybere plán intonace | plyne z interpunkce a druhu textu |
| oddělení hudby | UVR | DBS: řeč, hudba a efekty zvlášť | hudba a efekty v dabingu zůstanou |
| kdo mluví | – | Nemotron 3 Diarization, až 8 lidí | každá postava má svůj hlas |
| instalace | 4 programy s vlastním Pythonem | jeden engine **audio.cpp** | žádné střety verzí |

### Engine audio.cpp

Program v C++ (Apache-2.0), verze 0.9.9 z 21. 12. 2026, hotový pro Windows a CUDA. Umí 185 rodin modelů včetně XTTS v2, RVC,
Seed-VC, MOSS, Higgs i OmniVoice. Má server s jednoduchým rozhraním, které DabbiDabb používá.

Druhý engine **speech.cpp** (MIT) zvládne velký model Drama 3 i na 8GB kartě: autor naměřil na RTX 2080 6,9 GB grafické
a 15,2 GB běžné paměti, řeč vznikala rychleji než v reálném čase. Je to kandidát pro herecký dabing ve fázi F5.

## Modely pro řeč

| Model | Čeština | Na 8 GB | Co umí | Použití |
|---|---|---|---|---|
| **MOSS-TTS-Local v1.5** | oficiální | sotva, bere 7,6 GB a je pomalý | 48 kHz, přesné pauzy `[pause 0.8s]` | i komerční, Apache-2.0 |
| **Higgs TTS 3 4B** | nejvyšší třída podle výrobce | ano | 24 kHz, 21 emocí, šepot, smích | nekomerční; tvůrci obsahu zdarma s uvedením autora |
| **OmniVoice** (výchozí) | ano (646 jazyků) | snadno, 1,35 GB | zadaná délka věty, dobré pro dabing | jen osobní (CC-BY-NC) |
| Drama 3 | ano (83 jazyků) | jen přes speech.cpp | až 16 mluvčích, `[laughs]`, `[whispers]` | osobní zdarma, firmy do 500 000 USD ročně |
| ZONOS3-Mini | ano | ano | reálný čas, emoce | Apache-2.0, kandidát pro živý hlas agenta |
| Pokka, pocket-tts-czech | ano | ano, i procesor | malé a rychlé | Apache-2.0, CC-BY-4.0; pro oznámení |
| XTTS v2 | ano | ano | postup z videa pro srovnání | nekomerční včetně výstupů |
| dots.tts, VoxCPM2, Qwen3-TTS, Chatterbox | nepotvrzená | – | – | zatím ne |

**Čísla o češtině.** Výrobci uvádějí chybovost slov: Higgs 3,6 %, OmniVoice 3,6 %, Fish S2 (předchůdce Drama 3) 8,7 %,
MOSS v1.5 21,3 %, Chatterbox 57,5 %. Podle nich by Higgs i OmniVoice četly česky správněji než MOSS. Nezávislé
srovnání pro češtinu ale chybí. Proto:

- vlastní měření výrobcům u MOSS neodpovídá: stejný krátký text přečetl s chybou 0,5 % znaků, OmniVoice 0,3 %,
- výchozí je OmniVoice, protože na 8 GB běží rychle ([měření](09-kvalita-a-testy.md#moss-a-omnivoice)),
- program chybnou výslovnost hlídá a opakuje,
- konečné slovo má [poslechový test](09-kvalita-a-testy.md#poslechový-test).

## Převod barvy hlasu

| Program | Trénink | Kdy |
|---|---|---|
| **RVC** | ano, 10 minut a víc čisté řeči | nejlepší barva pro hlas, který budeš používat často |
| **Seed-VC** | ne, stačí ukázka | rychlé vyzkoušení; projekt od dubna 2025 nepokračuje, licence GPL-3.0 |
| Tone Color VC, MeanVC2, Vevo2 | ne | sledujeme, zatím nejsou zapojené |

Trénuje se v **Appliu** (udržovaný nástupce RVC WebUI). Hotové soubory `.pth` a `.index` audio.cpp umí přímo použít.

## Pomocné modely

| Úloha | Vybráno | Náhradník |
|---|---|---|
| zpětný přepis | Parakeet TDT 0.6B v3, česky, 0,9 GB | Qwen3-ASR 1.7B, 2,5 GB |
| otisk hlasu | WeSpeaker ResNet34-LM | ReDimNet2+ |
| čištění šumu | MossFormer2 SE 48k | Inworld Voice Isolator, Sidon |
| oddělení hudby | DBS (řeč, hudba, efekty; jen mono) | Mel-Band RoFormer (jen řeč a zbytek, stereo) |
| kdo mluví | Nemotron 3 Diarization | – |
| pohyb rtů (F7) | MuseTalk, MIT | LatentSync 1.6, jeho části jsou nekomerční |

## Hotové programy na dabing

V úvahu přišly i libredub (MIT, chce 16 GB a víc), pyvideotrans (GPL-3.0) a VideoLingo (Apache-2.0). Zkušenosti z nich jsou
v návrhu, ale použité nejsou: žádný nemá souhlasy, plán české intonace ani opravné kolo a každý si táhne vlastní PyTorch.

## Sady ke stažení

| Sada | Obsah | Velikost |
|---|---|---|
| `engine` | audio.cpp 0.9.9 + knihovny CUDA | 0,86 GB |
| `rychly` | OmniVoice, Parakeet, WeSpeaker | 2,29 GB |
| `hlas` | MOSS, Parakeet, WeSpeaker | 8,45 GB |
| `kvalita` | sada `rychly` + RVC a čištění | 3,77 GB |
| `dabing` | sada `rychly` + oddělení hudby a mluvčí | 2,51 GB |

Sady se překrývají, co už máš, se znovu nestahuje. Zdroj: GitHub `0xShug0/audio.cpp` a Hugging Face
`audio-cpp/audio.cpp-gguf`, bez přihlášení. U každého souboru se kontroluje velikost a SHA-256.

## Licence

| Část | Licence | Smíš vydělávat |
|---|---|---|
| audio.cpp, MOSS, MossFormer2, DBS | Apache-2.0 | ano |
| Parakeet, WeSpeaker | CC-BY-4.0 | ano, s uvedením autora |
| Nemotron 3 Diarization | OpenMDW-1.1 | ano |
| RVC (základ) | MIT | ano; přibalené cizí hlasy nepoužíváme |
| Seed-VC | GPL-3.0 | ano; šíření programu spolu s ním má podmínky |
| OmniVoice (váhy) | CC-BY-NC | ne |
| Higgs TTS 3 | vlastní licence Boson | ne; tvůrci obsahu ano s uvedením „Boson AI's Higgs Audio“ |
| Drama 3 | Fish Audio Community | do 500 000 USD ročně, s „Built with Fish Audio“ |

**Pozor na Drama 3:** jeho výstupy nesmíš použít k trénování jiných hlasových modelů, tedy ani RVC.
Program u každého výsledku zapíše model a licenci. Není to právní rada; před prodejem si licenci přečti celou.
