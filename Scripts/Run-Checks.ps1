param(
    [string]$Python = 'python',
    [switch]$ValidationOnly,
    [ValidateRange(1, 128)][int]$BuildJobs = 4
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
        if (-not $IsWindows) { throw 'The full Windows check entry requires Windows.' }
        foreach ($Tool in @($Python, 'cmake', 'ctest')) { Get-Command $Tool -ErrorAction Stop | Out-Null }
        Invoke-Required $Python @('Scripts/Distribution/check-windows-prerequisites.py', 'dependencies')
        Invoke-Required $Python @('Scripts/check-layout.py')
        Invoke-Required $Python @('Scripts/Validation/check-descriptive-naming.py')
        $Build = Join-Path $Workspace 'native'
        Invoke-Required cmake @('-S', 'Kernel', '-B', $Build, '-DAEROSPATIAL_BUILD_SOAK=ON', '-DAEROSPATIAL_BUILD_FUZZ_SMOKE=ON', '-DAEROSPATIAL_SHARED_SDK=ON', '-DCMAKE_BUILD_TYPE=Release')
        Invoke-Required cmake @('--build', $Build, '--config', 'Release', '--parallel', [string]$BuildJobs)
        Invoke-Required ctest @('--test-dir', $Build, '-C', 'Release', '--output-on-failure', '--no-tests=error')
        function Resolve-Artifact([string]$Name) {
            $Candidates = @(
                (Join-Path (Join-Path $Build 'Release') $Name),
                (Join-Path $Build $Name)
            ) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf }
            if (@($Candidates).Count -ne 1) { throw "Missing or ambiguous required artifact: $Name" }
            return (Resolve-Path -LiteralPath $Candidates).Path
        }
        $env:AEROSPATIAL_SDK = Resolve-Artifact 'aerospatial_sdk.dll'
        $env:AEROSPATIAL_NATIVE_PROBE = Resolve-Artifact 'aerospatial-native-probe.exe'
        $env:AEROSPATIAL_WIRE_PROBE = Resolve-Artifact 'aerospatial-wire-probe.exe'
        $env:AEROSPATIAL_QOS_PROBE = Resolve-Artifact 'aerospatial-qos-probe.exe'
        Invoke-Required $Python @('Scripts/Distribution/check-windows-prerequisites.py', 'artifacts')
        Invoke-Required (Resolve-Artifact 'aerospatial-fuzz-smoke.exe') @()
        Invoke-Required (Resolve-Artifact 'aerospatial-soak.exe') @('25000')
        $env:NUMBA_ENABLE_CUDASIM = '1'
        Invoke-Required $Python @('Scripts/Validation/run-regression-suite.py', 'all')
    }
    Invoke-Required $Python @('-m', 'aerospatial_tools', 'validate', 'Fixtures/session.jsonl')
    $Sample = Join-Path $Workspace 'aerospatial-native-quality.jsonl'
    Invoke-Required $Python @('-m', 'aerospatial_tools', 'simulate', $Sample, '--seconds', '5', '--seed', '42')
    Invoke-Required $Python @('-m', 'aerospatial_tools', 'gate', $Sample, '--profile', 'Quality/simulator.json')
    Write-Output 'quality validation passed'
    if (-not $ValidationOnly) { Write-Output 'Windows full checks passed' }
} finally {
    Pop-Location
    if ($OwnedWorkspace) { Remove-Item -LiteralPath $Workspace -Recurse -Force -ErrorAction Stop }
}
