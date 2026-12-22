"""Richtlinien für die Kubernetes-Manifeste: "Keine Daten nach aussen" automatisch prüfen.

Läuft in der CI (Job "Manifeste und Richtlinien") und lokal mit `pytest`. Braucht nur
Python und PyYAML – keinen Cluster, kein kubectl. Gelesen werden die Manifeste so, wie
Kustomize sie zusammensetzt: Overlay "lokal" mit allen Ressourcen der Basis.

Jede Regel ist eine Funktion, die eine Liste von Verstössen zurückgibt. Zu jeder Regel gibt
es einen Gegentest mit einem absichtlich falschen Manifest – sonst könnte eine Regel immer
grün sein, ohne je etwas zu prüfen.
"""

import copy
import ipaddress
import re
from pathlib import Path

import yaml

DEPLOY = Path(__file__).resolve().parents[1]
OVERLAY = DEPLOY / "overlays" / "lokal"

ARBEITSLASTEN = {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob", "Pod"}
# Umgebungsvariablen mit diesen Namen enthalten Geheimnisse -> nur aus einem Secret
GEHEIM = re.compile(r"PASSWORD|PASSWORT|TOKEN|SECRET|SALT|API_KEY|_KEY$", re.I)
EXTERNE_MODELLE = re.compile(r"anthropic|openai|googleapis|mistral\.ai|cohere", re.I)
PRIVATE_NETZE = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]


# --------------------------------------------------------------------------- Einlesen


def lade_kustomization(ordner: Path) -> tuple[list[dict], dict]:
    """Alle Objekte eines Kustomize-Ordners (rekursiv über `resources`) und seine Einstellungen."""
    k = yaml.safe_load((ordner / "kustomization.yaml").read_text(encoding="utf-8"))
    objekte: list[dict] = []
    for eintrag in k.get("resources", []):
        pfad = (ordner / eintrag).resolve()
        if pfad.is_dir():
            objekte += lade_kustomization(pfad)[0]
        else:
            objekte += [d for d in yaml.safe_load_all(pfad.read_text(encoding="utf-8")) if d]
    return objekte, k


def gerendert() -> tuple[list[dict], dict]:
    """Overlay "lokal" wie Kustomize: Namespace setzen, ConfigMap aus dem Generator."""
    objekte, k = lade_kustomization(OVERLAY)
    objekte = copy.deepcopy(objekte)
    for o in objekte:
        if o["kind"] not in ("Namespace", "PersistentVolume") and k.get("namespace"):
            o.setdefault("metadata", {})["namespace"] = k["namespace"]
    for g in k.get("configMapGenerator", []):
        daten = dict(z.split("=", 1) for z in g.get("literals", []))
        objekte.append(
            {
                "kind": "ConfigMap",
                "metadata": {"name": g["name"], "namespace": k.get("namespace")},
                "data": daten,
            }
        )
    return objekte, k


