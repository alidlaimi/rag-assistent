# Prüft im LAUFENDEN Cluster, ob die Abschottung wirkt: echte Verbindungsversuche aus den Pods.
# Aufruf im Projektordner:  .\scripts\pruefe_abschottung.ps1
# Rückgabewert 0 = alles wie erwartet, 1 = mindestens eine Abweichung.
#
# Geprüft wird nicht, was in den Manifesten steht, sondern was im Netz tatsächlich geht:
# erlaubte Verbindungen müssen klappen, alles andere muss scheitern.
$Namespace = "rag"
$Kontext = "k3d-rag"   # nie gegen einen anderen Cluster
$Abweichungen = 0

function Verbindung {
    param([string]$Pod, [string]$Ziel, [int]$Port)
    if ($Pod -eq "api") {
        # Python ist im API-Image vorhanden; TCP-Verbindung mit 5 s Zeitlimit
        kubectl --context $Kontext -n $Namespace exec deploy/api -- python -c "import socket; socket.create_connection(('$Ziel', $Port), 5)" 2>$null | Out-Null
    } else {
        # nginx-Image (Alpine): BusyBox-nc
        kubectl --context $Kontext -n $Namespace exec deploy/web -- nc -z -w 5 $Ziel $Port 2>$null | Out-Null
    }
    return ($LASTEXITCODE -eq 0)
}

function Pruefe {
    param([string]$Beschreibung, [string]$Pod, [string]$Ziel, [int]$Port, [bool]$Erlaubt)
    $offen = Verbindung -Pod $Pod -Ziel $Ziel -Port $Port
    $ok = ($offen -eq $Erlaubt)
    $erwartet = if ($Erlaubt) { "erlaubt " } else { "gesperrt" }
    $ist = if ($offen) { "offen   " } else { "gesperrt" }
    $zeichen = if ($ok) { "OK    " } else { "FALSCH"; $script:Abweichungen++ }
    $farbe = if ($ok) { "Green" } else { "Red" }
    Write-Host ("{0}  {1,-44} erwartet {2}  ist {3}" -f $zeichen, $Beschreibung, $erwartet, $ist) -ForegroundColor $farbe
}

Write-Host "Abschottung im Cluster '$Kontext', Namespace '$Namespace'`n"

Write-Host "Erlaubte Verbindungen im Cluster:"
Pruefe "API -> Datenbank (postgres:5432)"          api postgres 5432  $true
Pruefe "API -> Sprachmodell (ollama:11434)"        api ollama   11434 $true
Pruefe "Web -> API (api:8000)"                     web api      8000  $true

Write-Host "`nVerbindungen nach aussen (muessen scheitern):"
Pruefe "API -> Internet (1.1.1.1:443)"             api 1.1.1.1      443 $false
Pruefe "API -> Internet per Name (example.com:443)" api example.com 443 $false
Pruefe "API -> Anthropic (api.anthropic.com:443)"  api api.anthropic.com 443 $false
Pruefe "Web -> Internet (1.1.1.1:443)"             web 1.1.1.1      443 $false

Write-Host "`nSeitliche Verbindungen (muessen scheitern):"
Pruefe "API -> Registry im selben Netz (172.28.0.5:5000)" api 172.28.0.5 5000 $false
Pruefe "API -> Web (web:8080)"                     api web      8080  $false
Pruefe "Web -> Datenbank (postgres:5432)"          web postgres 5432  $false

if ($Abweichungen -eq 0) {
    Write-Host "`nAlles wie erwartet: Nur die freigegebenen Verbindungen sind offen." -ForegroundColor Green
    exit 0
}
Write-Host "`n$Abweichungen Abweichung(en) - die Abschottung stimmt nicht!" -ForegroundColor Red
exit 1
