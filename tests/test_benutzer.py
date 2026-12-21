"""Tests der Anmeldung per Token (ohne Datenbank)."""

import re

from rag_assistent.benutzer import STANDARD_DATEI, anmelden, lade


def test_anmeldung_mit_gueltigem_token(testbenutzer):
    b = anmelden(testbenutzer["mitarbeiter"])
    assert b.kennung == "mitarbeiter"
    assert b.gruppen == ("alle", "personal", "informatik")


def test_ungueltige_tokens_werden_abgelehnt(testbenutzer):
    assert anmelden(None) is None
    assert anmelden("") is None
    assert anmelden("falsch") is None
    # Die Prüfsumme selbst ist kein Token: wer sie aus dem Repository kopiert, kommt nicht rein
    from rag_assistent.benutzer import token_hash

    assert anmelden(token_hash(testbenutzer["studentin"])) is None


def test_im_repository_stehen_nur_pruefsummen():
    """Grundlage der Ausnahme in .gitleaks.toml: In data/benutzer.yaml steht pro Benutzer
    nur leer oder eine SHA-256-Prüfsumme (64 Hex-Zeichen) – nie ein Token."""
    for kennung, eintrag in lade(STANDARD_DATEI).items():
        wert = eintrag.get("token_sha256")
        assert wert is None or re.fullmatch(r"[0-9a-f]{64}", wert), kennung
        assert set(eintrag) == {"name", "gruppen", "token_sha256"}, kennung
