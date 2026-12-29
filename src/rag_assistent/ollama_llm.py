"""Lokales Sprachmodell über Ollama (LLM_ANBIETER=lokal) – kein Text verlässt den Rechner.

Warum ein Übersetzer? Die Agent-Schleife (agent.py) arbeitet mit dem Format der
Anthropic-API: Antwortblöcke vom Typ "text" und "tool_use", ein stop_reason und
Token-Zahlen. Ollama spricht ein anderes Format (OpenAI-ähnlich: "tool_calls",
Rolle "tool" für Werkzeug-Ergebnisse). Dieses Modul übersetzt in beide Richtungen.
So bleibt alles davor (Personendaten-Filter, Suche) und danach (Werkzeuge,
Zitatprüfung, Protokoll) unverändert – genau wie beim Testmodell stub_llm.py.

Fallbacks statt Absturz:
- Ungültige Werkzeug-Argumente (kein JSON) -> leere Eingabe; die Agent-Schleife meldet
  den Fehler dem Modell zurück, damit es korrigieren kann.
- Leere Antwort -> "keine Angaben" statt eines leeren Textes, der wie eine Antwort aussähe.
- "ß" -> "ss": Das lokale Modell schreibt deutsches Hochdeutsch («Gemäß»), die Dokumente
  und Antworten sind schweizerisch. Eine feste Ersetzung ist verlässlicher als eine Bitte
  im Prompt, an die sich ein kleines Modell nicht immer hält.
- Ollama nicht erreichbar -> verständliche Fehlermeldung; die API antwortet mit 502.
"""

import json
import re
from types import SimpleNamespace

import requests

from rag_assistent.config import (
    OLLAMA_KONTEXT,
    OLLAMA_MODELL_ID,
    OLLAMA_TIMEOUT_S,
    get_settings,
)

DENKBLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)


def _feld(block, name: str, standard=None):
    """Liest ein Feld aus einem Antwortblock – egal ob Objekt (Antwort) oder dict (Anfrage)."""
    if isinstance(block, dict):
        return block.get(name, standard)
    return getattr(block, name, standard)


def werkzeuge_fuer_ollama(tools: list) -> list:
    """Werkzeugbeschreibung Anthropic -> Ollama ("input_schema" heisst dort "parameters")."""
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["input_schema"],
            },
        }
        for t in tools
    ]


def nachrichten_fuer_ollama(system: str, messages: list) -> list:
    """Gesprächsverlauf Anthropic -> Ollama.

    Anthropic: Werkzeugaufrufe sind Blöcke in der Assistenten-Nachricht, Ergebnisse
    kommen als "tool_result"-Blöcke in einer User-Nachricht.
    Ollama: Werkzeugaufrufe stehen in "tool_calls", jedes Ergebnis ist eine eigene
    Nachricht mit der Rolle "tool" und dem Namen des Werkzeugs.
    """
    ergebnis = [{"role": "system", "content": system}]
    namen: dict[str, str] = {}  # tool_use_id -> Werkzeugname
    for m in messages:
        inhalt = m["content"]
        if isinstance(inhalt, str):
            ergebnis.append({"role": m["role"], "content": inhalt})
            continue
        if m["role"] == "assistant":
            texte, aufrufe = [], []
            for block in inhalt:
                if _feld(block, "type") == "text":
                    texte.append(_feld(block, "text", ""))
                elif _feld(block, "type") == "tool_use":
                    namen[_feld(block, "id")] = _feld(block, "name")
                    aufrufe.append(
                        {
                            "function": {
                                "name": _feld(block, "name"),
                                "arguments": dict(_feld(block, "input", {})),
                            }
                        }
                    )
            nachricht = {"role": "assistant", "content": "".join(texte)}
            if aufrufe:
                nachricht["tool_calls"] = aufrufe
            ergebnis.append(nachricht)
            continue
        for block in inhalt:  # User-Nachricht mit Blöcken
            if _feld(block, "type") == "tool_result":
                ergebnis.append(
                    {
                        "role": "tool",
                        "tool_name": namen.get(_feld(block, "tool_use_id"), ""),
                        "content": str(_feld(block, "content", "")),
                    }
                )
            elif _feld(block, "type") == "text":
                ergebnis.append({"role": "user", "content": _feld(block, "text", "")})
    return ergebnis


