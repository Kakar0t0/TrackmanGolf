#Requires -Version 5.1
param(
    [ValidateRange(1024, 65535)][int]$ApiPort = 8765,
    [ValidateRange(1024, 65535)][int]$WebPort = 5173
)

. (Join-Path $PSScriptRoot 'common.ps1')

function Test-GolfPortBusy([int]$Port) {
    $probe = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
    try {
        $probe.Start()
        return $false
    } catch [System.Net.Sockets.SocketException] {
        return $true
    } finally {
        $probe.Stop()
    }
}

function Test-GolfPractice([string]$WebUrl, [string]$ApiUrl) {
    $options = @{ UseBasicParsing = $true; TimeoutSec = 2; MaximumRedirection = 0 }
    try {
        $apiHealth = Invoke-RestMethod -Uri "$ApiUrl/api/health" @options
        $webHealth = Invoke-RestMethod -Uri "$WebUrl/api/health" @options
        $page = Invoke-WebRequest -Uri "$WebUrl/practice" @options
        return ($apiHealth.status -eq 'ok' -and $webHealth.status -eq 'ok' -and
            $apiHealth.version -and $apiHealth.version -eq $webHealth.version -and
            $null -ne $apiHealth.media.ffmpeg -and $null -ne $webHealth.media.ffprobe -and
            $page.Content -match '<title>Ligne de jeu')
    } catch {
        return $false
    }
}

if ($ApiPort -eq $WebPort) { throw 'Utilisez deux ports differents.' }
$url = "http://127.0.0.1:$WebPort"
$apiUrl = "http://127.0.0.1:$ApiPort"
# Check both ports before any API startup, which also initializes the database.
$occupied = @($ApiPort, $WebPort | Where-Object { Test-GolfPortBusy $_ })
if ($occupied.Count -gt 0) {
    if ($occupied.Count -eq 2 -and (Test-GolfPractice $url $apiUrl)) {
        Write-Output "Ligne de jeu fonctionne deja. Ouvrez $url/practice"
        return
    }
    throw "Demarrage impossible. Ports indisponibles sur 127.0.0.1 ($($occupied -join ', ')). Si Ligne de jeu demarre, patientez puis reessayez. Sinon, liberez les ports indiques ou choisissez d'autres ports avec -ApiPort et -WebPort."
}

Assert-GolfSetup
$node = Get-GolfNode
if (-not (Test-Path -LiteralPath (Join-Path $GolfWeb 'node_modules/vite/bin/vite.js'))) {
    throw 'Dependances web absentes. Lancez scripts/setup.ps1.'
}
$env:GOLF_API_PORT = "$ApiPort"
$env:GOLF_WEB_PORT = "$WebPort"
$logs = New-Item -ItemType Directory -Force -Path (Join-Path $GolfRoot ".run/$([guid]::NewGuid())")
$api = $null
$web = $null
try {
    $api = Start-Process -FilePath $GolfVenvPython -ArgumentList "-m uvicorn apps.api.golf_api.main:app --host 127.0.0.1 --port $ApiPort" `
        -WorkingDirectory $GolfRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logs 'api.log') -RedirectStandardError (Join-Path $logs 'api.err.log')
    $web = Start-Process -FilePath $node -ArgumentList 'node_modules/vite/bin/vite.js' `
        -WorkingDirectory $GolfWeb -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logs 'web.log') -RedirectStandardError (Join-Path $logs 'web.err.log')
    $deadline = (Get-Date).AddSeconds(30)
    while (-not $api.HasExited -and -not $web.HasExited) {
        if (Test-GolfPractice $url $apiUrl) { break }
        if ((Get-Date) -ge $deadline) { throw "Services indisponibles. Consultez $logs." }
        Start-Sleep -Milliseconds 350
    }
    if (-not $api.HasExited -and -not $web.HasExited) {
        Write-Output "Ligne de jeu : $url/practice"
        Write-Output "Journaux : $logs"
        Write-Output 'Ctrl+C pour quitter.'
        while (-not $api.HasExited -and -not $web.HasExited) { Start-Sleep -Seconds 1 }
    }
    if ($api.HasExited) { throw "Arret de l'API (code $($api.ExitCode)). Consultez $logs\api.err.log." }
    throw "Arret de l'interface (code $($web.ExitCode)). Consultez $logs\web.err.log."
} finally {
    foreach ($process in @($api, $web)) {
        if ($process -and -not $process.HasExited) {
            # The Windows venv launcher may own the server as a child process.
            & taskkill.exe /PID $process.Id /T /F 2>$null | Out-Null
        }
    }
}
