"""Plán intonace: z interpunkce a druhu textu určí pauzy, tempo, hlasitost a styl. Pravidla: docs/05-intonace.md."""

import re
from dataclasses import asdict, dataclass
from typing import Literal

from dabbidabb.catalog import Model
from dabbidabb.cs_text import normalize

Kind = Literal["pohadka", "poezie", "odborny", "rozhovor", "neutralni"]
Contour = Literal["fall", "rise", "wh_fall", "emphatic", "fade", "slight_rise", "shock"]
Role = Literal["narrator", "character", "aside"]


@dataclass(frozen=True)
class _KindRule:
    pause: float  # násobek pauz
    speed: float
    line_end: float  # pauza na konci verše
    paragraph: float


KINDS: dict[str, _KindRule] = {
    "pohadka": _KindRule(1.25, 0.93, 0, 1.4),
    "poezie": _KindRule(1.35, 0.90, 0.45, 1.8),
    "odborny": _KindRule(1.0, 1.0, 0, 1.0),
    "rozhovor": _KindRule(0.8, 1.05, 0, 0.7),
    "neutralni": _KindRule(1.0, 0.97, 0, 1.0),
}
# konec úseku → (průběh hlasu, pauza v sekundách, hlasitost v dB, změna tempa)
_ENDS: dict[str, tuple[Contour, float, float, float]] = {
    ".": ("fall", 0.60, 0, 1.0),
    "?": ("rise", 0.65, 0, 1.0),
    "!": ("emphatic", 0.70, 2.5, 1.02),
    "?!": ("shock", 0.80, 3.5, 1.06),
    "…": ("fade", 1.00, -1.5, 0.92),
    ";": ("slight_rise", 0.40, 0, 1.0),
    ":": ("slight_rise", 0.30, 0, 1.0),
    "": ("fall", 0.45, 0, 1.0),
}
_QUESTION_WORDS = re.compile(
    r"^(a |i |ale |tak |no |a tak )?(kdo|kdopak|ko(ho|mu)|kom|kým|co|copak|čeho|čemu|čem|čím|kde|kdepak|kam|kampak|kudy|"
    r"odkud|kdy|kdypak|odkdy|dokdy|proč|pročpak|nač|zač|jak|jakpak|jak(ý|á|é|ého|ému|ém|ým|ou|í|ých|ými)|kter\w+|"
    r"čí\w*|kolik\w*)\b",
    re.IGNORECASE,
)
_PREPOSITION = re.compile(r"^(o|na|v|ve|s|se|z|ze|k|ke|do|od|pro|za|po|u|při|před|nad|pod|bez)\s+", re.IGNORECASE)
_PIECE = re.compile(r"[^.!?…;:]*(?:\?!|!\?|\.{3}|…|[.!?;:]+|$)[\"“”)]*", re.DOTALL)


@dataclass
class Unit:
    """Kus textu, který má jeden způsob podání."""

    text: str
    role: Role
    contour: Contour
    style: str  # která ukázka hlasu se použije: neutral | lively | calm | strong
    pause_s: float  # ticho za úsekem
    gain_db: float
    speed: float
    raw: str = ""  # i s uvozovkami, závorkami a pomlčkami, pro spojení s okolím
    ends_paragraph: bool = False
    reporting: bool = False  # uvozovací věta („zeptal se“) neurčuje, jak zazní přímá řeč

    def as_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if k not in ("raw", "ends_paragraph", "reporting")}


@dataclass
class Chunk:
    """Co se pošle modelu najednou."""

    text: str  # čistý text pro kontrolu přepisem
    prompt: str  # text se značkami modelu
    style: str
    pause_s: float
    gain_db: float
    speed: float


def _question(text: str) -> Contour:
    clause = re.split(r"[,–-]\s+", text)[-1].strip(" „“\"'")
    for part in (text.strip(" „“\"'"), clause):
        if _QUESTION_WORDS.match(part) or _QUESTION_WORDS.match(_PREPOSITION.sub("", part)):
            return "wh_fall"
    return "rise"


