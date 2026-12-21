"""Gemeinsame Test-Einstellungen.

Tests dürfen nie in die echte Datenbank schreiben: Sonst landen Testanfragen im
Monitoring-Protokoll und verfälschen Kosten und Fehlerquote. Die Verbindung des
Protokolls wird deshalb in jedem Test durch eine ersetzt, die sofort fehlschlägt –
protokoll.schreibe() fängt das ab, wie im Betrieb bei einem Datenbankausfall.
"""

import importlib.util
import secrets

import pytest
import yaml

from rag_assistent import api, protokoll
from rag_assistent.benutzer import token_hash

# E2E-Tests brauchen Playwright (pip install -e ".[e2e]"). Ohne Playwright wird der Ordner
# gar nicht eingesammelt – sonst bricht schon das Laden von tests/e2e/conftest.py ab,
# auch wenn die E2E-Tests per Marker abgewählt sind. So laufen Unit-Tests mit nur ".[dev]".
if importlib.util.find_spec("playwright") is None:
    collect_ignore = ["e2e"]


def _keine_datenbank():
    raise ConnectionError("In Tests ist keine Datenbank erlaubt")


@pytest.fixture(autouse=True)
def keine_echte_datenbank(monkeypatch):
    monkeypatch.setattr(protokoll, "get_connection", _keine_datenbank)


@pytest.fixture(autouse=True)
def kein_testmodus(monkeypatch):
    """Unit-Tests laufen ohne Testmodus, auch wenn LLM_MODUS in der Umgebung gesetzt ist."""
    monkeypatch.delenv("LLM_MODUS", raising=False)
    monkeypatch.delenv("LLM_ANBIETER", raising=False)


@pytest.fixture(autouse=True)
def frisches_rate_limit():
    """Jeder Test startet ohne frühere Anfragen im Rate-Limit."""
    api._anfragen_pro_absender.clear()


# Gruppen der Testbenutzer – dieselben wie in data/benutzer.yaml
TESTBENUTZER = {
    "studentin": ["alle", "studierende"],
    "mitarbeiter": ["alle", "personal", "informatik"],
}


@pytest.fixture
def testbenutzer(tmp_path, monkeypatch) -> dict[str, str]:
    """Testbenutzer mit Tokens, die erst zur Laufzeit entstehen – kein Token steht im Code.

    Gibt {kennung: token} zurück. Die API liest die Benutzer aus einer temporären Datei.
    """
    tokens = {kennung: secrets.token_urlsafe(16) for kennung in TESTBENUTZER}
    daten = {
        "benutzer": {
            kennung: {
                "name": kennung.capitalize(),
                "gruppen": gruppen,
                "token_sha256": token_hash(tokens[kennung]),
            }
            for kennung, gruppen in TESTBENUTZER.items()
        }
    }
    datei = tmp_path / "benutzer.yaml"
    datei.write_text(yaml.safe_dump(daten), encoding="utf-8")
    monkeypatch.setenv("BENUTZER_DATEI", str(datei))
    return tokens


def kopfzeile(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
