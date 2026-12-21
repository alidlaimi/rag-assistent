"""Quellenliste der Dokumente (data/sources.csv).

Spalte `gruppen`: Wer ein Dokument sehen darf, getrennt durch Semikolon, z.B. "alle" oder
"personal;informatik". Das bildet die Berechtigungen einer Dokumentablage wie SharePoint nach.
"""

import csv
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
SOURCES_FILE = DATA_DIR / "sources.csv"


@dataclass(frozen=True)
class Source:
    id: str
    titel: str
    herausgeber: str
    stand: str
    dateiname: str
    url: str
    gruppen: str

    @property
    def pfad(self) -> Path:
        # Öffentliche PDFs liegen in data/raw/ (heruntergeladen, nicht im Repository).
        # Erfundene interne Testdokumente liegen als Text in data/intern/ (im Repository).
        if "/" in self.dateiname:
            return DATA_DIR / self.dateiname
        return RAW_DIR / self.dateiname

    @property
    def gruppen_liste(self) -> list[str]:
        liste = [g.strip() for g in self.gruppen.split(";") if g.strip()]
        if not liste:
            raise ValueError(f"Dokument {self.id}: Spalte 'gruppen' ist leer")
        return liste


def load_sources(path: Path = SOURCES_FILE) -> list[Source]:
    """Liest die Quellenliste. Eine Zeile pro Dokument."""
    with open(path, encoding="utf-8", newline="") as f:
        return [Source(**row) for row in csv.DictReader(f)]
