#Requires -Version 5.1
param([switch]$SkipE2E)

. (Join-Path $PSScriptRoot 'common.ps1')
Assert-GolfSetup
$null = Get-GolfNode
$npm = (Get-Command npm.cmd -ErrorAction Stop).Source
Push-Location $GolfRoot
try {
    & $GolfVenvPython -m pytest
    Assert-GolfExit 'Tests Python'
    Push-Location $GolfWeb
    try {
        & $npm run build
        Assert-GolfExit 'Compilation web'
        if (-not $SkipE2E) {
            $env:GOLF_TEST_PYTHON = $GolfVenvPython
            $browserPath = Join-Path $GolfTools 'playwright'
            if (Test-Path -LiteralPath $browserPath) { $env:PLAYWRIGHT_BROWSERS_PATH = $browserPath }
            & $npm run test:e2e
            Assert-GolfExit 'Tests navigateur'
        }
    } finally { Pop-Location }
} finally { Pop-Location }
