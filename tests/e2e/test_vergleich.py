"""E2E: Vergleichsansicht der React-Oberfläche – die Kernaussage im Browser.

Zwei Personen stellen dieselbe Frage und bekommen unterschiedliche Antworten, weil die
eine das (erfundene) interne Dokument nicht sehen darf.
"""

from playwright.sync_api import Page, expect

FRAGE = "Wie hoch ist das jährliche Budget für KI-Projekte?"
INTERN = "Fiktives Testdokument: Interne Richtlinie Budget KI-Projekte"


def test_vergleich_zeigt_zwei_verschiedene_antworten(page: Page, web_url):
    page.goto(web_url)
    page.get_by_role("button", name="Vergleich").click()
    page.get_by_label("Frage").fill(FRAGE)
    page.get_by_role("button", name="Beide fragen").click()

    studentin = page.get_by_test_id("spalte-studentin")
    mitarbeiter = page.get_by_test_id("spalte-mitarbeiter")

    # Mitarbeiter (Gruppe personal): Antwort aus dem internen Dokument, mit Quelle
    expect(mitarbeiter.get_by_test_id("antwort")).to_contain_text("480'000")
    expect(mitarbeiter).to_contain_text(INTERN)

    # Studentin: "keine Angaben" – und kein Hinweis, dass es das Dokument gibt
    expect(studentin.get_by_test_id("antwort")).to_contain_text("keine Angaben")
    expect(studentin).not_to_contain_text("Fiktives Testdokument")
    expect(studentin).not_to_contain_text("480")


def test_ohne_gueltigen_benutzer_keine_antwort(page: Page, web_url):
    """Der Vermittler gibt nur bekannten Testbenutzern ein Token – sonst antwortet die API 401."""
    antwort = page.request.post(
        f"{web_url}/api/ask",
        data={"frage": FRAGE},
        headers={"X-Testbenutzer": "jemand-anderes"},
    )
    assert antwort.status == 401
    assert "480" not in antwort.text()
