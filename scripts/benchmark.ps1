#Requires -Version 5.1
param([string]$Output = 'datasets/synthetic/generated/benchmark')

. (Join-Path $PSScriptRoot 'common.ps1')
Assert-GolfSetup
Push-Location $GolfRoot
try {
    & $GolfVenvPython -m tools.synthetic.benchmark $Output --report (Join-Path $Output 'report.json')
    Assert-GolfExit 'Benchmark synthetique'
} finally { Pop-Location }
