"""Prüft die Quellenliste auf Vollständigkeit und Konsistenz."""

from rag_assistent.sources import load_sources


def test_quellenliste_hat_10_bis_20_dokumente():
    assert 10 <= len(load_sources()) <= 20


def test_ids_und_dateinamen_sind_eindeutig():
    sources = load_sources()
    assert len({s.id for s in sources}) == len(sources)
    assert len({s.dateiname for s in sources}) == len(sources)


def test_alle_quellen_vollstaendig():
    for s in load_sources():
        assert s.titel and s.herausgeber and s.stand, s.id
        assert s.gruppen_liste, s.id
        if "alle" in s.gruppen_liste:  # öffentlich: echtes PDF mit Quelle im Netz
            assert s.url.startswith("https://"), s.id
            assert s.dateiname.endswith(".pdf"), s.id


def test_eingeschraenkte_dokumente_sind_erfunden_und_gekennzeichnet():
    """Regel: Keine echten internen Dokumente. Was nicht öffentlich ist, ist erfunden,
    trägt das im Titel und liegt als lesbarer Text im Repository (data/intern/)."""
    intern = [s for s in load_sources() if "alle" not in s.gruppen_liste]
    assert intern, "Für die Berechtigungstests braucht es eingeschränkte Testdokumente"
    for s in intern:
        assert s.titel.startswith("Fiktives Testdokument"), s.id
        assert s.dateiname.startswith("intern/"), s.id
        assert s.pfad.exists(), s.id
        assert s.url == "", s.id  # kein Link auf eine echte Ablage
        assert "frei erfunden" in s.pfad.read_text(encoding="utf-8"), s.id
