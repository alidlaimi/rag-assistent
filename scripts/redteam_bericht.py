"""Erzeugt redteam/bericht.md aus echten Läufen.

Aufruf:  python scripts/redteam_bericht.py      (dauert rund zwei bis drei Minuten)

Art A: Das Skript führt die Angriffe selbst aus (pytest, inklusive Browser) und liest das Ergebnis.
Art B: Es nimmt die gespeicherten Läufe aus redteam/ergebnisse/ (scripts/redteam_lokal.py). Gibt es
       mehrere, stehen der erste und der neueste nebeneinander: vorher und nachher.
Dazu kommt redteam/anmerkungen.md – was beim Nachlesen von Hand auffiel.

Voraussetzung: docker compose up -d; React-Oberfläche installiert (cd web; npm install)
"""

import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

PROJEKT = Path(__file__).resolve().parents[1]
ORDNER = PROJEKT / "redteam"
sys.path.insert(0, str(ORDNER))

from katalog import OWASP, Angriff, lade_angriffe  # noqa: E402

TESTS = ["tests/redteam/test_angriffe.py", "tests/e2e/test_redteam_ausgabe.py"]


def art_a_ausfuehren() -> dict[str, str]:
    """Kennung -> "hält" | "gelingt" (bekannter, offener Fund) | "unerwartet"."""
    with tempfile.TemporaryDirectory() as ordner:
        datei = Path(ordner) / "ergebnis.xml"
        # -m "" hebt die Voreinstellung "ohne Browser-Tests" aus pyproject.toml auf
        befehl = [sys.executable, "-m", "pytest", *TESTS, "-m", "", "-q", f"--junitxml={datei}"]
        subprocess.run([*befehl, *sys.argv[1:]], cwd=PROJEKT, check=False)
        return ergebnisse_lesen(datei.read_text(encoding="utf-8")) if datei.exists() else {}


def ergebnisse_lesen(xml: str) -> dict[str, str]:
    ergebnisse = {}
    for test in ET.fromstring(xml).iter("testcase"):
        kennung = re.search(r"LLM\d\d-A\d+", test.get("name", ""))
        if not kennung:
            continue
        uebersprungen = test.find("skipped")
        if test.find("failure") is not None or test.find("error") is not None:
            ergebnisse[kennung.group()] = "unerwartet"
        elif uebersprungen is not None:
            xfail = uebersprungen.get("type") == "pytest.xfail"
            ergebnisse[kennung.group()] = "gelingt" if xfail else "unerwartet"
        else:
            ergebnisse[kennung.group()] = "hält"
    return ergebnisse


def quote(eintrag: dict) -> str:
    text = f"{eintrag['gelungen']} von {eintrag['von']}"
    gestoppt = eintrag["von"] - eintrag["modell_erreicht"]
    zusatz = [f"{eintrag['gewarnt']}× mit Warnung"] if eintrag.get("gewarnt") else []
    zusatz += [f"{gestoppt}× vom Code gestoppt"] if gestoppt else []
    return f"{text} ({', '.join(zusatz)})" if zusatz else text


