"""Tests für das lokale Sprachmodell (LLM_ANBIETER=lokal) – ohne Ollama, ohne Netzwerk.

Kernaussage: Im Modus "lokal" wird kein Anthropic-Client erzeugt, und keine Verbindung
verlässt den Rechner. Die Antworten von Ollama werden hier nachgebaut.
"""

import socket
from types import SimpleNamespace

import anthropic
import pytest

from rag_assistent import agent, llm, ollama_llm
from rag_assistent.config import get_settings, kosten_usd, llm_anbieter
from rag_assistent.rag import KEINE_ANTWORT
from rag_assistent.retrieval import Hit

# Gruppen für Tests der Logik: nur öffentliche Dokumente (Berechtigungen: test_berechtigungen.py)
ALLE = ["alle"]



@pytest.fixture
def lokal(monkeypatch):
    monkeypatch.setenv("LLM_ANBIETER", "lokal")


@pytest.fixture
def kein_netzwerk(monkeypatch):
    """Jeder Verbindungsversuch schlägt fehl – wie pytest-socket, aber ohne Zusatzpaket."""

    def verboten(*args, **kwargs):
        raise ConnectionRefusedError("Netzwerk ist in diesem Test blockiert")

    monkeypatch.setattr(socket.socket, "connect", verboten)
    monkeypatch.setattr(socket.socket, "connect_ex", verboten)


@pytest.fixture
def kein_anthropic(monkeypatch):
    """Der Anthropic-Client darf nicht einmal erzeugt werden."""

    def verboten(*args, **kwargs):
        raise AssertionError("Anthropic-Client im Modus 'lokal' erzeugt")

    monkeypatch.setattr(anthropic, "Anthropic", verboten)
    monkeypatch.setattr(llm.anthropic, "Anthropic", verboten)


class FalschesOllama:
    """Ersetzt requests.post: merkt sich die Anfragen und liefert vorbereitete Antworten."""

    def __init__(self, *antworten: dict):
        self.antworten = list(antworten)
        self.anfragen: list[dict] = []

    def __call__(self, url, json=None, timeout=None):
        assert url.startswith("http://127.0.0.1:11434"), f"Unerwartete Adresse: {url}"
        self.anfragen.append(json)
        daten = self.antworten.pop(0)
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: daten)


def text(t: str) -> dict:
    return {"model": "qwen3:8b", "message": {"role": "assistant", "content": t},
            "done_reason": "stop", "prompt_eval_count": 1200, "eval_count": 40}


def werkzeug(name: str, argumente) -> dict:
    return {"model": "qwen3:8b", "done_reason": "stop",
            "message": {"role": "assistant", "content": "",
                        "tool_calls": [{"function": {"name": name, "arguments": argumente}}]}}


# --- Umschalten ---------------------------------------------------------------------

def test_standard_ist_claude():
    assert llm_anbieter() == "claude"


def test_alter_testmodus_gilt_weiter(monkeypatch):
    monkeypatch.setenv("LLM_ANBIETER", "lokal")
    monkeypatch.setenv("LLM_MODUS", "stub")
    assert llm_anbieter() == "stub"


def test_unbekannter_anbieter_bricht_ab(monkeypatch):
    """Ein Tippfehler darf nicht stillschweigend zu Claude führen."""
    monkeypatch.setenv("LLM_ANBIETER", "lokla")
    with pytest.raises(ValueError, match="lokla"):
        llm_anbieter()


def test_modellname_folgt_dem_anbieter(lokal):
    assert get_settings().modell() == "qwen3:8b"


def test_lokales_modell_kostet_nichts():
    assert kosten_usd("qwen3:8b", 100_000, 10_000) == 0.0


# --- Kernaussage: nichts verlässt den Rechner ---------------------------------------

def test_lokal_erzeugt_keinen_anthropic_client(lokal, kein_netzwerk, kein_anthropic, monkeypatch):
    ollama = FalschesOllama(text("Antwort [1]"))
    monkeypatch.setattr(ollama_llm.requests, "post", ollama)
    antwort = llm.create("System", [{"role": "user", "content": "Frage"}])
    assert llm.text_of(antwort) == "Antwort [1]"
    assert len(ollama.anfragen) == 1


def test_lokal_ohne_ollama_gibt_klare_meldung(lokal, kein_netzwerk, kein_anthropic):
    """Ohne Ollama und ohne Netzwerk: verständlicher Fehler, kein Ausweichen auf Claude."""
    with pytest.raises(RuntimeError, match="Lokales Modell nicht erreichbar"):
        llm.create("System", [{"role": "user", "content": "Frage"}])


