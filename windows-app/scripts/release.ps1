# Release build of the Windows app (Phase 8).
#
#   .\scripts\release.ps1 -BackendUrl https://api.example.com
#   .\scripts\release.ps1 -BackendUrl https://api.example.com -CertThumbprint <SHA1 of your code-signing cert>
#
# 1. runs the tests  2. builds with the production server as the default (PyInstaller)
# 3. optionally signs the exe (signtool, certificate from your Windows certificate store)
# 4. zips dist\TeluguConnect into release\TeluguConnect-windows-<version>.zip
param(
    [Parameter(Mandatory = $true)][string]$BackendUrl,
    [string]$CertThumbprint = ""
)
# Native tools (pytest, PyInstaller) log to stderr; judge them by exit code, not by stderr output.
$ErrorActionPreference = "Continue"
Set-Location (Split-Path $PSScriptRoot -Parent) -ErrorAction Stop

$uri = $null
if (-not [Uri]::TryCreate($BackendUrl.Trim(), [UriKind]::Absolute, [ref]$uri) -or $uri.Scheme -ne "https" -or
    $uri.UserInfo -or $uri.Query -or $uri.Fragment) {
    throw "BackendUrl must be a plain https:// URL (no credentials, ? or #)."
}
$url = $BackendUrl.Trim().TrimEnd("/")
$py = ".\.venv\Scripts\python.exe"
$version = (& $py -c "import teluguconnect_desktop as t; print(t.__version__)").Trim()

& $py -m pytest
if ($LASTEXITCODE -ne 0) { throw "tests failed" }

$release = "teluguconnect_desktop\_release.py"
try {
    Set-Content -ErrorAction Stop -Path $release -Encoding utf8 -Value "DEFAULT_BACKEND = `"$url`"  # written by scripts/release.ps1"
    & .\.venv\Scripts\pyinstaller TeluguConnect.spec --noconfirm 2>&1 | ForEach-Object { "$_" } | Select-Object -Last 3
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
} finally {
    Remove-Item $release -ErrorAction SilentlyContinue   # never leave it in the source tree
}

$exe = "dist\TeluguConnect\TeluguConnect.exe"
if ($CertThumbprint) {
    $signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName | Select-Object -Last 1
    if (-not $signtool) { throw "signtool.exe not found (install the Windows SDK)" }
    & $signtool.FullName sign /sha1 $CertThumbprint /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 $exe
    if ($LASTEXITCODE -ne 0) { throw "signing failed" }
} else {
    Write-Warning "Not signed: Windows SmartScreen will warn users. Pass -CertThumbprint to sign."
}

New-Item -ItemType Directory -Force release | Out-Null
$zip = "release\TeluguConnect-windows-$version.zip"
Remove-Item $zip -ErrorAction SilentlyContinue
Compress-Archive -ErrorAction Stop -Path "dist\TeluguConnect\*" -DestinationPath $zip
Write-Host "`nRelease package: $(Resolve-Path $zip)`nDefault server: $url"
