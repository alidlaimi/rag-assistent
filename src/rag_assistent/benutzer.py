"""Testbenutzer und Anmeldung per Token – bewusst einfach, kein echtes SSO.

Jede Anfrage schickt ein Token im Header `Authorization: Bearer <token>`. Der Server sucht
den passenden Benutzer in data/benutzer.yaml und nimmt dessen Gruppen. Die Gruppen kommen
damit immer vom Server, nie aus der Anfrage.

In der Datei steht pro Benutzer nur die SHA-256-Prüfsumme des Tokens, nicht das Token
selbst. Wer das Repository liest, kann sich damit nicht anmelden. Die Tokens erzeugt
scripts/testbenutzer_tokens.py; sie gehören in die eigene .env.

Im echten Betrieb ersetzt eine Anmeldung über Entra ID (OIDC) diese Datei, und die Gruppen
kommen aus dem Verzeichnis. Der Rest der Anwendung bleibt gleich: Sie braucht nur
"wer ist das, welche Gruppen hat er".
"""

import hashlib
import hmac
import os
from dataclasses import dataclass
from pathlib import Path

import yaml

STANDARD_DATEI = Path(__file__).resolve().parents[2] / "data" / "benutzer.yaml"


@dataclass(frozen=True)
class Benutzer:
    kennung: str
    name: str
    gruppen: tuple[str, ...]


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def benutzer_datei() -> Path:
    """Über BENUTZER_DATEI austauschbar – Tests legen eigene Benutzer mit eigenen Tokens an."""
    return Path(os.getenv("BENUTZER_DATEI", str(STANDARD_DATEI)))


def lade(pfad: Path | None = None) -> dict:
    return yaml.safe_load((pfad or benutzer_datei()).read_text(encoding="utf-8"))["benutzer"]


def anmelden(token: str | None) -> Benutzer | None:
    """Benutzer zum Token oder None. Wird bei jeder Anfrage neu gelesen (kleine Datei)."""
    if not token:
        return None
    pruefsumme = token_hash(token)
    gefunden = None
    for kennung, eintrag in lade().items():
        gespeichert = eintrag.get("token_sha256") or ""
        # compare_digest: gleich lange Laufzeit, verrät nicht, wie viele Zeichen stimmen
        if gespeichert and hmac.compare_digest(gespeichert, pruefsumme):
            gefunden = Benutzer(kennung, eintrag["name"], tuple(eintrag["gruppen"]))
    return gefunden
