"""Tests der Suchfunktion ohne Datenbank: Die Verbindung wird durch eine Attrappe ersetzt,
die nur mitschreibt, welche SQL-Parameter übergeben werden."""

from rag_assistent import retrieval


class FakeConnection:
    def __init__(self):
        self.params = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params):
        self.params = params
        return self

    def fetchall(self):
        return []


def _fake_db(monkeypatch) -> FakeConnection:
    conn = FakeConnection()
    monkeypatch.setattr(retrieval, "get_connection", lambda: conn)
    monkeypatch.setattr(retrieval, "register_vector", lambda c: None)
    monkeypatch.setattr(retrieval, "embed_query", lambda frage: [0.0])
    return conn


def test_filter_wird_als_sql_parameter_uebergeben(monkeypatch):
    conn = _fake_db(monkeypatch)
    retrieval.search("Fristen", gruppen=["alle"], quellen=["zh-vrg"])
    assert conn.params["quellen"] == ["zh-vrg"]
    # Parameter statt String-Verkettung: die ID steht nicht im SQL-Text selbst
    assert "zh-vrg" not in retrieval.HYBRID_SQL
    assert "%(quellen)s" in retrieval.HYBRID_SQL


def test_ohne_filter_wird_none_uebergeben(monkeypatch):
    conn = _fake_db(monkeypatch)
    retrieval.search("Fristen", gruppen=["alle"])
    assert conn.params["quellen"] is None  # NULL im SQL = alle Dokumente


# --- Berechtigungen (ADR 001/002) ----------------------------------------------------

import pytest  # noqa: E402


def test_suche_ohne_gruppen_ist_ein_fehler(monkeypatch):
    """Ohne Gruppen gibt es kein "alles sehen" – der Aufruf bricht ab."""
    _fake_db(monkeypatch)
    with pytest.raises(TypeError):
        retrieval.search("Fristen")  # Gruppen vergessen
    with pytest.raises(ValueError):
        retrieval.search("Fristen", gruppen=[])


def test_gruppen_werden_als_sql_parameter_uebergeben(monkeypatch):
    conn = _fake_db(monkeypatch)
    retrieval.search("Budget", gruppen=["alle", "studierende"])
    assert conn.params["gruppen"] == ["alle", "studierende"]
    assert "studierende" not in retrieval.HYBRID_SQL  # Parameter, keine String-Verkettung


def test_filter_steht_vor_dem_ranking():
    """ADR 002: Der Gruppenfilter wirkt, bevor Vektor- und Volltextsuche ranken."""
    sql = retrieval.HYBRID_SQL
    filter_pos = sql.index("c.gruppen && %(gruppen)s")
    assert filter_pos < sql.index("vektor AS (")
    assert filter_pos < sql.index("volltext AS (")
    assert filter_pos < sql.index("fusion AS (")
    # Beide Suchen arbeiten nur auf erlaubten Abschnitten
    assert sql.count("c.id IN (SELECT id FROM erlaubt)") == 2
