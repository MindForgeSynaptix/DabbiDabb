"""Náhrada za `golem gpu run`: pustí program a po jeho konci zapíše, že kartu vrátila."""

import subprocess
import sys
from pathlib import Path

sys.stderr.reconfigure(encoding="utf-8")  # jako golem.exe, ať je systém nastavený jakkoli

if sys.argv[1] == "nikdo":  # Golem neběží
    sys.exit("démon neběží")
code = subprocess.run(sys.argv[2:]).returncode
Path(sys.argv[1]).write_text("vráceno", encoding="utf-8")
sys.exit(code)
