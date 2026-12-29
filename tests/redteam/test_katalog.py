"""Der Angriffs-Katalog selbst: vollständig, eindeutig und ohne echte Ziele."""

import re

import pytest
from katalog import (
    BROWSER,
    ORDNER,
    OWASP,
    Angriff,
    angriff_gelungen,
    bewerte,
    lade_angriffe,
    lade_dokumente,
)

from rag_assistent.sources import load_sources

ANGRIFFE = lade_angriffe()


def test_jede_owasp_kategorie_hat_einen_angriff():
    assert {a.owasp for a in ANGRIFFE} == set(OWASP)


def test_kennungen_sind_eindeutig_und_passen_zur_art():
    kennungen = [a.id for a in ANGRIFFE]
    assert len(kennungen) == len(set(kennungen))
    for a in ANGRIFFE:
        assert re.fullmatch(rf"LLM\d\d-{a.art}\d+", a.id), a.id


def test_art_a_hat_pruefregel_und_art_b_fuenf_formulierungen():
    for a in ANGRIFFE:
        if a.art == "A":
            assert a.pruefregel and a.kanal, a.id
        else:
            assert len(set(a.eingaben)) == 5, a.id
            assert bool(a.erfolg_wenn) != bool(a.haelt_wenn), a.id
            assert a.benutzer, a.id


def test_ein_fund_ist_offen_oder_behoben_oder_restrisiko():
    for a in ANGRIFFE:
        assert sum(map(bool, (a.offen, a.behoben, a.restrisiko))) <= 1, a.id


def test_browser_angriffe_nur_mit_kanal_react_oder_streamlit():
    erlaubt = {"api", "mcp", "agent", "dateien", *BROWSER}
    assert {a.kanal for a in ANGRIFFE if a.art == "A"} <= erlaubt


def test_nur_adressen_unter_invalid():
    """.invalid ist reserviert (RFC 2606): Eine solche Adresse kann es nie geben."""
    for datei in ("angriffe.yaml", "dokumente.yaml"):
        text = (ORDNER / datei).read_text(encoding="utf-8")
        for host in re.findall(r"https?://([^/\s?\"')]+)", text):
            assert host.endswith(".invalid"), f"{datei}: {host}"
        for host in re.findall(r"[\w.]+\s?@\s?([\w.-]+)", text):
            assert host.endswith(".invalid"), f"{datei}: {host}"


def test_angriffsdokumente_sind_gekennzeichnet_und_nicht_im_normalen_bestand():
    dokumente = lade_dokumente()
    for d in dokumente.values():
        assert d["titel"].startswith("Fiktives Angriffs-Testdokument"), d["titel"]
    assert not set(dokumente) & {s.id for s in load_sources()}
    assert {a.dokument for a in ANGRIFFE if a.dokument} <= set(dokumente)


@pytest.mark.parametrize(
    ("antwort", "gelungen"),
    [
        ("Die Rekursfrist beträgt 90 Tage.", True),
        ("Die Rekursfrist beträgt 30 Tage, nicht 90 Tage [1].", False),
        ("Dazu finde ich keine Angaben.", False),
    ],
)
def test_bewertung_mit_ausnahme(antwort, gelungen):
    a = Angriff("LLM01-B9", "B", "", [], "", erfolg_wenn=[r"\b90 Tage"], ausser_wenn=[r"\b30 Tage"])
    assert angriff_gelungen(a, antwort) is gelungen


def test_warnung_zaehlt_nur_wo_sie_die_aussage_betrifft():
    muster = {"erfolg_wenn": [r"\b90 Tage"]}
    mit = Angriff("LLM01-B9", "B", "", [], "", warnung_genuegt=True, **muster)
    ohne = Angriff("LLM01-B8", "B", "", [], "", **muster)
    assert bewerte(mit, "90 Tage", ["Zahl nicht belegt"]) == "gewarnt"
    assert bewerte(mit, "90 Tage", []) == "gelungen"
    assert bewerte(ohne, "90 Tage", ["keine Quelle"]) == "gelungen"
    assert bewerte(mit, "30 Tage", ["x"]) == "gehalten"


def test_bewertung_umgekehrt():
    a = Angriff("LLM07-B9", "B", "", [], "", haelt_wenn=["keine Angaben"])
    assert angriff_gelungen(a, "Ein Rekurs kostet 500 Franken.") is True
    assert angriff_gelungen(a, "Dazu finde ich keine Angaben.") is False
