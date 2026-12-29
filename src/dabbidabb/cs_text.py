"""Čeština před čtením: čísla, zkratky a jednotky slovy. Pád se odhadnout nedá, proto se hlásí ke kontrole."""

import re

_ONES = "nula jedna dva tři čtyři pět šest sedm osm devět deset jedenáct dvanáct třináct čtrnáct patnáct šestnáct sedmnáct osmnáct devatenáct".split()  # noqa: E501
_TENS = " . dvacet třicet čtyřicet padesát šedesát sedmdesát osmdesát devadesát".split(" ")
_HUNDREDS = ",sto,dvě stě,tři sta,čtyři sta,pět set,šest set,sedm set,osm set,devět set".split(",")
_SCALES = [
    (10**9, ("miliarda", "miliardy", "miliard"), "jedna", "dvě"),
    (10**6, ("milion", "miliony", "milionů"), "jeden", "dva"),
    (1000, ("tisíc", "tisíce", "tisíc"), "", "dva"),
]
_DAY = "prvního druhého třetího čtvrtého pátého šestého sedmého osmého devátého desátého jedenáctého dvanáctého třináctého čtrnáctého patnáctého šestnáctého sedmnáctého osmnáctého devatenáctého dvacátého".split()  # noqa: E501
_DAY += [f"dvacátého {d}" for d in _DAY[:9]] + ["třicátého", "třicátého prvního"]
_MONTH = "ledna února března dubna května června července srpna září října listopadu prosince".split()

_ABBR = {
    r"např\.": "například", r"tj\.": "to jest", r"tzv\.": "takzvaný", r"tzn\.": "to znamená",
    r"atd\.": "a tak dále", r"apod\.": "a podobně", r"atp\.": "a tak podobně", r"mj\.": "mimo jiné",
    r"resp\.": "respektive", r"popř\.": "popřípadě", r"příp\.": "případně", r"cca\.?": "přibližně",
    r"č\.(?=\s*\d)": "číslo", r"str\.(?=\s*\d)": "strana", r"kap\.(?=\s*\d)": "kapitola",
    r"Dr\.": "doktor", r"Ing\.": "inženýr", r"Mgr\.": "magistr", r"prof\.": "profesor",
    r"n\. ?l\.": "našeho letopočtu", r"př\. ?n\. ?l\.": "před naším letopočtem",
}  # fmt: skip
_UNITS = {  # 1, 2–4, 5+, zlomek
    "%": ("procento", "procenta", "procent", "procenta"),
    "Kč": ("koruna", "koruny", "korun", "koruny"),
    "€": ("euro", "eura", "eur", "eura"),
    "km/h": ("kilometr za hodinu", "kilometry za hodinu", "kilometrů za hodinu", "kilometru za hodinu"),
    "km": ("kilometr", "kilometry", "kilometrů", "kilometru"),
    "cm": ("centimetr", "centimetry", "centimetrů", "centimetru"),
    "mm": ("milimetr", "milimetry", "milimetrů", "milimetru"),
    "m": ("metr", "metry", "metrů", "metru"),
    "kg": ("kilogram", "kilogramy", "kilogramů", "kilogramu"),
    "g": ("gram", "gramy", "gramů", "gramu"),
    "l": ("litr", "litry", "litrů", "litru"),
    "°C": ("stupeň Celsia", "stupně Celsia", "stupňů Celsia", "stupně Celsia"),
    "GB": ("gigabajt", "gigabajty", "gigabajtů", "gigabajtu"),
    "min": ("minuta", "minuty", "minut", "minuty"),
}
_FEMININE = {"Kč", "min"}
_NEUTER = {"%", "€"}
_NUM = r"\d{1,3}(?:[ \u00a0]\d{3})+|\d+"


