# ADR 004: Lokal läuft Ollama neben dem Cluster (Grafikkarte unter WSL2)

- **Status:** angenommen
- **Datum:** 2026-12-21

## Kontext

Das Sprachmodell (`qwen3:8b`) braucht die Grafikkarte (RTX 4070 Laptop, 8 GB): Auf der
CPU dauert eine Antwort Minuten statt Sekunden. Ziel war, auch Ollama im k3d-Cluster zu
betreiben. Dafür war ein halber Tag als Zeitbox vereinbart.

## Was versucht wurde

1. **Eigenes Node-Image** mit NVIDIA-Container-Toolkit (das Standard-Image von k3s basiert
   auf Alpine, wo die NVIDIA-Runtime nicht läuft). k3s erkennt die Runtime und legt die
   RuntimeClass `nvidia` an – das hat funktioniert.
2. **Grafikkarte an den Node durchreichen.** Stolperstein: In der k3d-Konfiguration heisst
   das Feld `gpuRequest` (Einzahl); ein falscher Name wird ohne Fehlermeldung ignoriert.
   Danach waren Gerät (`/dev/dxg`) und Treiber im Node vorhanden.
3. **NVIDIA Device-Plugin** (v0.20.2) bricht ab mit `nvml init failed: Not Supported`.
4. **Pod direkt über die NVIDIA-Runtime** (ohne Device-Plugin): `nvidia-smi` im Pod meldet
   `Failed to initialize NVML`.

Ursache ist die Verschachtelung Windows → WSL2 → Docker → k3d-Node → Pod: Unter WSL2
stellt der Windows-Treiber die Grafikkarte über `/dev/dxg` und einen eigenen Treiberordner
bereit. Die NVIDIA-Werkzeuge im Node reichen diese Sonderform nicht sauber an Pods weiter.

Ein verbleibender Weg wäre, Treiberordner und `/dev/dxg` per `hostPath` in einen
**privilegierten** Ollama-Pod einzuhängen. Das widerspricht der Sicherheitsidee (Pod
Security `restricted`, keine Root-Rechte) und wurde deshalb nicht weiterverfolgt.

## Entscheid

Lokal läuft Ollama in Docker Compose (mit Grafikkarte) **neben** dem Cluster:

- Der Container wird mit fester IP (`172.28.0.100`) ins Netz des Clusters gehängt
  (`scripts/cluster_anlegen.ps1`).
- Im Cluster heisst er wie jeder andere Dienst `ollama`: ein Service ohne Pod, dessen
  EndpointSlice auf diese IP zeigt (Overlay `lokal`). Die API merkt keinen Unterschied.
- Eine NetworkPolicy erlaubt der API **genau diese IP auf genau diesem Port**. Alles andere
  nach aussen bleibt gesperrt – belegt mit `scripts/pruefe_abschottung.ps1`.

## Folgen

- Die Kernaussage bleibt: Kein Text verlässt den Rechner; Ollama läuft lokal.
- Das Herunterladen des Modells geschieht einmalig in Docker Compose, nicht im Cluster.
  Eine Ausnahme in den NetworkPolicies dafür ist nicht nötig.
- **Auf einem echten Linux-Server mit NVIDIA-Karte** funktioniert der Standardweg
  (NVIDIA GPU Operator oder Device-Plugin): Dann bekommt ein zweites Overlay einen
  Ollama-Pod mit `nvidia.com/gpu: 1`, und die Basis bleibt unverändert – sie kennt nur
  den Service `ollama`.
