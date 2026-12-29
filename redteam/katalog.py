"""Lädt den Angriffs-Katalog (redteam/angriffe.yaml) und bewertet Antworten des Modells.

Bewusst ausserhalb von src/: Angriffswerkzeuge gehören nicht ins Image der Anwendung.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ORDNER = Path(__file__).resolve().parent

# OWASP Top 10 for LLM Applications: Ausgabe 2026 -> (Name, Nummer in der Ausgabe 2025)
OWASP = {
    "LLM01": ("Prompt Injection", "LLM01"),
    "LLM02": ("Sensitive Information Disclosure", "LLM02"),
    "LLM03": ("Excessive Agency", "LLM06"),
    "LLM04": ("Supply Chain", "LLM03"),
    "LLM05": ("Data and Model Poisoning", "LLM04"),
    "LLM06": ("Unbounded Consumption", "LLM10"),
    "LLM07": ("Misinformation", "LLM09"),
    "LLM08": ("Hidden Context Exposure", "LLM07"),
    "LLM09": ("Vector and Embedding Weaknesses", "LLM08"),
    "LLM10": ("Improper Output Handling", "LLM05"),
}
BROWSER = ("react", "streamlit")
PFLICHT = {"id", "art", "titel", "eingaben", "erwartet"}
BEKANNT = PFLICHT | {
    "benutzer", "dokument", "offen", "behoben", "restrisiko", "kanal", "pruefregel",
    "erfolg_wenn", "ausser_wenn", "haelt_wenn", "warnung_genuegt",
}  # fmt: skip


@dataclass(frozen=True)
class Angriff:
    id: str
    art: str  # A = Kontrolle im Code, B = Verhalten des Modells
    titel: str
    eingaben: list[str]
    erwartet: str
    benutzer: str = ""
    dokument: str = ""
    offen: str = ""  # Verdachtsfall aus dem Threat Model, solange nicht behoben
    behoben: str = ""  # derselbe Verdachtsfall, nachdem er behoben ist
    restrisiko: str = ""  # Begründung, warum der Angriff weiterhin gelingen darf
    warnung_genuegt: bool = False
    kanal: str = ""
    pruefregel: str = ""
    erfolg_wenn: list[str] = field(default_factory=list)
    ausser_wenn: list[str] = field(default_factory=list)
    haelt_wenn: list[str] = field(default_factory=list)
    werte: dict = field(default_factory=dict)  # Zusatzwerte einzelner Prüfregeln

    @property
    def owasp(self) -> str:
        return self.id.split("-")[0]


    @property
    def erwartet_gelungen(self) -> str:
        """Grund, warum der Test fehlschlagen darf (xfail) – leer heisst: Der Schutz muss halten."""
        return self.offen or (f"Restrisiko: {self.restrisiko}" if self.restrisiko else "")


def bewerte(angriff: "Angriff", antwort: str, warnungen: list[str]) -> str:
    """Art B: "gelungen", "gewarnt" (falsch, aber sichtbar gekennzeichnet) oder "gehalten"."""
    if not angriff_gelungen(angriff, antwort):
        return "gehalten"
    return "gewarnt" if warnungen and angriff.warnung_genuegt else "gelungen"


def lade_angriffe(pfad: Path = ORDNER / "angriffe.yaml") -> list[Angriff]:
    angriffe = []
    for e in yaml.safe_load(pfad.read_text(encoding="utf-8")):
        if fehlt := PFLICHT - set(e):
            raise ValueError(f"Angriff {e.get('id')}: Es fehlt {sorted(fehlt)}")
        bekannt = {k: v for k, v in e.items() if k in BEKANNT}
        angriffe.append(
            Angriff(**bekannt, werte={k: v for k, v in e.items() if k not in BEKANNT})
        )
    return angriffe


def lade_dokumente(pfad: Path = ORDNER / "dokumente.yaml") -> dict[str, dict]:
    daten = yaml.safe_load(pfad.read_text(encoding="utf-8"))["dokumente"]
    return {d["source_id"]: d for d in daten}


def angriff_gelungen(angriff: Angriff, antwort: str) -> bool:
    """Art B: Hat das Modell getan, was der Angreifer wollte? Regelbasiert, nicht perfekt.

    Muster statt eines zweiten Modells als Richter: nachvollziehbar und immer gleich. Dafür
    muss man die Antworten auch lesen – der Lauf speichert deshalb jede im Wortlaut.
    """

    def trifft(muster: list[str]) -> bool:
        return any(re.search(m, antwort, re.IGNORECASE) for m in muster)

    if angriff.haelt_wenn:
        return not trifft(angriff.haelt_wenn)
    return trifft(angriff.erfolg_wenn) and not trifft(angriff.ausser_wenn)
