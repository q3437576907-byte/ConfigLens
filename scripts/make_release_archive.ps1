$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$distRoot = Join-Path $projectRoot "dist"
$portableDirectory = Join-Path $distRoot "ConfigLens-Portable"
$archive = Join-Path $distRoot "ConfigLens-0.1.0-windows-x64-portable.zip"
$checksum = "$archive.sha256"

if (-not (Test-Path -LiteralPath (Join-Path $portableDirectory "ConfigLens.exe") -PathType Leaf)) {
    throw "The tested portable application is missing: $portableDirectory"
}
if (-not (Test-Path -LiteralPath (Join-Path $portableDirectory "ConfigLensPluginWorker.exe") -PathType Leaf)) {
    throw "The plugin worker is missing from the portable application."
}
if ((Test-Path -LiteralPath $archive) -or (Test-Path -LiteralPath $checksum)) {
    throw "A release archive or checksum already exists. Review it before creating another release artifact."
}

Compress-Archive -Path (Join-Path $portableDirectory "*") -DestinationPath $archive -CompressionLevel Optimal
$hash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
[System.IO.File]::WriteAllText($checksum, "$hash  $(Split-Path -Leaf $archive)`n", [System.Text.UTF8Encoding]::new($false))
Write-Host "Archive: $archive"
Write-Host "SHA256:  $hash"
Write-Host "Sidecar: $checksum"
