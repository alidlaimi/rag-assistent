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
    if ($Pod -in @("api", "mcp")) {
        # Python ist im API-Image vorhanden (auch der MCP-Server nutzt es); TCP mit 5 s Zeitlimit
        kubectl --context $Kontext -n $Namespace exec deploy/$Pod -- python -c "import socket; socket.create_connection(('$Ziel', $Port), 5)" 2>$null | Out-Null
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
    $soll = if ($Erlaubt) { "offen" } else { "gesperrt" }
    $ist = if ($offen) { "offen" } else { "gesperrt" }
    $zeichen = if ($ok) { "OK    " } else { "FALSCH"; $script:Abweichungen++ }
    $farbe = if ($ok) { "Green" } else { "Red" }
    # Kurze Zeilen (unter 70 Zeichen): passen auch in ein schmales Terminal
    Write-Host ("{0} {1,-34} {2,-8} (soll: {3})" -f $zeichen, $Beschreibung, $ist, $soll) -ForegroundColor $farbe
}

Write-Host "Abschottung: Cluster $Kontext, Namespace $Namespace`n"

Write-Host "Erlaubt im Cluster:"
Pruefe "API -> Datenbank :5432"             api postgres 5432  $true
Pruefe "API -> Sprachmodell :11434"        api ollama   11434 $true
Pruefe "Web -> API :8000"                  web api      8000  $true
Pruefe "MCP -> Datenbank :5432"             mcp postgres 5432  $true

Write-Host "`nNach aussen (muss scheitern):"
Pruefe "API -> Internet 1.1.1.1:443"       api 1.1.1.1      443 $false
Pruefe "API -> example.com:443"            api example.com 443 $false
Pruefe "API -> api.anthropic.com:443"      api api.anthropic.com 443 $false
Pruefe "Web -> Internet 1.1.1.1:443"       web 1.1.1.1      443 $false
Pruefe "MCP -> Internet 1.1.1.1:443"       mcp 1.1.1.1      443 $false

Write-Host "`nQuer im Netz (muss scheitern):"
Pruefe "API -> Registry 172.28.0.5:5000"   api 172.28.0.5 5000 $false
Pruefe "API -> Web :8080"                  api web      8080  $false
Pruefe "Web -> Datenbank :5432"             web postgres 5432  $false
Pruefe "MCP -> Sprachmodell :11434"        mcp ollama   11434 $false

if ($Abweichungen -eq 0) {
    Write-Host "`nAlles wie erwartet: nur Freigegebenes ist offen." -ForegroundColor Green
    exit 0
}
Write-Host "`n$Abweichungen Abweichung(en) - die Abschottung stimmt nicht!" -ForegroundColor Red
exit 1
