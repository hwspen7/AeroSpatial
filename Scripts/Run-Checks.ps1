param(
    [string]$Python = 'python',
    [switch]$ValidationOnly
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false

function Invoke-Required([string]$Command, [string[]]$Arguments) {
    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Command failed with exit code $LASTEXITCODE"
    }
}

$Workspace = Join-Path ([System.IO.Path]::GetTempPath()) ('aerospatial-checks-' + [Guid]::NewGuid().ToString('N'))
$OwnedWorkspace = $false
Push-Location (Join-Path $PSScriptRoot '..')
try {
    New-Item -ItemType Directory -Path $Workspace -ErrorAction Stop | Out-Null
    $OwnedWorkspace = $true
    Write-Output "Check workspace: $Workspace"
    $env:PYTHONPATH = (Get-Location).Path
    if (-not $ValidationOnly) {
        Invoke-Required $Python @('Scripts/check-layout.py')
        $Build = Join-Path $Workspace 'native'
        Invoke-Required cmake @('-S', 'Kernel', '-B', $Build, '-DAEROSPATIAL_BUILD_SOAK=ON', '-DAEROSPATIAL_BUILD_FUZZ_SMOKE=ON')
        Invoke-Required cmake @('--build', $Build, '--config', 'Release', '--parallel')
        Invoke-Required ctest @('--test-dir', $Build, '-C', 'Release', '--output-on-failure')
        $Release = Join-Path $Build 'Release'
        Invoke-Required (Join-Path $Release 'aerospatial-fuzz-smoke.exe') @()
        Invoke-Required (Join-Path $Release 'aerospatial-soak.exe') @('25000')
        $env:AEROSPATIAL_NATIVE_PROBE = (Resolve-Path (Join-Path $Release 'aerospatial-native-probe.exe')).Path
        Invoke-Required $Python @('-m', 'unittest', 'discover', '-s', 'ToolkitTests', '-v')
    }
    Invoke-Required $Python @('-m', 'aerospatial_tools', 'validate', 'Fixtures/session.jsonl')
    $Sample = Join-Path $Workspace 'aerospatial-native-quality.jsonl'
    Invoke-Required $Python @('-m', 'aerospatial_tools', 'simulate', $Sample, '--seconds', '5', '--seed', '42')
    Invoke-Required $Python @('-m', 'aerospatial_tools', 'gate', $Sample, '--profile', 'Quality/simulator.json')
    Write-Output 'quality validation passed'
} finally {
    Pop-Location
    if ($OwnedWorkspace) { Remove-Item -LiteralPath $Workspace -Recurse -Force -ErrorAction Stop }
}
