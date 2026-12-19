#Requires -Version 5.1
param([string]$Output = 'datasets/synthetic/generated/example')

. (Join-Path $PSScriptRoot 'common.ps1')
Assert-GolfSetup
Push-Location $GolfRoot
try {
    & $GolfVenvPython -m tools.synthetic.generator $Output
    Assert-GolfExit 'Generation synthetique'
} finally { Pop-Location }