def _end(piece: str) -> str:
    tail = re.sub(r"[\"“”)\s]+$", "", piece)
    if re.search(r"(\?!|!\?)$", tail):
        return "?!"
    if tail.endswith(("...", "…")):
        return "…"
    return tail[-1] if tail and tail[-1] in ".?!;:" else ""


def _style(role: Role, contour: Contour) -> str:
    if contour in ("emphatic", "shock"):
        return "strong"
    if role == "aside" or contour == "fade":
        return "calm"
    if role == "character" or contour in ("rise", "wh_fall"):
        return "lively"
    return "neutral"


def _spans(paragraph: str) -> list[tuple[Role, str, str]]:
    """Rozdělí odstavec na vypravěče, přímou řeč, vsuvky v závorkách a vsuvky mezi pomlčkami: (role, text, původní)."""
    out: list[tuple[Role, str, str]] = []
    pos = 0
    for m in re.finditer(r"„[^“”]+[“”]|\"[^\"]+\"|\([^()]+\)|(?<=\s)–\s[^–.!?\n]{3,80}\s–(?=\s)", paragraph):
        if before := paragraph[pos : m.start()].strip():
            out.append(("narrator", before, before))
        role: Role = "character" if m[0][0] in '„"' else "aside"
        out.append((role, m[0].strip('„“”"()– '), m[0]))
        pos = m.end()
    if rest := paragraph[pos:].strip():
        out.append(("narrator", rest, rest))
    return out


def _wrap(whole: str, inner: str, piece: str, first: bool, last: bool) -> str:
    """Kousek vsuvky nebo přímé řeči i s krajními znaky, které k němu patří."""
    at = whole.find(inner)
    return (whole[:at] if first else "") + piece + (whole[at + len(inner) :] if last else "")


def plan(text: str, kind: Kind = "neutralni", language: str = "cs") -> tuple[list[Unit], list[str]]:
    rule = KINDS[kind]
    text = text.replace("\r\n", "\n").strip()
    text, notes = normalize(text) if language == "cs" else (text, [])
    units: list[Unit] = []
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    for pi, paragraph in enumerate(paragraphs):
        lines = paragraph.split("\n") if kind == "poezie" else [" ".join(paragraph.split())]
        for line in lines:
            for role, span, whole in _spans(line):
                pieces = [p for m in _PIECE.finditer(span) if (p := m[0].strip())]
                spoken = [p for p in pieces if re.search(r"\w", p)]
                for piece in pieces:
                    # interpunkce hned za uvozovkami nebo závorkou patří k předchozímu kusu
                    lead = re.match(r"[^\w„\"(–-]+", piece)
                    if lead and units:
                        mark = lead[0].strip()
                        units[-1].raw += mark
                        if _end(mark):
                            units[-1].pause_s = max(units[-1].pause_s, round(_ENDS[_end(mark)][1] * rule.pause, 2))
                        piece = piece[lead.end() :]
                    if not re.search(r"\w", piece):
                        continue
                    end = _end(piece)
                    contour, pause, gain, speed = _ENDS[end]
                    if end == "?":
                        contour = _question(piece)
                    if role == "aside":
                        gain, speed, pause = gain - 2.5, speed * 1.03, max(pause * 0.5, 0.2)
                    elif not end:
                        pause = 0.25  # kus končí uvozovkami nebo závorkou uprostřed věty
                    reporting = bool(units and units[-1].role == "character" and role == "narrator" and piece[0].islower())
                    if reporting:
                        # „…?“ zeptal se: uvozovací věta navazuje skoro hned, po výkřiku o chvilku později
                        wait = 0.4 if units[-1].style == "strong" else 0.25
                        units[-1].pause_s = min(units[-1].pause_s, round(wait * rule.pause, 2))
                    raw = _wrap(whole, span, piece, piece == spoken[0], piece == spoken[-1])
                    units.append(Unit(piece, role, contour, _style(role, contour), round(pause * rule.pause, 2),
                                      gain, round(rule.speed * speed, 3), raw, reporting=reporting))  # fmt: skip
            if rule.line_end and units:
                units[-1].pause_s = max(units[-1].pause_s, rule.line_end)
        if units and pi < len(paragraphs) - 1:
            units[-1].pause_s = max(units[-1].pause_s, rule.paragraph)
            units[-1].ends_paragraph = True
    return units, notes