def _argumente(roh) -> dict:
    """Werkzeug-Argumente als dict; ungültiges JSON -> {} (Agent meldet den Fehler zurück)."""
    if isinstance(roh, dict):
        return roh
    try:
        wert = json.loads(roh)
    except (TypeError, ValueError):
        return {}
    return wert if isinstance(wert, dict) else {}


def antwort_von_ollama(daten: dict, modell: str):
    """Ollama-Antwort -> Antwort im Format der Anthropic-API (wie stub_llm.py)."""
    from rag_assistent.rag import KEINE_ANTWORT  # spät, wie in stub_llm.py

    nachricht = daten.get("message") or {}
    text = DENKBLOCK.sub("", nachricht.get("content") or "").strip()
    text = text.replace("ß", "ss").replace("ẞ", "SS")  # Schweizer Rechtschreibung
    bloecke = []
    if text:
        bloecke.append(SimpleNamespace(type="text", text=text))
    for nr, aufruf in enumerate(nachricht.get("tool_calls") or [], start=1):
        funktion = aufruf.get("function") or {}
        bloecke.append(
            SimpleNamespace(
                type="tool_use",
                id=f"lokal-{nr}",
                name=funktion.get("name", ""),
                input=_argumente(funktion.get("arguments")),
            )
        )

    if any(b.type == "tool_use" for b in bloecke):
        stop = "tool_use"
    elif daten.get("done_reason") == "length":
        stop = "max_tokens"
    else:
        stop = "end_turn"
    if not bloecke:
        bloecke.append(SimpleNamespace(type="text", text=KEINE_ANTWORT))

    return SimpleNamespace(
        content=bloecke,
        stop_reason=stop,
        model=daten.get("model") or modell,
        usage=SimpleNamespace(
            input_tokens=int(daten.get("prompt_eval_count") or 0),
            output_tokens=int(daten.get("eval_count") or 0),
        ),
    )


def modell_abweichung() -> str | None:
    """Liegt unter dem Modellnamen noch das erprobte Modell? None = ja, sonst eine Meldung."""
    settings = get_settings()
    erprobt = OLLAMA_MODELL_ID.get(settings.ollama_model)
    if erprobt is None:
        return f"Modell {settings.ollama_model} ist nicht erprobt (config.OLLAMA_MODELL_ID)"
    try:
        r = requests.get(f"{settings.ollama_url}/api/tags", timeout=5)
        r.raise_for_status()
        kennungen = {m["name"]: m["digest"].removeprefix("sha256:") for m in r.json()["models"]}
    except (requests.RequestException, KeyError, ValueError) as exc:
        return f"Modellkennung nicht prüfbar: {type(exc).__name__}"
    gefunden = kennungen.get(settings.ollama_model, "nicht geladen")
    if gefunden.startswith(erprobt):
        return None
    return f"Modell {settings.ollama_model}: erprobt ist {erprobt}, gefunden {gefunden[:12]}"


def create(system: str, messages: list, tools=None, tool_choice=None, max_tokens=2048):
    """Gleiche Signatur wie llm.create – fragt das lokale Modell über die Ollama-API."""
    settings = get_settings()
    anfrage = {
        "model": settings.ollama_model,
        "messages": nachrichten_fuer_ollama(system, messages),
        "stream": False,
        "think": False,  # Denkmodus von Qwen3 aus: halbiert die Antwortzeit
        "options": {
            "num_ctx": OLLAMA_KONTEXT,
            "num_predict": max_tokens,
            "temperature": 0,  # gleiche Frage, gleiche Antwort: macht Messungen vergleichbar
        },
    }
    # tool_choice "none" (letzter Schritt der Agent-Schleife): Ollama kennt das nicht,
    # also schicken wir die Werkzeuge gar nicht mit – dann muss das Modell antworten.
    if tools and (tool_choice or {}).get("type") != "none":
        anfrage["tools"] = werkzeuge_fuer_ollama(tools)
    try:
        r = requests.post(
            f"{settings.ollama_url}/api/chat", json=anfrage, timeout=OLLAMA_TIMEOUT_S
        )
        r.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(
            f"Lokales Modell nicht erreichbar ({settings.ollama_url}): {exc}. "
            "Läuft Ollama? -> docker compose up -d ollama"
        ) from exc
    return antwort_von_ollama(r.json(), settings.ollama_model)
