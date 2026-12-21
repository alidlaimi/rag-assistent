"""Erzeugt neue Tokens für die Testbenutzer.

Aufruf:  python scripts/testbenutzer_tokens.py

Schreibt nur die Prüfsummen (SHA-256) in data/benutzer.yaml und gibt die Tokens einmal
aus. Diese Zeilen in die eigene .env kopieren – die Oberfläche liest sie von dort.
Alte Tokens werden dabei ungültig.
"""

import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rag_assistent.benutzer import STANDARD_DATEI, lade, token_hash  # noqa: E402


def main() -> int:
    text = STANDARD_DATEI.read_text(encoding="utf-8")
    zeilen = []
    for kennung in lade(STANDARD_DATEI):
        token = secrets.token_urlsafe(32)  # 256 Bit Zufall: nicht zu erraten
        # Nur die Zeile token_sha256 dieses Benutzers ersetzen; Kommentare bleiben erhalten
        muster = re.compile(rf"(^  {kennung}:\n(?:    .*\n)*?    token_sha256: ).*$", re.M)
        text, anzahl = muster.subn(rf"\g<1>{token_hash(token)}", text)
        if anzahl != 1:
            print(f"Abbruch: Eintrag für {kennung} nicht gefunden")
            return 1
        zeilen.append(f"TOKEN_{kennung.upper()}={token}")
    STANDARD_DATEI.write_text(text, encoding="utf-8", newline="\n")

    print("Prüfsummen in data/benutzer.yaml gespeichert.\n")
    print("Diese Zeilen in deine .env kopieren (bestehende TOKEN_-Zeilen ersetzen):\n")
    print("\n".join(zeilen))
    print("\nDie Tokens werden nicht gespeichert. Fenster danach schliessen.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