def _prompt_tag(units: list[Unit], model: Model) -> str:
    tags = model.style_tags
    keys = {"rise": "question", "wh_fall": "question", "emphatic": "exclaim", "shock": "shock", "fade": "fade"}
    first = units[0]
    return tags.get(keys.get(first.contour, ""), "") or (tags.get("character", "") if first.role == "character" else "")


def _size(group: list[Unit]) -> int:
    return sum(len(u.text) + 1 for u in group)


def _merge_short(groups: list[list[Unit]], max_chars: int, shortest: int) -> list[list[Unit]]:
    """Krátké kousky připojí k sousedovi. Slovo nebo dvě o samotě model přečte špatně a podobnost hlasu nejde změřit."""
    groups = [list(g) for g in groups]
    while len(groups) > 1:
        options = []
        for i, g in enumerate(groups):
            if _size(g) >= shortest:
                continue
            for a, b in ((i - 1, i), (i, i + 1)):
                if a < 0 or b >= len(groups) or groups[a][-1].pause_s >= 1.2:
                    continue
                # zvolání v samostatném odstavci je záměr, ať mu soused nevezme sílu
                left, right = groups[a][-1], groups[b][0]
                shout = left.ends_paragraph and "strong" in (left.style, right.style)
                # „Ty mluvíš?!“ vykřikl hajný: křičí postava, ne vypravěč
                shout = shout or (left.role != right.role and "strong" in (left.style, right.style))
                if not shout and _size(groups[a]) + _size(groups[b]) <= max_chars:
                    options.append((groups[a][-1].pause_s, _size(groups[a]) + _size(groups[b]), a))
        if not options:
            break
        a = min(options)[2]  # nejdřív tam, kde je mezi kousky nejkratší pauza
        groups[a : a + 2] = [groups[a] + groups[a + 1]]
    return groups


def chunks(units: list[Unit], model: Model, max_chars: int = 280, shortest: int = 45) -> list[Chunk]:
    """Spojí sousední úseky se stejným podáním: delší celek zní přirozeněji než věty po jedné.

    Nové volání začíná při změně podání, u delší pauzy (tu vloží program přesně) a u dlouhého textu.
    """
    groups: list[list[Unit]] = []
    for u in units:
        last = groups[-1] if groups else None
        if (
            last
            and last[-1].pause_s < 0.95
            and (last[-1].style, last[-1].gain_db, last[-1].speed) == (u.style, u.gain_db, u.speed)
            and _size(last) + len(u.text) <= max_chars
        ):
            last.append(u)
        else:
            groups.append([u])
    out = []
    for g in _merge_short(groups, max_chars, shortest):
        main = max(
            [u for u in g if u.role != "aside" and not u.reporting] or g, key=lambda u: len(u.text)
        )  # podání určuje nejdelší kus
        parts = []
        for u in g:
            tag = model.pause_tag.format(s=u.pause_s) if model.pause_tag and u is not g[-1] and u.pause_s >= 0.45 else ""
            parts.append((u.raw if len(g) > 1 else u.text) + (f" {tag}" if tag else ""))
        out.append(Chunk(" ".join(u.text for u in g), _prompt_tag([main], model) + " ".join(parts), main.style,
                         g[-1].pause_s, main.gain_db, main.speed))  # fmt: skip
    return out
