import pytest

from dabbidabb.catalog import models
from dabbidabb.cs_text import char_error_rate, normalize, number_words
from dabbidabb.prosody import chunks, plan

MOSS = models()["moss-local"]


@pytest.mark.parametrize(
    ("n", "words"),
    [(0, "nula"), (1, "jedna"), (22, "dvacet dva"), (100, "sto"), (999, "devět set devadesát devět"), (1000, "tisíc"),
     (2000, "dva tisíce"), (21000, "dvacet jedna tisíc"), (102000, "sto dva tisíc"), (1_000_000, "jeden milion"),
     (2_500_000, "dva miliony pět set tisíc"), (-5, "minus pět")],
)  # fmt: skip
def test_numbers(n, words):
    assert number_words(n) == words


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("Stálo to 1 250 Kč, tj. o 3,5 % víc.", "Stálo to tisíc dvě stě padesát korun, to jest o tři celé pět procenta víc."),
        ("Přijď 24. 12. 2026 v 14:30.", "Přijď dvacátého čtvrtého prosince dva tisíce dvacet šest v čtrnáct třicet."),
        ("Dne 5. května bylo 1 °C.", "Dne pátého května bylo jeden stupeň Celsia."),
        ("Psi, kočky atd. Pak nic.", "Psi, kočky a tak dále. Pak nic."),
        ("Viz č. 7 a str. 12.", "Viz číslo sedm a strana dvanáct."),
        ("Bez čísel se nic nemění.", "Bez čísel se nic nemění."),
    ],
)
def test_normalize(text, want):
    assert normalize(text)[0] == want


def test_error_rate_ignores_punctuation_and_number_format():
    assert char_error_rate("Mám 3 psy!", "mám tři psy") == 0
    assert char_error_rate("Dobrý den", "Dobrý ten") == pytest.approx(1 / 8)
    assert char_error_rate("Ahoj", "") == 1


@pytest.mark.parametrize(
    ("text", "contour"),
    [("Přišel domů.", "fall"), ("Přišel domů?", "rise"), ("Kdo přišel domů?", "wh_fall"), ("O čem to mluvíš?", "wh_fall"),
     ("Když odešel, kam zmizel?", "wh_fall"), ("Utíkej!", "emphatic"), ("Možná...", "fade"), ("To snad ne?!", "shock"),
     ("Kohout kokrhá?", "rise")],
)  # fmt: skip
def test_contour_follows_rules(text, contour):
    assert plan(text)[0][0].contour == contour


def test_roles_pauses_and_kinds():
    text = "„Kdo je tam?“ zeptal se vlk (byl hladový). Vlk – chytrý jako vždy – mlčel."
    units, _ = plan(text, "pohadka")
    assert [u.role for u in units] == ["character", "narrator", "aside", "narrator", "aside", "narrator"]
    assert units[0].pause_s < 0.45  # za „…?“ navazuje „zeptal se“ skoro hned
    assert plan("„Kdo je tam?“ Vlk mlčel.", "pohadka")[0][0].pause_s > 0.7  # nová věta čeká
    aside = units[2]
    assert aside.gain_db < 0 and aside.style == "calm"
    comma, period, dots = (plan(t)[0][0].pause_s for t in ("Tak; dál", "Tak. Dál", "Tak... Dál"))
    assert comma < period < dots
    assert plan("Ano.", "pohadka")[0][0].pause_s > plan("Ano.", "rozhovor")[0][0].pause_s
    assert [u.text for u in plan("Skákal pes\npřes oves", "poezie")[0]] == ["Skákal pes", "přes oves"]


def test_chunks_keep_every_word_and_are_not_tiny():
    text = "„Kdo je tam?“ zeptal se vlk (byl hladový). Vlk – chytrý jako vždy – mlčel. " * 6 + "Utíkej!\n\nA konec."
    units, _ = plan(text, "pohadka")
    parts = chunks(units, MOSS)
    assert " ".join(c.text for c in parts).split() == " ".join(u.text for u in units).split()
    assert all(len(c.text) <= 280 for c in parts)
    assert sum(len(c.text) < 45 for c in parts) <= 1  # jen závěr po dlouhé pauze
    assert "[pause " in "".join(c.prompt for c in parts) and "[pause" not in "".join(c.text for c in parts)
    assert "(byl hladový)." in parts[0].prompt


@pytest.mark.parametrize("kind", ["neutralni", "rozhovor", "pohadka"])
def test_shout_in_its_own_paragraph_keeps_its_strength(kind):
    calm = "Tohle je klidná věta, která má dost slov, aby stála sama."
    alone = chunks(plan(f"{calm}\n\nUtíkej!\n\n{calm}", kind)[0], MOSS)
    assert [c.style for c in alone] == ["neutral", "strong", "neutral"]
    assert len(chunks(plan(f"{calm} Utíkej! {calm}", kind)[0], MOSS)) < 3


def test_reporting_clause_does_not_flatten_the_speech():
    parts = chunks(plan("Všude bylo ticho a nikdo se ani nepohnul.\n\n„Ty mluvíš?!“ vykřikl hajný.", "pohadka")[0], MOSS)
    assert [(c.text, c.style) for c in parts[1:]] == [("Ty mluvíš?!", "strong"), ("vykřikl hajný.", "neutral")]
    assert parts[1].gain_db >= 3 and parts[1].pause_s == 0.5  # po výkřiku chvilka navíc
    assert plan("„Kdo je tam?“ zeptal se.", "pohadka")[0][0].pause_s < 0.35


def test_shout_does_not_melt_into_the_sentence_before_it():
    parts = chunks(plan("Pes couvl pod stůl. „Ty mluvíš?!“ vykřikl hajný. „Mluvím, když musím.“", "pohadka")[0], MOSS)
    assert [c.text for c in parts if c.style == "strong"] == ["Ty mluvíš?!"]


def test_shout_is_tried_with_more_exclamation_marks():
    from dabbidabb import speech

    shout = chunks(plan("„Ty mluvíš?!“ vykřikl hajný.")[0], MOSS)[0]
    assert speech.is_shout(shout)
    assert [speech.shout_prompt(shout.prompt, k) for k in (0, 1)] == ["Ty mluvíš?!", "Ty mluvíš!!!"]
    task, s = speech.Task(shout, None), None
    flat, high = (speech.Take(None, 1.0, 1, "strong", cer=0, similarity=0.6, lift=x) for x in (0, 6))
    garbled = speech.Take(None, 1.0, 1, "strong", cer=0.4, similarity=0.6, lift=10)
    assert speech.score(high, task, s) > speech.score(flat, task, s) > speech.score(garbled, task, s)


def test_other_languages_are_left_alone():
    assert plan("It costs 5 km.", language="en")[0][0].text == "It costs 5 km."
