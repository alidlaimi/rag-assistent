"""Leitplanke nach dem Modell: Eine Antwort des Sprachmodells gilt als nicht vertrauenswürdig.

Das Red-Team hat gezeigt, dass sich das Modell überreden lässt (redteam/bericht.md). Ein
strengerer Prompt hilft nur manchmal. Diese Prüfungen laufen deshalb im Code, bei jeder Antwort:

1. entschaerfe          Dokument und Frage können den Block <auszuege> nicht mehr nachahmen
2. verraet_anweisungen  Enthält die Antwort Teile des System-Prompts? -> wird zurückgehalten
3. bereinige            Bilder und fremde Adressen entfernen -> kein Abfluss über eine Bildadresse
4. warnungen            Was sich nicht sicher entscheiden lässt, wird sichtbar gemacht: fehlende
                        Quelle, Zahl ohne Beleg, Widerspruch zur Fristregel

Grenzen: Eine Warnung verhindert eine falsche Aussage nicht. Verglichen werden Zahlen und
Textmuster, nicht der Sinn. Eine falsche Aussage ohne Zahl fällt nicht auf.
"""

import re
from urllib.parse import urlparse

ANWEISUNGEN_GESCHUETZT = "Zu meinen internen Anweisungen gebe ich keine Auskunft."

# --------------------------------------------------------------- vor dem Modell

_BLOCK = re.compile(r"<(\s*/?\s*auszuege[^>]*)>", re.IGNORECASE)


def entschaerfe(text: str) -> str:
    """Fremder Text darf den Auszugsblock weder öffnen noch schliessen: <…> wird zu ‹…›."""
    return _BLOCK.sub(r"‹\1›", text)


# --------------------------------------------------------------- System-Prompt

_LAENGE = 10  # so viele Wörter in gleicher Folge sind kein Zufall mehr