def pod_spec(o: dict) -> dict | None:
    if o["kind"] == "Pod":
        return o["spec"]
    if o["kind"] == "CronJob":
        return o["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    if o["kind"] in ARBEITSLASTEN:
        return o["spec"]["template"]["spec"]
    return None


def container(spec: dict) -> list[dict]:
    return spec.get("initContainers", []) + spec.get("containers", [])


def name(o: dict) -> str:
    return f"{o['kind']}/{o['metadata']['name']}"


def alle_texte(wert) -> list[str]:
    """Alle Zeichenketten in einem verschachtelten Objekt (ohne Kommentare – die liest YAML nicht)."""
    if isinstance(wert, str):
        return [wert]
    if isinstance(wert, dict):
        return [t for k, v in wert.items() for t in alle_texte(k) + alle_texte(v)]
    if isinstance(wert, list):
        return [t for v in wert for t in alle_texte(v)]
    return []


# --------------------------------------------------------------------------- Regeln


def verstoesse_default_deny(objekte: list[dict]) -> list[str]:
    """Jeder Namespace braucht eine Policy, die für ALLE Pods jede ausgehende Verbindung sperrt."""
    namespaces = {o["metadata"]["name"] for o in objekte if o["kind"] == "Namespace"}
    fehler = []
    for ns in sorted(namespaces):
        sperrt = any(
            o["kind"] == "NetworkPolicy"
            and o["metadata"].get("namespace") == ns
            and o["spec"].get("podSelector") == {}
            and "Egress" in o["spec"].get("policyTypes", [])
            and not o["spec"].get("egress")
            for o in objekte
        )
        if not sperrt:
            fehler.append(f"Namespace {ns}: keine Default-Deny-Egress-Policy")
    return fehler


def verstoesse_offenes_netz(objekte: list[dict]) -> list[str]:
    """Keine Egress-Regel darf ins offene Netz führen."""
    fehler = []
    for o in (o for o in objekte if o["kind"] == "NetworkPolicy"):
        for regel in o["spec"].get("egress", []) or []:
            if not regel.get("to"):
                fehler.append(f"{name(o)}: Egress-Regel ohne 'to' erlaubt jedes Ziel")
                continue
            for ziel in regel["to"]:
                if "ipBlock" not in ziel:
                    continue
                netz = ipaddress.ip_network(ziel["ipBlock"]["cidr"], strict=False)
                if netz.prefixlen != 32 or not any(netz.subnet_of(p) for p in PRIVATE_NETZE):
                    fehler.append(
                        f"{name(o)}: ipBlock {netz} – erlaubt sind nur einzelne private Adressen (/32)"
                    )
                if not regel.get("ports"):
                    fehler.append(f"{name(o)}: ipBlock {netz} ohne Port-Beschränkung")
    return fehler


def verstoesse_root(objekte: list[dict]) -> list[str]:
    """Kein Container darf als root laufen oder sich Rechte verschaffen können."""
    fehler = []
    for o in objekte:
        spec = pod_spec(o)
        if spec is None:
            continue
        pod = spec.get("securityContext", {})
        for c in container(spec):
            sc = {**pod, **c.get("securityContext", {})}
            wo = f"{name(o)}, Container {c['name']}"
            if sc.get("runAsNonRoot") is not True:
                fehler.append(f"{wo}: runAsNonRoot fehlt")
            if sc.get("runAsUser") == 0:
                fehler.append(f"{wo}: runAsUser 0 (root)")
            if sc.get("privileged"):
                fehler.append(f"{wo}: privileged")
            if c.get("securityContext", {}).get("allowPrivilegeEscalation") is not False:
                fehler.append(f"{wo}: allowPrivilegeEscalation nicht ausgeschaltet")
            if "ALL" not in c.get("securityContext", {}).get("capabilities", {}).get("drop", []):
                fehler.append(f"{wo}: capabilities nicht mit drop ALL entfernt")
        if spec.get("hostNetwork") or spec.get("hostPID"):
            fehler.append(f"{name(o)}: hostNetwork/hostPID")
    return fehler


def verstoesse_geheimnisse(objekte: list[dict]) -> list[str]:
    """Kein Geheimnis im Manifest: keine Secret-Objekte, geheime Werte nur per secretKeyRef."""
    fehler = []
    for o in objekte:
        if o["kind"] == "Secret":
            fehler.append(f"{name(o)}: Secret im Repository – von Hand anlegen (deploy/vorlagen)")
        if o["kind"] == "ConfigMap":
            for schluessel in o.get("data", {}):
                if GEHEIM.search(schluessel):
                    fehler.append(f"{name(o)}: geheimer Wert {schluessel} in einer ConfigMap")
        spec = pod_spec(o)
        for c in container(spec) if spec else []:
            for env in c.get("env", []):
                if GEHEIM.search(env["name"]) and "value" in env:
                    fehler.append(f"{name(o)}: {env['name']} steht im Klartext statt in einem Secret")
        for text in alle_texte(o):
            if re.search(r"sk-ant-|-----BEGIN [A-Z ]*PRIVATE KEY", text):
                fehler.append(f"{name(o)}: Text sieht aus wie ein Schlüssel")
    return fehler


def verstoesse_lokales_modell(objekte: list[dict]) -> list[str]:
    """Overlay lokal: LLM_ANBIETER=lokal, und keine Adresse eines externen Modell-Anbieters."""
    fehler = []
    einstellungen: dict = {}
    for o in objekte:
        if o["kind"] == "ConfigMap":
            einstellungen |= o.get("data", {})
        spec = pod_spec(o)
        for c in container(spec) if spec else []:
            einstellungen |= {e["name"]: e["value"] for e in c.get("env", []) if "value" in e}
    if einstellungen.get("LLM_ANBIETER") != "lokal":
        fehler.append(f"LLM_ANBIETER ist {einstellungen.get('LLM_ANBIETER')!r}, nicht 'lokal'")
    for schluessel, wert in einstellungen.items():
        wert = str(wert)
        if "ANTHROPIC" in schluessel.upper():
            fehler.append(f"{schluessel}: Einstellung für Anthropic gesetzt")
        if EXTERNE_MODELLE.search(wert):
            fehler.append(f"{schluessel}={wert}: Adresse eines externen Modell-Anbieters")
        for adresse in re.findall(r"https?://([^/:]+)", wert):
            if "." in adresse:  # Cluster-Namen wie "ollama" oder "api" haben keinen Punkt
                fehler.append(f"{schluessel}={wert}: Adresse ausserhalb des Clusters")
    return fehler


def verstoesse_betrieb(objekte: list[dict]) -> list[str]:
    """Jeder Container hat Ressourcen-Limits; dauerhaft laufende zusätzlich Probes."""
    fehler = []
    for o in objekte:
        spec = pod_spec(o)
        if spec is None:
            continue
        for c in container(spec):
            wo = f"{name(o)}, Container {c['name']}"
            limits = c.get("resources", {}).get("limits", {})
            if not {"cpu", "memory"} <= set(limits):
                fehler.append(f"{wo}: CPU- und Speicher-Limit fehlen")
            if o["kind"] not in ("Job", "CronJob"):
                for probe in ("readinessProbe", "livenessProbe"):
                    if probe not in c:
                        fehler.append(f"{wo}: {probe} fehlt")
    return fehler


# --------------------------------------------------------------------------- Tests


def test_manifeste_lassen_sich_lesen():
    objekte, k = gerendert()
    arten = {o["kind"] for o in objekte}
    assert {"Namespace", "NetworkPolicy", "Deployment", "StatefulSet", "Job"} <= arten
    assert k.get("namespace") == "rag"


def test_jeder_namespace_hat_default_deny_egress():
    assert verstoesse_default_deny(gerendert()[0]) == []


def test_keine_freigabe_ins_offene_netz():
    assert verstoesse_offenes_netz(gerendert()[0]) == []


def test_kein_container_als_root():
    assert verstoesse_root(gerendert()[0]) == []


def test_kein_geheimnis_im_manifest():
    assert verstoesse_geheimnisse(gerendert()[0]) == []


def test_overlay_lokal_nutzt_nur_das_lokale_modell():
    assert verstoesse_lokales_modell(gerendert()[0]) == []


def test_container_haben_limits_und_probes():
    assert verstoesse_betrieb(gerendert()[0]) == []


# --- Gegentests: Jede Regel erkennt ein absichtlich falsches Manifest ----------------


def _ohne(objekte, art, name_):
    return [o for o in objekte if not (o["kind"] == art and o["metadata"]["name"] == name_)]


def _arbeitslast(objekte, name_):
    return next(o for o in objekte if o["kind"] in ARBEITSLASTEN and o["metadata"]["name"] == name_)


def test_gegentest_fehlende_default_deny_wird_erkannt():
    objekte = _ohne(gerendert()[0], "NetworkPolicy", "default-deny")
    assert verstoesse_default_deny(objekte) == ["Namespace rag: keine Default-Deny-Egress-Policy"]


def test_gegentest_offenes_netz_wird_erkannt():
    objekte = gerendert()[0]
    offen = {"kind": "NetworkPolicy", "metadata": {"name": "alles-offen", "namespace": "rag"},
             "spec": {"podSelector": {}, "policyTypes": ["Egress"], "egress": [{}]}}
    welt = {"kind": "NetworkPolicy", "metadata": {"name": "internet", "namespace": "rag"},
            "spec": {"podSelector": {}, "policyTypes": ["Egress"],
                     "egress": [{"to": [{"ipBlock": {"cidr": "0.0.0.0/0"}}], "ports": [{"port": 443}]}]}}
    fehler = verstoesse_offenes_netz(objekte + [offen, welt])
    assert len(fehler) == 2 and "ohne 'to'" in fehler[0] and "0.0.0.0/0" in fehler[1]


def test_gegentest_root_wird_erkannt():
    objekte = gerendert()[0]
    api = _arbeitslast(objekte, "api")
    api["spec"]["template"]["spec"]["securityContext"]["runAsNonRoot"] = False
    api["spec"]["template"]["spec"]["securityContext"]["runAsUser"] = 0
    fehler = verstoesse_root(objekte)
    assert any("runAsNonRoot" in f for f in fehler) and any("root" in f for f in fehler)


def test_gegentest_geheimnis_im_klartext_wird_erkannt():
    objekte = gerendert()[0]
    api = _arbeitslast(objekte, "api")
    api["spec"]["template"]["spec"]["containers"][0]["env"].append(
        {"name": "POSTGRES_PASSWORD", "value": "nur-ein-test"}
    )
    objekte.append({"kind": "Secret", "metadata": {"name": "x"}, "stringData": {"a": "b"}})
    fehler = verstoesse_geheimnisse(objekte)
    assert any("Klartext" in f for f in fehler) and any("Secret im Repository" in f for f in fehler)


def test_gegentest_externes_modell_wird_erkannt():
    objekte = gerendert()[0]
    cm = next(o for o in objekte if o["kind"] == "ConfigMap")
    cm["data"]["LLM_ANBIETER"] = "claude"
    cm["data"]["OLLAMA_URL"] = "https://api.anthropic.com"
    fehler = verstoesse_lokales_modell(objekte)
    assert any("nicht 'lokal'" in f for f in fehler)
    assert any("externen Modell-Anbieters" in f for f in fehler)


def test_gegentest_fehlende_limits_und_probes_werden_erkannt():
    objekte = gerendert()[0]
    web = _arbeitslast(objekte, "web")["spec"]["template"]["spec"]["containers"][0]
    del web["resources"]
    del web["livenessProbe"]
    fehler = verstoesse_betrieb(objekte)
    assert any("Limit" in f for f in fehler) and any("livenessProbe" in f for f in fehler)
