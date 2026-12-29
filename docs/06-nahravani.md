# 06 Nahrávání hlasu

Dobrá nahrávka rozhodne o výsledku víc než volba modelu. Nahraj ji jen s vědomím a [souhlasem](10-bezpecnost-a-souhlas.md)
člověka, kterému hlas patří.

## Kolik řeči je potřeba

| Účel | Čistá řeč |
|---|---|
| hlas z ukázky | od 1 minuty, lépe 5 a víc, ať je z čeho vybrat klidnou, živou, silnou i tichou ukázku |
| trénink převodníku RVC | od 10 minut |

Dlouhé vyprávění bývá samá tečka: málo otázek, zvolání a přímé řeči. Hlas pak umí vyprávět, ale u emocí je nejistý. Proto je
tu [doplňující text](../sablony/text-k-namluveni.md) asi na 3 minuty. Je napsaný pro tenhle program, smí se použít i zveřejnit.
Čtení z knihy nezveřejňuj, text má autora.

## Jak nahrávat

**Místo:** pokoj s kobercem, závěsy a postelí, zavřená okna, vypnutá lednička i větrák. Prázdný pokoj zní jako koupelna
a ozvěnu už nikdo neodstraní.

**Mikrofon:** 15 až 20 cm od úst, trochu stranou, aby do něj nešel dech. Stačí i telefon položený na knihách, ne v ruce.

**Nastavení:** WAV nebo FLAC, 44,1 nebo 48 kHz, mono. Vypni „vylepšení zvuku“, potlačení šumu i automatickou hlasitost.
Nejhlasitější místa mají být kolem −6 dB, nikdy ne na nule.

**Čtení:**

- 10 až 20 minut, klidně na několikrát, ale stejný mikrofon a stejné místo,
- přirozeně, jako když vyprávíš dětem; přehrávání se do kopie přenese taky,
- přeřeknutí: chvilku ticha a celou větu znovu,
- na začátku 5 sekund ticha,
- voda po ruce, nečíst s rýmou.

## Co hlásí `rozbor`

| Hodnota | Dobře | Co s tím jinak |
|---|---|---|
| `speech_seconds` | 60+ na kopii, 600+ na RVC | dotočit |
| `bandwidth_hz` | 16000 a víc | nahrát mimo telefonní hovor a sociální sítě |
| `noise_db` | aspoň o 35 dB níž než hlas | `uv run dabbidabb vycisti soubor.wav`, pak porovnat sluchem |
| `true_peak_db` | do −1 | nahrát znovu tišeji, opravit se to nedá |
| `digital_silence_percent` | 0 | nahrávka už je vyčištěná, dál nečistit |
| `pitch_spread_semitones` | 3 a víc | číst živěji |
| `verdict` | dobrá | přečti `findings`, je tam důvod |