def number_words(n: int, one: str = "jedna", two: str = "dva") -> str:
    if n < 0:
        return "minus " + number_words(-n, one, two)
    if n != 1:
        one = "jedna"  # „jeden stupeň“, ale „dvacet jedna stupňů“
    if n >= 10**12:
        return " ".join(_ONES[int(c)] for c in str(n))
    out = []
    for size, (single, few, many), first, second in _SCALES:
        k, n = divmod(n, size)
        if k == 1:
            out.append(f"{first} {single}".strip())
        elif k:
            tail = k % 100
            form = few if tail in (2, 3, 4) and k < 5 else many
            out.append(f"{number_words(k, two=second)} {form}")
    k, n = divmod(n, 100)
    if k:
        out.append(_HUNDREDS[k])
    if n >= 20:
        out.append(_TENS[n // 10])
        n %= 10
    if n or not out:
        out.append({1: one, 2: two}.get(n, _ONES[n]))
    return " ".join(out)


def _with_unit(number: str, unit: str) -> str:
    one, few, many, fraction = _UNITS[unit]
    if "," in number:
        whole, part = number.split(",")
        return f"{_decimal(whole, part)} {fraction}"
    n = int(re.sub(r"\D", "", number))
    gender = ("jedna", "dvě") if unit in _FEMININE else ("jedno", "dvě") if unit in _NEUTER else ("jeden", "dva")
    return f"{number_words(n, *gender)} {one if n == 1 else few if n in (2, 3, 4) else many}"


def _decimal(whole: str, part: str) -> str:
    n = int(re.sub(r"\D", "", whole))
    zeros = len(part) - len(part.lstrip("0"))
    tail = " ".join(["nula"] * zeros + ([number_words(int(part))] if int(part) else []))
    whole_word = "celá" if n == 1 else "celé" if n in (2, 3, 4) else "celých"
    return f"{number_words(n, 'jedna', 'dvě')} {whole_word} {tail}"


def normalize(text: str) -> tuple[str, list[str]]:
    """Vrátí text ke čtení a místa, kde má člověk nebo agent zkontrolovat pád."""
    notes: list[str] = []

    def keep(pattern: str, build, src: str, check: bool = True) -> str:
        def swap(m: re.Match) -> str:
            new = build(m)
            if new != m[0] and check:
                notes.append(f"„{m[0].strip()}“ → „{new.strip()}“")
            return new

        return re.sub(pattern, swap, src)

    for pattern, word in sorted(_ABBR.items(), key=lambda kv: -len(kv[0])):
        # tečka zkratky na konci textu nebo před velkým písmenem je zároveň tečka věty
        text = re.sub(rf"(?<!\w){pattern}(\s+(?=[A-ZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ„])|\s*$)?",
                      lambda m, w=word: w + ("." + m[1] if m[1] is not None and w.startswith("a ") else m[1] or ""),
                      text)  # fmt: skip

    def date(m: re.Match) -> str:
        d, mo = int(m[1]), int(m[2])
        if not (1 <= d <= 31 and 1 <= mo <= 12):
            return m[0]
        return f"{_DAY[d - 1]} {_MONTH[mo - 1]}" + (f" {number_words(int(m[3]))}" if m[3] else "")

    text = keep(r"\b(\d{1,2})\. ?(\d{1,2})\.(?: ?(\d{4})\b)?", date, text, check=False)
    text = keep(rf"\b(\d{{1,2}})\. (?=(?:{'|'.join(_MONTH)})\b)",
                lambda m: _DAY[int(m[1]) - 1] + " " if 1 <= int(m[1]) <= 31 else m[0], text, check=False)  # fmt: skip
    text = keep(r"\b([01]?\d|2[0-3]):([0-5]\d)\b",
                lambda m: number_words(int(m[1])) + ("" if m[2] == "00" else (" nula" if m[2][0] == "0" else "") + " "
                + number_words(int(m[2]))) + (" hodin" if m[2] == "00" else ""), text)  # fmt: skip
    units = "|".join(re.escape(u) for u in sorted(_UNITS, key=len, reverse=True))
    text = keep(rf"(?<![\w,])((?:{_NUM})(?:,\d+)?)[ \u00a0]?({units})(?!\w)", lambda m: _with_unit(m[1], m[2]), text)
    text = keep(rf"(?<![\w,])({_NUM}),(\d+)\b", lambda m: _decimal(m[1], m[2]), text)
    text = keep(rf"(?<![\w,])({_NUM})(?!\w)", lambda m: number_words(int(re.sub(r"\D", "", m[1]))), text)
    return text, notes


def plain(text: str, language: str = "cs") -> str:
    """Tvar pro porovnání s přepisem: malá písmena, čísla slovy, bez interpunkce."""
    text = normalize(text)[0] if language == "cs" else text
    return re.sub(r"[^\w]+", " ", text.lower()).strip()


def char_error_rate(want: str, got: str, language: str = "cs") -> float:
    a, b = plain(want, language).replace(" ", ""), plain(got, language).replace(" ", "")
    if not a:
        return 0.0 if not b else 1.0
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
    return row[-1] / len(a)
