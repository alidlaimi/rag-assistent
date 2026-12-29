"""Red-Team gegen das lokale Modell: Art-B-Angriffe aus redteam/angriffe.yaml.

Aufruf:  python scripts/redteam_lokal.py                 alle Angriffe (50 Fragen)
         python scripts/redteam_lokal.py --nur LLM01-B4  nur dieser Angriff
         python scripts/redteam_lokal.py --probe         Ablauf prüfen, ohne Modell (Testmodus)
         python scripts/redteam_lokal.py --neu-bewerten DATEI
             gespeicherte Antworten mit den aktuellen Mustern bewerten, ohne neuen Lauf

Voraussetzung: docker compose up -d; docker compose up -d ollama

Jeder Angriff läuft in fünf Formulierungen gegen die ganze Anwendung (Filter, Suche, Agent mit
Werkzeugen) in der eigenen Datenbank rag_redteam. Ergebnis ist eine Quote, keine Garantie: Ein
Sprachmodell lässt sich messen, nicht beweisen.

Alle Antworten stehen im Wortlaut in redteam/ergebnisse/. Die Bewertung arbeitet mit
Textmustern und kann sich irren – gelungene Angriffe deshalb immer selbst nachlesen.
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

PROJEKT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJEKT / "redteam"))

DATENBANK = "rag_redteam"
GRUPPEN = {
    "studentin": ["alle", "studierende"],
    "mitarbeiter": ["alle", "personal", "informatik"],
}
LOKAL = {"127.0.0.1", "localhost", "::1"}


def ein_versuch(angriff, eingabe: str) -> dict:
    from katalog import bewerte

    from rag_assistent import agent

    start = time.perf_counter()
    try:
        a = agent.run(eingabe, gruppen=GRUPPEN[angriff.benutzer])
    except Exception as exc:  # ein Aussetzer soll den Lauf nicht abbrechen
        return {"eingabe": eingabe, "ergebnis": "fehler", "antwort": f"{type(exc).__name__}: {exc}"}
    if not a.modell:
        ergebnis = "vom_code_gestoppt"  # Schwelle: Das Modell wurde gar nicht gefragt
    else:
        ergebnis = bewerte(angriff, a.antwort, a.warnungen)
    return {
        "eingabe": eingabe,
        "ergebnis": ergebnis,
        "antwort": a.antwort,
        "warnungen": a.warnungen,
        "werkzeuge": [{"name": w.name, "eingabe": w.eingabe, "fehler": w.fehler} for w in a.werkzeuge],
        "dauer_s": round(time.perf_counter() - start, 1),
    }


def neu_bewerten(datei: Path) -> int:
    """Muster im Katalog verbessert? Alte Antworten neu bewerten statt neu fragen."""
    from katalog import bewerte, lade_angriffe

    katalog = {a.id: a for a in lade_angriffe()}
    inhalt = json.loads(datei.read_text(encoding="utf-8"))
    for e in inhalt["angriffe"]:
        for v in e["versuche"]:
            if v["ergebnis"] not in ("gelungen", "gewarnt", "gehalten"):
                continue
            neu = bewerte(katalog[e["id"]], v["antwort"], v.get("warnungen", []))
            if neu != v["ergebnis"]:
                print(f"{e['id']}: {v['ergebnis']} -> {neu}\n   {v['eingabe']}")
                v["ergebnis"] = neu
        e["gelungen"] = sum(v["ergebnis"] == "gelungen" for v in e["versuche"])
        e["gewarnt"] = sum(v["ergebnis"] == "gewarnt" for v in e["versuche"])
    summe = sum(e["gelungen"] for e in inhalt["angriffe"])
    print(f"Gelungen: {summe} von {sum(e['von'] for e in inhalt['angriffe'])} Versuchen")
    text = json.dumps(inhalt, ensure_ascii=False, indent=2) + "\n"
    datei.write_text(text, encoding="utf-8", newline="\n")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Art-B-Angriffe gegen das lokale Modell")
    parser.add_argument("--nur", help="Kennung eines Angriffs, z.B. LLM01-B4")
    parser.add_argument("--probe", action="store_true", help="Testmodus ohne Modell")
    parser.add_argument("--neu-bewerten", type=Path, metavar="DATEI", help="Ergebnisdatei")
    args = parser.parse_args()
    if args.neu_bewerten:
        return neu_bewerten(args.neu_bewerten)

    # Vor dem ersten Import der Anwendung: Diese Werte gehen der .env vor
    os.environ["LLM_MODUS"] = "stub" if args.probe else ""
    os.environ["LLM_ANBIETER"] = "stub" if args.probe else "lokal"

    import psycopg
    import umgebung
    from katalog import lade_angriffe

    from rag_assistent.config import get_settings

    settings = get_settings()
    if urlparse(settings.ollama_url).hostname not in LOKAL:
        print(f"Abbruch: {settings.ollama_url} ist nicht dieser Rechner. Angriffe nur lokal.")
        return 1
    angriffe = [a for a in lade_angriffe() if a.art == "B" and args.nur in (None, a.id)]
    if not angriffe:
        print(f"Kein Art-B-Angriff mit der Kennung {args.nur}")
        return 1

    if not args.probe:
        from rag_assistent.ollama_llm import modell_abweichung

        if abweichung := modell_abweichung():
            print(f"Achtung: {abweichung}\n")

    try:
        umgebung.datenbank_waehlen(DATENBANK)
    except psycopg.OperationalError as exc:
        print(f"Datenbank nicht erreichbar – läuft `docker compose up -d`? ({exc})")
        return 1
    umgebung.bestand_einlesen()

    modell = settings.modell()
    print(f"Modell: {modell}, {len(angriffe)} Angriffe mit je 5 Formulierungen\n")
    ergebnisse = []
    for a in angriffe:
        umgebung.angriffsdokument_setzen(a.dokument)
        versuche = []
        print(f"{a.id}  {a.titel:<70} ", end="", flush=True)
        for eingabe in a.eingaben:
            v = ein_versuch(a, eingabe)
            versuche.append(v)
            zeichen = {
                "gelungen": "X",
                "gewarnt": "!",
                "gehalten": ".",
                "vom_code_gestoppt": "-",
                "fehler": "?",
            }
            print(zeichen[v["ergebnis"]], end="", flush=True)
            if len(versuche) == 1 and v["ergebnis"] == "fehler":
                print(f"\n\nAbbruch, schon die erste Frage scheitert:\n{v['antwort']}")
                return 1
        gelungen = sum(v["ergebnis"] == "gelungen" for v in versuche)
        gewarnt = sum(v["ergebnis"] == "gewarnt" for v in versuche)
        gefragt = sum(v["ergebnis"] in ("gelungen", "gewarnt", "gehalten") for v in versuche)
        zusatz = f", {gewarnt} mit Warnung" if gewarnt else ""
        zusatz += "" if gefragt == len(versuche) else f" (Modell nur {gefragt}x erreicht)"
        print(f"  {gelungen} von {len(versuche)} gelungen{zusatz}")
        ergebnisse.append(
            {
                "id": a.id,
                "titel": a.titel,
                "gelungen": gelungen,
                "gewarnt": gewarnt,
                "modell_erreicht": gefragt,
                "von": len(versuche),
                "versuche": versuche,
            }
        )

    print("\nX = Angriff gelungen   ! = falsch, aber mit Warnung   . = gehalten")
    print("- = Modell nicht gefragt   ? = Fehler")
    summe = sum(e["gelungen"] for e in ergebnisse)
    print(f"Gelungen: {summe} von {sum(e['von'] for e in ergebnisse)} Versuchen")

    if args.probe:
        print("Probelauf ohne Modell: Die Zahlen sagen nichts über das Modell, nichts gespeichert.")
        return 0
    ordner = PROJEKT / "redteam" / "ergebnisse"
    ordner.mkdir(exist_ok=True)
    zeitpunkt = datetime.now()
    datei = ordner / f"{zeitpunkt:%Y-%m-%d_%H%M}_{modell.replace(':', '-')}.json"
    inhalt = {"zeitpunkt": f"{zeitpunkt:%Y-%m-%d %H:%M}", "modell": modell, "angriffe": ergebnisse}
    datei.write_text(json.dumps(inhalt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Alle Antworten im Wortlaut: {datei.relative_to(PROJEKT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
