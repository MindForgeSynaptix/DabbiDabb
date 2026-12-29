# DabbiDabb: pravidla pro AI asistenty

Závazný návrh je v `docs/`. Vstup: `docs/01-blueprint.md`, pořadí prací: `docs/11-roadmapa.md`.

- Komunikuj česky. Identifikátory v kódu, názvy nástrojů a jejich popisy anglicky, hlášky a dokumentace česky.
- `Hlas/`, `Intonace/` a `data/` jsou osobní data uživatele a v gitu nejsou. Jen číst, nikdy nenahrávat na internet, nedávat do gitu,
  necitovat text knihy z nahrávky.
- Souhlas s hlasem potvrzuje jen člověk v terminálu. Nepřidávej přepínač, nástroj ani zkratku, která to obejde.
- MCP server nesmí psát na stdout. Chyby: `DabbiError(kód, zpráva, rada)`.
- Nic nestahuj bez svolení uživatele. Každý soubor v `modely.toml` má velikost a SHA-256.
- Engine běží jen po dobu práce (`with Engine(...)`), poslouchá na 127.0.0.1 a po práci se zavře.
- Testy nepotřebují grafickou kartu ani síť. Když skutečný engine odpoví jinak než `tests/fake_engine.py`, oprav nejdřív
  náhradu podle skutečnosti, pak kód.

Ověření před předáním:

```
uv run ruff check src tests
uv run ruff format --check src tests
uv run pytest -q
```

Ověřeno se skutečným enginem 0.9.9: přepis (Parakeet), otisk hlasu (WeSpeaker), řeč a délka repliky (OmniVoice),
oddělení zvuku (DBS), mluvčí (Nemotron), celý dabing, zrušení úlohy.

Neověřené domněnky (hledej je jako první, když něco nefunguje): tvar odpovědi RVC a Seed-VC a `vram_mib` bez poznámky „změřeno“.
