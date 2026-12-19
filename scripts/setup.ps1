#Requires -Version 5.1
param([switch]$BrowserTests)

. (Join-Path $PSScriptRoot 'common.ps1')
Push-Location $GolfRoot
try {
    $null = Get-GolfNode
    $npm = (Get-Command npm.cmd -ErrorAction Stop).Source
    if (-not (Test-Path -LiteralPath $GolfVenvPython -PathType Leaf)) {
        $python = Find-GolfPython
        & $python -m venv .venv
        Assert-GolfExit 'Creation de .venv'
    }

    $ffmpeg = Find-GolfMediaTool 'ffmpeg' $env:GOLF_FFMPEG
    $ffprobe = Find-GolfMediaTool 'ffprobe' $env:GOLF_FFPROBE
    if (-not ($ffmpeg -and $ffprobe)) {
        $null = New-Item -ItemType Directory -Force -Path $GolfTools
        $url = "https://github.com/GyanD/codexffmpeg/releases/download/9.1/$GolfFFmpegBuild.zip"
        $archive = Join-Path $GolfTools "$GolfFFmpegBuild.zip"
        $expected = 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'
        if (-not (Test-Path -LiteralPath $archive) -or (Get-FileHash -LiteralPath $archive).Hash -ne $expected) {
            Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 240 -OutFile $archive
        }
        if ((Get-FileHash -LiteralPath $archive).Hash -ne $expected) { throw 'SHA256 de FFmpeg incoherent.' }
        Expand-Archive -LiteralPath $archive -DestinationPath $GolfTools -Force
    }
    Set-GolfMedia
    & $env:GOLF_FFMPEG -version | Select-Object -First 1
    Assert-GolfExit 'Verification de FFmpeg'
    & $env:GOLF_FFPROBE -version | Select-Object -First 1
    Assert-GolfExit 'Verification de FFprobe'

    & $GolfVenvPython -m pip --disable-pip-version-check install --only-binary=:all: --no-cache-dir -r requirements.lock.txt
    Assert-GolfExit 'Installation Python'
    Push-Location $GolfWeb
    try {
        & $npm ci --no-audit --no-fund --cache (Join-Path $GolfTools 'npm-cache')
        Assert-GolfExit 'Installation npm'
        if ($BrowserTests) {
            $env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $GolfTools 'playwright'
            & (Get-GolfNode) 'node_modules/@playwright/test/cli.js' install chromium --only-shell
            Assert-GolfExit 'Installation du navigateur de test'
        }
    } finally { Pop-Location }
    $null = New-Item -ItemType Directory -Force -Path (Join-Path $GolfRoot 'data')
    Write-Output 'Installation terminee. Lancez scripts/start.ps1.'
} finally { Pop-Location }
