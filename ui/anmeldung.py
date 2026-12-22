"""Anmeldung als Testbenutzer – gemeinsam für Chat und Monitoring.

Die Tokens stehen in der eigenen .env (TOKEN_STUDENTIN=..., TOKEN_MITARBEITER=...),
erzeugt mit scripts/testbenutzer_tokens.py. Die Oberfläche schickt das Token bei jeder
Anfrage mit; welche Gruppen dazu gehören, entscheidet allein die API.
"""

import os

import streamlit as st
from dotenv import load_dotenv

load_dotenv()  # liest .env, überschreibt aber keine gesetzten Variablen

BENUTZER = {"studentin": "Studentin", "mitarbeiter": "Mitarbeiter"}


def verfuegbare_tokens() -> dict[str, str]:
    """Kennung -> Token, für alle Testbenutzer mit gesetztem TOKEN_<KENNUNG>."""
    return {
        kennung: token
        for kennung in BENUTZER
        if (token := os.getenv(f"TOKEN_{kennung.upper()}", "").strip())
    }


def anmelden() -> str:
    """Auswahl in der Seitenleiste; gibt das Token des gewählten Testbenutzers zurück."""
    tokens = verfuegbare_tokens()
    if not tokens:
        st.error(
            "Keine Testbenutzer eingerichtet. Einmalig `python scripts/testbenutzer_tokens.py` "
            "ausführen und die ausgegebenen TOKEN_-Zeilen in die Datei .env kopieren."
        )
        st.stop()
    with st.sidebar:
        kennung = st.selectbox(
            "Angemeldet als",
            options=list(tokens),
            format_func=lambda k: BENUTZER[k],
            key="benutzer",
        )
    # Benutzer gewechselt: Verlauf leeren, sonst stünden Antworten der anderen Person da
    if st.session_state.get("benutzer_vorher") != kennung:
        st.session_state.benutzer_vorher = kennung
        st.session_state.verlauf = []
    return tokens[kennung]


def kopfzeile(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
