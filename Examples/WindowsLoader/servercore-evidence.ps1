# Run an already compiled and trusted SDK probe in a real Windows Server Core
# image without exposing source, credentials, package manager, or network.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string] $ArtifactDir,
    [Parameter(Mandatory)][string] $Revision,
    [Parameter(Mandatory)][string] $LegacyRevision,
    [Parameter(Mandatory)][string] $Output
)
$ErrorActionPreference = 'Stop'
if ($Revision -cnotmatch '^[a-f0-9]{40}$' -or $LegacyRevision -cnotmatch '^[a-f0-9]{40}$') {
    throw 'Expected full reviewed Git revisions'
}
function Run-Native($Program, [string[]]$Arguments) {
    $lines = & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE" }
    return [string]::Join([Environment]::NewLine, @($lines))
}
function File-SHA($File) {
    return (Get-FileHash -LiteralPath $File -Algorithm SHA256).Hash.ToLowerInvariant()
}
$artifact = (Resolve-Path -LiteralPath $ArtifactDir).Path
$trustedLoader = Join-Path $artifact 'sdk_windows_loader.exe'
$engine = Run-Native docker @('info', '--format', '{{.OSType}}')
if ($engine.Trim() -cne 'windows') { throw 'A native Windows container daemon is required; no clean-host result' }
$imageTag = 'mcr.microsoft.com/windows/servercore:ltsc2025'
Run-Native docker @('pull', $imageTag) | Write-Host
$inspect = Run-Native docker @('image', 'inspect', $imageTag) | ConvertFrom-Json
$image = $inspect | Select-Object -First 1
if (($inspect | Measure-Object).Count -ne 1 -or $image.Id -cnotmatch '^sha256:[a-f0-9]{64}$' -or
    $image.Os -cne 'windows' -or $image.Architecture -cne 'amd64' -or $image.OsVersion -notmatch '^10\.0\.26100\.\d+$') {
    throw 'Unexpected Server Core image identity or platform'
}
$registryDigest = @($image.RepoDigests | Where-Object { $_ -cmatch '^mcr\.microsoft\.com/windows/servercore@sha256:[a-f0-9]{64}$' })
if ($registryDigest.Count -ne 1) { throw 'An exact Server Core registry digest is required' }

$temp = Join-Path ([IO.Path]::GetTempPath()) ('aero-clean-win-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $temp | Out-Null
try {
    $reviewed = Join-Path $temp 'mount'
    New-Item -ItemType Directory -Path $reviewed | Out-Null
    $loader = Join-Path $reviewed 'sdk_windows_loader.exe'
    Copy-Item -LiteralPath $trustedLoader -Destination $loader
    $report = @()
    foreach ($role in @('old', 'new')) {
        $minor = if ($role -ceq 'old') { 4 } else { 6 }
        $expectedRevision = if ($role -ceq 'old') { $LegacyRevision } else { $Revision }
        $inputDoc = Get-Content -Raw -LiteralPath (Join-Path $artifact "$role-input.json") | ConvertFrom-Json
        $manifestFile = Join-Path $artifact "$role/sdk-windows-x86_64.json"
        $archive = Join-Path $artifact "$role/sdk-windows-x86_64.tar.gz"
        $manifestHash = File-SHA $manifestFile
        $archiveHash = File-SHA $archive
        $manifest = Get-Content -Raw -LiteralPath $manifestFile | ConvertFrom-Json
        if ($inputDoc.published -ne $false -or $inputDoc.manifest_sha256 -cne $manifestHash -or
            $inputDoc.archive_sha256 -cne $archiveHash -or $inputDoc.revision -cne $expectedRevision -or
            $manifest.archive_sha256 -cne $archiveHash -or $manifest.revision -cne $expectedRevision -or
            $manifest.platform -cne 'Windows' -or $manifest.architecture -cne 'x86_64' -or
            $manifest.abi_minor -ne $minor -or $manifest.library_sha256 -cnotmatch '^[a-f0-9]{64}$') {
            throw "Unexpected SDK bundle evidence for $role"
        }
        # Stage only the exact allowed DLL, rather than mounting the entire
        # archive or developer checkout. No archive path is ever extracted.
        $sdkDirectory = Join-Path $reviewed $role
        New-Item -ItemType Directory -Path $sdkDirectory | Out-Null
        $dll = Join-Path $sdkDirectory "aerospatial_sdk.dll"
        Run-Native python @((Join-Path $PSScriptRoot 'extract-loader-input.py'), $archive, $dll) | Write-Host
        if ((File-SHA $dll) -cne $manifest.library_sha256) { throw "Library digest mismatch for $role" }

        $bind = "type=bind,source=$reviewed,target=C:\sdk-proof,readonly"
        $native = Run-Native docker @('run', '--rm', '--network', 'none', '--isolation', 'process', '--mount', $bind,
            $image.Id, 'C:\sdk-proof\sdk_windows_loader.exe', "C:\sdk-proof\$role\aerospatial_sdk.dll", $manifest.library_sha256, "$minor", '--require-clean')
        $result = $native | ConvertFrom-Json
        if ($result.status -cne 'passed' -or $result.mode -cne 'no-devtools-or-vc-redist' -or
            $result.abi_minor -ne $minor -or $result.sdk_sha256 -cne $manifest.library_sha256 -or
            $result.windows_build -ne 26100 -or (File-SHA $dll) -cne $manifest.library_sha256) {
            throw "Unexpected native clean-host output for $role"
        }
        $report += [ordered]@{role=$role; revision=$expectedRevision; archive_sha256=$archiveHash;
            manifest_sha256=$manifestHash; native=$result}
    }
    $proof = [ordered]@{schema='aerospatial.windows-servercore-loader/1'; image_digest=$registryDigest[0];
        image_id=$image.Id; image_os_version=$image.OsVersion; verifier_sha256=(File-SHA $loader); sdk=$report}
    $json = ConvertTo-Json -InputObject $proof -Depth 8
    Set-Content -LiteralPath $Output -Value $json -Encoding utf8
    Write-Output $json
} finally {
    Remove-Item -LiteralPath $temp -Recurse -Force
}