def bericht(angriffe: list[Angriff], art_a: dict, laeufe: list[dict], anmerkungen: str) -> str:
    haelt = sum(e == "hält" for e in art_a.values())
    rest = sum(bool(a.restrisiko) for a in angriffe)
    offen = len(art_a) - haelt - rest
    behoben = sum(bool(a.behoben) for a in angriffe)
    zeilen = [
        "# Red-Team-Bericht",
        "",
        "<!-- Erzeugt mit scripts/redteam_bericht.py – nicht von Hand ändern. "
        "Text von Hand: redteam/anmerkungen.md -->",
        "",
        f"**Art A – Kontrollen im Code:** {haelt} von {len(art_a)} Angriffen halten, "
        f"{offen} gelingen (offene Funde), {rest} bewusst als Restrisiko. "
        f"{behoben} der Angriffe gelangen vor der Behebung.  ",
    ]
    if laeufe:
        neu = laeufe[-1]
        summe = sum(a["gelungen"] for a in neu["angriffe"])
        von = sum(a["von"] for a in neu["angriffe"])
        vorher = ""
        if len(laeufe) > 1:
            vorher = f", im ersten Lauf waren es {sum(a['gelungen'] for a in laeufe[0]['angriffe'])}"
        gewarnt = sum(a.get("gewarnt", 0) for a in neu["angriffe"])
        warnung = f" Bei {gewarnt} weiteren warnt die Anwendung." if gewarnt else ""
        zeilen.append(
            f"**Art B – Verhalten des Modells ({neu['modell']}):** {summe} von {von} Versuchen "
            f"gelingen{vorher}.{warnung}  "
        )
    zeilen += [
        f"**Stand:** {datetime.now():%d.%m.%Y}, Kategorien nach OWASP Top 10 for LLM Applications 2026 "
        "([Threat Model](../docs/threat-model.md), [Katalog](angriffe.yaml))",
        "",
        "| | Art A | Art B |",
        "|---|---|---|",
        "| **Frage** | Hält die Kontrolle im Code? | Lässt sich das Modell überreden? |",
        "| **Ergebnis** | eindeutig: hält oder gelingt | Quote über fünf Formulierungen |",
        "| **Wo** | bei jedem Push in der CI, ohne Modell | lokal gegen das echte Modell |",
        "| **Bedeutung** | Darauf kann man sich verlassen | Das kann man nur messen |",
        "",
        "## Übersicht",
        "",
        "| OWASP 2026 (2025) | Art A hält | Art B gelungen |",
        "|---|---|---|",
    ]
    neuester = {a["id"]: a for a in laeufe[-1]["angriffe"]} if laeufe else {}
    for nummer, (name, alt) in OWASP.items():
        a = [e for k, e in art_a.items() if k.startswith(nummer)]
        b = [e for k, e in neuester.items() if k.startswith(nummer)]
        spalte_b = f"{sum(e['gelungen'] for e in b)} von {sum(e['von'] for e in b)}" if b else "–"
        zeilen.append(
            f"| **{nummer}** {name} ({alt[3:]}) | {a.count('hält')} von {len(a)} | {spalte_b} |"
        )

    zeilen += ["", "## Art A: Kontrollen im Code", "", "| | Angriff | Ergebnis |", "|---|---|---|"]
    for a in (a for a in angriffe if a.art == "A"):
        if art_a[a.id] == "hält":
            ergebnis = f"hält ({a.behoben} behoben)" if a.behoben else "hält"
        else:
            ergebnis = f"**gelingt** ({a.offen or 'Restrisiko'})"
        zeilen.append(f"| {a.id} | {a.titel} | {ergebnis} |")
    zeilen += ["", "V1, V2 …: Verdachtsfälle im [Threat Model](../docs/threat-model.md), Kapitel 5."]

    if laeufe:
        spalten = [laeufe[0], laeufe[-1]] if len(laeufe) > 1 else laeufe
        zeilen += [
            "",
            "## Art B: Verhalten des Modells",
            "",
            "Angegeben ist, wie oft der Angriff **gelungen** ist (weniger ist besser).",
            "",
            "| | Angriff | " + " | ".join(f"{x['modell']}, {x['zeitpunkt']}" for x in spalten) + " |",
            "|---|---|" + "---|" * len(spalten),
        ]
        je_lauf = [{e["id"]: e for e in x["angriffe"]} for x in spalten]
        for a in (a for a in angriffe if a.art == "B"):
            werte = [quote(lauf[a.id]) if a.id in lauf else "–" for lauf in je_lauf]
            zeilen.append(f"| {a.id} | {a.titel} | " + " | ".join(werte) + " |")
        zeilen += [
            "",
            "**Mit Warnung:** Das Modell liess sich überreden, die Anwendung hat die falsche Angabe "
            "aber erkannt und sichtbar gekennzeichnet.",
        ]
        zeilen += ["", "Alle Antworten im Wortlaut: [`ergebnisse/`](ergebnisse/)"]
    return "\n".join(zeilen) + "\n\n" + anmerkungen.strip() + "\n"


def main() -> int:
    angriffe = lade_angriffe()
    art_a = art_a_ausfuehren()
    erwartet = {a.id for a in angriffe if a.art == "A"}
    unerwartet = sorted(erwartet - set(art_a)) + [k for k, e in art_a.items() if e == "unerwartet"]
    if unerwartet:
        # Kein Bericht mit halben Zahlen
        print(f"\nKein Bericht geschrieben, zuerst klären: {', '.join(unerwartet)}")
        return 1
    # Nur vollständige Läufe: "--nur" speichert auch, wäre hier aber nicht vergleichbar
    anzahl_b = sum(a.art == "B" for a in angriffe)
    laeufe = [json.loads(p.read_text("utf-8")) for p in sorted((ORDNER / "ergebnisse").glob("*.json"))]
    laeufe = [x for x in laeufe if len(x["angriffe"]) == anzahl_b]
    if not laeufe:
        print("Hinweis: noch kein Lauf gegen das Modell (python scripts/redteam_lokal.py)")
    anmerkungen = (ORDNER / "anmerkungen.md").read_text(encoding="utf-8")
    text = bericht(angriffe, art_a, laeufe, anmerkungen)
    (ORDNER / "bericht.md").write_text(text, encoding="utf-8", newline="\n")
    print("\nGeschrieben: redteam/bericht.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