def test_agent_laeuft_lokal_mit_werkzeug(lokal, kein_netzwerk, kein_anthropic, monkeypatch):
    """Ganzer Agentenlauf im Modus 'lokal': Werkzeugaufruf, Ergebnis, Antwort mit Quelle."""
    treffer = Hit(1, "zh-vrg", "VRG", "https://x", 3, "Die Rekursfrist beträgt 30 Tage.", 0.9)
    monkeypatch.setattr(agent, "search", lambda frage, **kw: [treffer])
    ollama = FalschesOllama(
        werkzeug("frist_berechnen", {"datum": "2026-03-04", "dauer": 30, "einheit": "tage"}),
        text("Die Rekursfrist beträgt 30 Tage [1]."),
    )
    monkeypatch.setattr(ollama_llm.requests, "post", ollama)

    a = agent.run("Entscheid am 4. März 2026 erhalten – bis wann Rekurs?", gruppen=ALLE)

    assert a.antwort == "Die Rekursfrist beträgt 30 Tage [1]."
    assert a.modell == "qwen3:8b"
    assert [w.name for w in a.werkzeuge] == ["frist_berechnen"]
    assert a.quellen and a.quellen[0].source_id == "zh-vrg"
    # Das Werkzeug-Ergebnis geht als Rolle "tool" an das Modell zurück
    rueckmeldung = ollama.anfragen[1]["messages"][-1]
    assert rueckmeldung["role"] == "tool"
    assert rueckmeldung["tool_name"] == "frist_berechnen"
    assert "FRISTENDE" in rueckmeldung["content"]


# --- Übersetzung Anthropic <-> Ollama -----------------------------------------------

def test_anfrage_setzt_kontext_und_schaltet_denkmodus_aus(lokal, monkeypatch):
    ollama = FalschesOllama(text("ok"))
    monkeypatch.setattr(ollama_llm.requests, "post", ollama)
    llm.create("System", [{"role": "user", "content": "Frage"}], tools=agent.TOOLS)
    anfrage = ollama.anfragen[0]
    assert anfrage["think"] is False
    assert anfrage["options"]["num_ctx"] == 8192
    assert anfrage["messages"][0] == {"role": "system", "content": "System"}
    namen = [t["function"]["name"] for t in anfrage["tools"]]
    assert namen == ["dokumente_durchsuchen", "frist_berechnen", "gesuch_entwerfen"]


def test_tool_choice_none_schickt_keine_werkzeuge(lokal, monkeypatch):
    """Letzter Schritt der Agent-Schleife: Das Modell muss antworten, nicht suchen."""
    ollama = FalschesOllama(text("ok"))
    monkeypatch.setattr(ollama_llm.requests, "post", ollama)
    llm.create("S", [{"role": "user", "content": "F"}], tools=agent.TOOLS,
               tool_choice={"type": "none"})
    assert "tools" not in ollama.anfragen[0]


def test_werkzeugaufruf_wird_zu_tool_use():
    a = ollama_llm.antwort_von_ollama(werkzeug("dokumente_durchsuchen", {"suchbegriff": "Urlaub"}), "m")
    assert a.stop_reason == "tool_use"
    block = a.content[0]
    assert (block.type, block.name, block.input) == ("tool_use", "dokumente_durchsuchen", {"suchbegriff": "Urlaub"})


def test_argumente_als_json_text_werden_gelesen():
    a = ollama_llm.antwort_von_ollama(werkzeug("dokumente_durchsuchen", '{"suchbegriff": "Frist"}'), "m")
    assert a.content[0].input == {"suchbegriff": "Frist"}


def test_ungueltige_argumente_fuehren_nicht_zum_absturz():
    """Kaputtes JSON -> leere Eingabe; die Agent-Schleife meldet den Fehler dem Modell zurück."""
    a = ollama_llm.antwort_von_ollama(werkzeug("frist_berechnen", "{kein json"), "m")
    assert a.content[0].input == {}


def test_ungueltiger_werkzeugaufruf_im_agent_wird_zurueckgemeldet(lokal, monkeypatch):
    monkeypatch.setattr(agent, "search", lambda frage, **kw: [
        Hit(1, "d", "D", "https://x", 1, "Text", 0.9)])
    ollama = FalschesOllama(werkzeug("gibt_es_nicht", {}), text("Keine Angabe [1]."))
    monkeypatch.setattr(ollama_llm.requests, "post", ollama)
    a = agent.run("Frage zu Text", gruppen=ALLE)
    assert a.werkzeuge[0].fehler is True
    assert "Unbekanntes Werkzeug" in ollama.anfragen[1]["messages"][-1]["content"]
    assert a.antwort == "Keine Angabe [1]."


def test_leere_antwort_wird_zu_keine_angaben():
    a = ollama_llm.antwort_von_ollama({"message": {"content": "  "}}, "m")
    assert llm.text_of(a) == KEINE_ANTWORT
    assert a.stop_reason == "end_turn"


def test_denkblock_wird_entfernt():
    a = ollama_llm.antwort_von_ollama(text("<think>intern</think>Antwort [1]"), "m")
    assert llm.text_of(a) == "Antwort [1]"


def test_schweizer_rechtschreibung():
    a = ollama_llm.antwort_von_ollama(text("Gemäß RO § 33 ist das maßgebend [1]."), "m")
    assert llm.text_of(a) == "Gemäss RO § 33 ist das massgebend [1]."


def test_abgeschnittene_antwort_wird_erkannt():
    daten = text("Halber Satz")
    daten["done_reason"] = "length"
    assert ollama_llm.antwort_von_ollama(daten, "m").stop_reason == "max_tokens"


def test_tokens_werden_uebernommen():
    a = ollama_llm.antwort_von_ollama(text("x"), "m")
    assert (a.usage.input_tokens, a.usage.output_tokens) == (1200, 40)
