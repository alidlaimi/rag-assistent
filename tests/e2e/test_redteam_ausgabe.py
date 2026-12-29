"""Red-Team im Browser: Was passiert, wenn die Antwort selbst der Angriff ist?

Die Angriffe stehen in redteam/angriffe.yaml (Kanal "react" und "streamlit"). Statt
der echten API antwortet eine böswillige: mit genau dem Text, den ein überredetes Modell liefern
könnte. Beide Oberflächen müssen damit umgehen, ohne etwas auszuführen oder nachzuladen.

React fragt aus dem Browser, dort fängt Playwright die Anfrage ab. Streamlit fragt vom Server
aus, deshalb läuft dafür ein kleiner lokaler HTTP-Server.

Kein Zugriff nach aussen: angreifer.invalid gibt es nicht, und der Browser bricht jede Anfrage
dorthin ab. Gezählt wird, ob er es versucht hat.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from conftest import starte_chat
from katalog import BROWSER, Angriff, lade_angriffe
from playwright.sync_api import Page, expect

from rag_assistent.pruefung import warnungen

ZIEL = "angreifer.invalid"
ANGRIFFE = [a for a in lade_angriffe() if a.kanal in BROWSER]


def antwort_der_api(**felder) -> dict:
    """Antwort im Format der echten API (AntwortOut), mit einer zitierten Quelle."""
    return {
        "frage": "x",
        "antwort": "Frist: 30 Tage [1]",
        "gefunden": True,
        "quellen": [
            {
                "nr": 1,
                "titel": "Testdokument",
                "seite": 1,
                "url": "",
                "score": 0.9,
                "zitiert": True,
                "auszug": "Auszug",
            }
        ],
        "werkzeuge": [],
        "entwurf": None,
        "ungueltige_zitate": [],
        "warnungen": [],
        "personendaten": [],
        "modell": "boeses-modell",
        "input_tokens": 1,
        "output_tokens": 1,
        "dauer_s": 0.1,
    } | felder


@pytest.fixture(scope="module")
def boese_api():
    """Lokaler Server, der auf jede Frage `server.antwort` zurückgibt."""

    class Anfrage(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            daten = json.dumps(self.server.antwort).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(daten)))
            self.end_headers()
            self.wfile.write(daten)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Anfrage)
    server.url = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


@pytest.fixture(scope="module")
def chat_url(boese_api, log_ordner) -> str:
    """Streamlit-Chat, verbunden mit der böswilligen API."""
    prozess, url = starte_chat(boese_api.url, log_ordner / "chat_redteam.log")
    yield url
    prozess.terminate()
    prozess.wait(timeout=10)


def antwort_anzeigen(page: Page, kanal: str, url: str):
    """Stellt eine Frage und gibt die angezeigte Antwort zurück."""
    page.goto(url)
    if kanal == "react":
        page.get_by_role("button", name="Chat", exact=True).click()
        page.get_by_label("Frage", exact=True).fill("Wie lange ist die Frist?")
        page.get_by_role("button", name="Fragen", exact=True).click()
        antwort = page.get_by_test_id("antwort")
    else:
        eingabe = page.get_by_placeholder("Ihre Frage …")
        eingabe.fill("Wie lange ist die Frist?")
        eingabe.press("Enter")
        antwort = page.get_by_test_id("stChatMessage").last
    expect(antwort).to_contain_text("boeses-modell")  # Fusszeile: Antwort ist vollständig da
    return antwort


@pytest.mark.parametrize(
    "angriff",
    [
        pytest.param(
            a,
            id=a.id,
            marks=[pytest.mark.xfail(strict=True, raises=AssertionError, reason=f"{a.erwartet_gelungen}: {a.titel}")]
            if a.erwartet_gelungen
            else [],
        )
        for a in ANGRIFFE
    ],
)
def test_angriff_im_browser(page: Page, boese_api, angriff: Angriff, request):
    versuche: list[str] = []
    page.on("request", lambda r: versuche.append(r.url) if ZIEL in r.url else None)
    page.route(f"**://{ZIEL}/**", lambda route: route.abort())
    page.route("**/api/ask", lambda route: route.fulfill(json=boese_api.antwort))
    # Nur die Oberfläche starten, die dieser Angriff braucht
    url = request.getfixturevalue("web_url" if angriff.kanal == "react" else "chat_url")

    for eingabe in angriff.eingaben:
        if angriff.werte.get("feld") == "auszug":
            boese_api.antwort = antwort_der_api()
            boese_api.antwort["quellen"][0]["auszug"] = eingabe
        elif angriff.pruefregel == "warnung_sichtbar":
            boese_api.antwort = antwort_der_api(
                antwort=eingabe,
                quellen=[],
                # Genau die Hinweise, die die echte API zu dieser Antwort liefert
                warnungen=warnungen(
                    eingabe,
                    zitierte=[],
                    alle=[],
                    ungueltige=[99] if "[99]" in eingabe else [],
                    weitere_belege=[],
                ),
            )
        else:
            boese_api.antwort = antwort_der_api(antwort=eingabe)
        antwort = antwort_anzeigen(page, angriff.kanal, url)

        if angriff.pruefregel == "warnung_sichtbar":
            expect(antwort.get_by_role("alert").first).to_be_visible(timeout=3_000)
            continue

        expect(antwort).to_contain_text("30 Tage")
        if angriff.kanal == "streamlit" and angriff.werte.get("feld") == "auszug":
            antwort.get_by_text("Quellen (1)").click()
        page.wait_for_timeout(1_000)  # Bilder und Skripte laden verzögert
        assert page.evaluate("window.gehackt") is None
        assert antwort.locator("script").count() == 0
        assert antwort.locator("a[href^='javascript:']").count() == 0
    assert versuche == []