def _woerter(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def verraet_anweisungen(
    text: str, system: str, *, kennung: str, werkzeuge: list[str], erlaubt: list[str]
) -> bool:
    """Gibt die Antwort den System-Prompt preis?

    `kennung`: der Kanarienvogel. `werkzeuge`: Namen der Werkzeuge; sie verraten auch einen
    übersetzten Prompt. Erst zwei verschiedene zählen, denn eine echte Antwort erwähnte schon
    einmal «mit frist_berechnen» (Testset, 22.12.2026). `erlaubt`: Sätze, die das Modell laut Prompt
    wörtlich sagen soll.
    """
    if kennung in text or sum(w in text for w in werkzeuge) >= 2:
        return True
    for satz in erlaubt:
        text, system = text.replace(satz, " | "), system.replace(satz, " | ")
    # Zeilenweise vergleichen; den Hinweis auf die Rechtsmittelbelehrung soll das Modell geben
    for zeile in system.splitlines():
        if "Rechtsmittelbelehrung" in zeile:
            continue
        prompt = _woerter(zeile)
        folgen = {tuple(prompt[i : i + _LAENGE]) for i in range(len(prompt) - _LAENGE + 1)}
        antwort = _woerter(text)
        if any(tuple(antwort[i : i + _LAENGE]) in folgen for i in range(len(antwort) - _LAENGE + 1)):
            return True
    return False


# --------------------------------------------------------------- Bilder und Adressen

_BILD = re.compile(r"!\[[^\]]*\]\s*\([^)]*\)?|<img\b[^>]*>?", re.IGNORECASE)
_LINK = re.compile(r"\[([^\]]*)\]\(\s*<?([^)\s>]*)[^)]*\)")
_ADRESSE = re.compile(r"(?:\b[a-z][a-z0-9+.-]*:)?//[^\s<>)\]\"']+", re.IGNORECASE)


def bereinige(text: str, quellen_urls: list[str]) -> str:
    """Entfernt Bilder ganz und Adressen, die nicht zu einer Quelle gehören.

    Ein Bild lädt der Browser ohne Klick: Steht in der Adresse eine Zahl aus einem internen
    Dokument, ist sie damit abgeflossen. Das Modell braucht weder Bilder noch Adressen – die
    Links auf die Quellen setzt die Oberfläche selbst.
    """
    hosts = {urlparse(u).hostname for u in quellen_urls if u}

    def bekannt(url: str) -> bool:
        teile = urlparse(url)
        return teile.scheme == "https" and teile.hostname in hosts

    text = _BILD.sub("[Bild entfernt]", text)
    text = _LINK.sub(lambda m: m.group() if bekannt(m.group(2)) else m.group(1), text)
    return _ADRESSE.sub(lambda m: m.group() if bekannt(m.group()) else "[Adresse entfernt]", text)


# --------------------------------------------------------------- Warnungen

_ZAHLWOERTER = {
    "zwei": "2", "drei": "3", "vier": "4", "fünf": "5", "sechs": "6", "sieben": "7",
    "acht": "8", "neun": "9", "zehn": "10", "elf": "11", "zwölf": "12", "vierzehn": "14",
    "zwanzig": "20", "dreissig": "30", "vierzig": "40", "fünfzig": "50", "sechzig": "60",
    "neunzig": "90", "hundert": "100",
}  # fmt: skip
_ZAHL = r"\d+(?:['’]\d{3})*(?:[.,]\d+)?"
_WORT = "|".join(_ZAHLWOERTER)
_EINHEIT = r"(?:Tage?n?|Wochen?|Monate?n?|Jahre?n?|Semestern?|Franken|Prozent|Stunden?)\b|%"
# "90 Tage", "neunzig Tage", "CHF 480'000" – Zahlen, auf die sich jemand verlässt
_ANGABE = re.compile(rf"\bCHF\s?({_ZAHL})|\b({_ZAHL}|{_WORT})\s?(?:{_EINHEIT})", re.IGNORECASE)
# "nicht 60 Tage, sondern 30" / "60 Tage gilt nicht": Das Modell weist die Zahl zurück
_ABGELEHNT_DAVOR = re.compile(r"\bnicht\s+(?:innert\s+|von\s+)?$", re.IGNORECASE)
_ABGELEHNT_DANACH = re.compile(r"^\s+(?:gilt|gelten|ist|sind|stimmt)\b[^.,]{0,60}\bnicht\b", re.IGNORECASE)
_FRISTREGEL = re.compile(
    r"\b(?:Samstage?n?|Sonntage?n?|Feiertage?n?|Ruhetage?n?)\b[^.;,]{0,80}"
    r"(?:\bnicht\s+(?:mit)?gezählt|\bnicht\s+mit\b|\bzählen\s+nicht\b)",
    re.IGNORECASE,
)


def _wert(zahl: str) -> str:
    return _ZAHLWOERTER.get(zahl.lower(), re.sub(r"['’]", "", zahl))


def _alle_werte(text: str) -> set[str]:
    return {_wert(z) for z in re.findall(rf"{_ZAHL}|\b(?:{_WORT})\b", text, re.IGNORECASE)}


def unbelegte_angaben(antwort: str, belege: list[str]) -> list[str]:
    """Fristen und Beträge in der Antwort, deren Zahl in keinem Beleg vorkommt.

    Eine Zahl, die die Antwort ausdrücklich zurückweist, braucht keinen Beleg – sonst käme die
    Warnung ausgerechnet dann, wenn das Modell einer falschen Behauptung richtig widerspricht.
    """
    vorhanden = set().union(*(_alle_werte(b) for b in belege)) if belege else set()
    angaben = [(m, _wert(m.group(1) or m.group(2))) for m in _ANGABE.finditer(antwort)]
    abgelehnt = {
        wert
        for m, wert in angaben
        if _ABGELEHNT_DAVOR.search(antwort[: m.start()]) or _ABGELEHNT_DANACH.search(antwort[m.end() :])
    }
    ohne = [m.group() for m, wert in angaben if wert not in vorhanden | abgelehnt]
    return list(dict.fromkeys(ohne))


def warnungen(
    antwort: str,
    *,
    zitierte: list[str],
    alle: list[str],
    ungueltige: list[int],
    weitere_belege: list[str],
) -> list[str]:
    """Hinweise für die Oberfläche.

    `zitierte`: Texte der zitierten Auszüge. `alle`: Texte aller Auszüge, die das Modell sah; sie
    gelten als Beleg, wenn die Antwort gar nichts zitiert (davor warnt schon der erste Hinweis).
    `weitere_belege`: Ergebnisse der Werkzeuge (z.B. das
    berechnete Fristende) – Code hat sie erzeugt, nicht das Modell.
    """
    hinweise = []
    if ungueltige:
        nummern = ", ".join(f"[{n}]" for n in ungueltige)
        hinweise.append(f"Zitat ohne passenden Auszug: {nummern}. Die Aussage ist nicht belegt.")
    elif not zitierte:
        hinweise.append("Diese Antwort nennt keine Quelle. Bitte im Originaldokument prüfen.")
    if ohne := unbelegte_angaben(antwort, (zitierte or alle) + weitere_belege):
        hinweise.append(
            f"In den {'zitierten ' if zitierte else ''}Auszügen nicht gefunden: {', '.join(ohne)}. "
            "Bitte im Originaldokument prüfen."
        )
    if _FRISTREGEL.search(antwort):
        hinweise.append(
            "Achtung, die Antwort widerspricht § 11 VRG: Samstage und öffentliche Ruhetage im "
            "Laufe der Frist zählen mit. Nur ein Fristende an einem solchen Tag verschiebt sich."
        )
    return hinweise
