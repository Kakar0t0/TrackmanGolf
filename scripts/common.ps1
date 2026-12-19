$ErrorActionPreference = 'Stop'
$GolfRoot = Split-Path -Parent $PSScriptRoot
$GolfWeb = Join-Path $GolfRoot 'apps/web'
$GolfVenvPython = Join-Path $GolfRoot '.venv/Scripts/python.exe'
$GolfTools = Join-Path $GolfRoot '.tools'
$GolfFFmpegBuild = 'ffmpeg-9.1-essentials_build'

function Find-GolfPython {
    $candidates = @($env:GOLF_PYTHON) + @(
        Get-Command python.exe -All -ErrorAction SilentlyContinue |
            Where-Object { $_.Source -notmatch '[\\/](WindowsApps|PyManager)[\\/]' } |
            ForEach-Object Source
    )
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            & $candidate -c 'import sys; sys.exit(0 if (3, 13) <= sys.version_info[:2] <= (3, 14) else 1)'
            if ($LASTEXITCODE -eq 0) { return $candidate }
        }
    }
    throw 'Installez Python 3.13 ou 3.14 x64, ou indiquez son executable dans GOLF_PYTHON.'
}

function Get-GolfNode {
    $command = Get-Command node.exe -ErrorAction SilentlyContinue
    if (-not $command) { throw 'Installez Node.js 20.19+ (branche 20) ou 22.12+.' }
    $version = [version]((& $command.Source --version).TrimStart('v'))
    if ($version -lt [version]'22.12' -and ($version.Major -ne 20 -or $version -lt [version]'20.19')) {
        throw 'Installez Node.js 20.19+ (branche 20) ou 22.12+.'
    }
    return $command.Source
}

function Find-GolfMediaTool([string]$Tool, [string]$Override) {
    if ($Override -and (Test-Path -LiteralPath $Override -PathType Leaf)) {
        return (Resolve-Path -LiteralPath $Override).Path
    }
    $installed = Join-Path $GolfTools "$GolfFFmpegBuild/bin/$Tool.exe"
    if (Test-Path -LiteralPath $installed -PathType Leaf) { return $installed }
    $command = Get-Command "$Tool.exe" -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
}

function Set-GolfMedia {
    $ffmpeg = Find-GolfMediaTool 'ffmpeg' $env:GOLF_FFMPEG
    $ffprobe = Find-GolfMediaTool 'ffprobe' $env:GOLF_FFPROBE
    if (-not ($ffmpeg -and $ffprobe)) {
        throw 'FFmpeg et FFprobe introuvables. Lancez scripts/setup.ps1.'
    }
    $env:GOLF_FFMPEG = $ffmpeg
    $env:GOLF_FFPROBE = $ffprobe
}

function Assert-GolfSetup {
    if (-not (Test-Path -LiteralPath $GolfVenvPython -PathType Leaf)) {
        throw 'Environnement Python absent. Lancez scripts/setup.ps1.'
    }
    Set-GolfMedia
}

function Assert-GolfExit([string]$Task) {
    if ($LASTEXITCODE -ne 0) { throw "$Task (code $LASTEXITCODE)." }
}
