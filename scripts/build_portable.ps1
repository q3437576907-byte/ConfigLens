param(
    [string]$Python = ".\.venv\Scripts\python.exe"
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$pythonCandidate = if ([System.IO.Path]::IsPathRooted($Python)) { $Python } else { Join-Path $projectRoot $Python }
$pythonPath = (Resolve-Path -LiteralPath $pythonCandidate).Path
$distRoot = Join-Path $projectRoot "dist"
$portableDirectory = Join-Path $distRoot "ConfigLens-Portable"

if (Test-Path -LiteralPath $portableDirectory) {
    throw "Portable output already exists. Move it aside or review it before rebuilding: $portableDirectory"
}

$probe = @'
import json,platform,struct,sys,PyInstaller
print(json.dumps({"version":list(sys.version_info[:3]),"bits":struct.calcsize("P")*8,"venv":sys.prefix != sys.base_prefix,"pyinstaller":PyInstaller.__version__}))
'@
$probeFile = Join-Path ([IO.Path]::GetTempPath()) ("configlens-probe-" + [guid]::NewGuid().ToString("N") + ".py")
try {
    [IO.File]::WriteAllText($probeFile, $probe, [Text.UTF8Encoding]::new($false))
    $probeText = & $pythonPath $probeFile
} finally {
    if (Test-Path -LiteralPath $probeFile) { [IO.File]::Delete($probeFile) }
}
if ($LASTEXITCODE -ne 0) { throw "Could not inspect the selected Python environment: $pythonPath" }
$environment = $probeText | ConvertFrom-Json
if (-not $environment.venv) { throw "The build interpreter must be a virtual environment. System Python is not accepted: $pythonPath" }
if ($environment.bits -ne 64) { throw "The Windows release requires a 64-bit Python environment." }
if ($environment.version[0] -ne 3 -or $environment.version[1] -lt 14) { throw "The release build requires Python 3.14 or later." }
if ([version]$environment.pyinstaller -lt [version]"6.15") { throw "PyInstaller 6.15 or later is required for Python 3.14; found $($environment.pyinstaller)." }

$runTag = Get-Date -Format "yyyyMMdd-HHmmss-fff"
$buildRoot = Join-Path $projectRoot "build\portable-release-$runTag"
$guiDist = Join-Path $buildRoot "gui-dist"
$guiWork = Join-Path $buildRoot "gui-work"
$guiSpec = Join-Path $buildRoot "gui-spec"
$workerDist = Join-Path $buildRoot "worker-dist"
$workerWork = Join-Path $buildRoot "worker-work"
$workerSpec = Join-Path $buildRoot "worker-spec"
$assembled = Join-Path $buildRoot "ConfigLens-Portable"
$officialData = (Join-Path $projectRoot "official_plugins") + ";official_plugins"

New-Item -ItemType Directory -Path $buildRoot,$distRoot -Force | Out-Null
Push-Location $projectRoot
try {
    $guiArgs = @(
        "-m", "PyInstaller", "--noconfirm", "--windowed", "--name", "ConfigLens",
        "--paths", (Join-Path $projectRoot "src"),
        "--add-data", $officialData,
        "--distpath", $guiDist,
        "--workpath", $guiWork,
        "--specpath", $guiSpec,
        "src/configlens/main.py"
    )
    & $pythonPath @guiArgs
    if ($LASTEXITCODE -ne 0) { throw "ConfigLens GUI build failed with exit code $LASTEXITCODE" }

    $workerArgs = @(
        "-m", "PyInstaller", "--noconfirm", "--onefile", "--name", "ConfigLensPluginWorker",
        "--paths", (Join-Path $projectRoot "src"),
        "--collect-all", "yaml",
        "--distpath", $workerDist,
        "--workpath", $workerWork,
        "--specpath", $workerSpec,
        "src/configlens/plugin_worker.py"
    )
    & $pythonPath @workerArgs
    if ($LASTEXITCODE -ne 0) { throw "ConfigLens plugin worker build failed with exit code $LASTEXITCODE" }

    $guiFolder = Join-Path $guiDist "ConfigLens"
    $guiExecutable = Join-Path $guiFolder "ConfigLens.exe"
    $workerExecutable = Join-Path $workerDist "ConfigLensPluginWorker.exe"
    if (-not (Test-Path -LiteralPath $guiExecutable -PathType Leaf)) { throw "GUI executable is missing: $guiExecutable" }
    if (-not (Test-Path -LiteralPath $workerExecutable -PathType Leaf)) { throw "Plugin worker is missing: $workerExecutable" }

    New-Item -ItemType Directory -Path $assembled | Out-Null
    Get-ChildItem -LiteralPath $guiFolder -Force | ForEach-Object {
        Move-Item -LiteralPath $_.FullName -Destination $assembled
    }
    Move-Item -LiteralPath $workerExecutable -Destination $assembled
    foreach ($file in @("README.md", "LICENSE", "THIRD_PARTY_NOTICES.md")) {
        Copy-Item -LiteralPath (Join-Path $projectRoot $file) -Destination $assembled
    }
    $packageDocs = Join-Path $assembled "docs"
    New-Item -ItemType Directory -Path $packageDocs | Out-Null
    foreach ($file in @("INSTALL.md", "SECURITY.md")) {
        Copy-Item -LiteralPath (Join-Path $projectRoot "docs\$file") -Destination $packageDocs
    }
    Move-Item -LiteralPath $assembled -Destination $portableDirectory
} finally {
    Pop-Location
}

Write-Host "Python $($environment.version -join '.') ($($environment.bits)-bit), PyInstaller $($environment.pyinstaller)"
Write-Host "Portable folder created: $portableDirectory"
Write-Host "Run from any current directory with: `"$portableDirectory\ConfigLens.exe`""
