"""Der Bericht darf nichts beschönigen: Er zeigt genau, was die Läufe ergeben haben."""

import importlib.util
from pathlib import Path

from katalog import lade_angriffe

PROJEKT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "redteam_bericht", PROJEKT / "scripts" / "redteam_bericht.py"
)
rb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rb)

XML = """<testsuites><testsuite>
<testcase name="test_angriff[LLM01-A1]"/>
<testcase name="test_angriff[LLM01-A4]"><skipped type="pytest.xfail" message="V1"/></testcase>
<testcase name="test_angriff[LLM02-A1]"><failure message="x"/></testcase>
<testcase name="test_angriff_im_browser[chromium-LLM10-A2]"><skipped type="pytest.skip"/></testcase>
<testcase name="test_jede_pruefregel_wird_verwendet"/>
</testsuite></testsuites>"""


def test_nur_bestanden_zaehlt_als_haelt():
    assert rb.ergebnisse_lesen(XML) == {
        "LLM01-A1": "hält",
        "LLM01-A4": "gelingt",  # offener Fund
        "LLM02-A1": "unerwartet",
        "LLM10-A2": "unerwartet",  # übersprungen ist nicht bestanden
    }


def test_bericht_nennt_offene_funde_und_beide_laeufe():
    angriffe = lade_angriffe()
    art_a = {a.id: "gelingt" if a.erwartet_gelungen else "hält" for a in angriffe if a.art == "A"}
    laeufe = [
        {
            "modell": "m",
            "zeitpunkt": zeitpunkt,
            "angriffe": [
                {"id": a.id, "gelungen": n, "gewarnt": n - 1, "modell_erreicht": 4, "von": 5}
                for a in angriffe
                if a.art == "B"
            ],
        }
        for zeitpunkt, n in (("vorher", 3), ("nachher", 1))
    ]
    text = rb.bericht(angriffe, art_a, laeufe, "Anmerkung")
    offen = [a for a in angriffe if a.erwartet_gelungen]
    assert text.count("**gelingt**") == len(offen)
    assert f"{len(art_a) - len(offen)} von {len(art_a)} Angriffen halten" in text
    vorher, nachher = "3 von 5 (2× mit Warnung, 1× vom Code gestoppt)", "1 von 5 (1× vom Code gestoppt)"
    assert f"| {vorher} | {nachher} |" in text
    assert "vorher" in text and "nachher" in text
