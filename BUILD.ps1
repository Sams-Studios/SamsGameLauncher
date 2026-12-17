$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$releaseName = 'SamsGameLauncher-0.4.0-Integral'
$dist = Join-Path $root 'dist'
$zip = Join-Path $dist "$releaseName.zip"
$release = Join-Path (Join-Path $root 'releases') $releaseName

if ($env:OS -ne 'Windows_NT') { throw 'La compilación del EXE requiere Windows.' }
if ([Environment]::Is64BitOperatingSystem -eq $false -or
    [Environment]::Is64BitProcess -eq $false) {
    throw 'La compilación debe ejecutarse desde Python/PowerShell x64.'
}
if ((Get-Command python -ErrorAction SilentlyContinue) -eq $null) {
    throw 'No se encuentra Python en PATH. Active su entorno Python 3.12 e inténtelo de nuevo.'
}
$pythonVersion = & python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
if ($LASTEXITCODE -ne 0 -or $pythonVersion.Trim() -ne '3.12') {
    throw "Se requiere Python 3.12; se detectó $pythonVersion."
}
& python -c "import PySide6, PyInstaller"
if ($LASTEXITCODE -ne 0) {
    throw 'Faltan dependencias. Instale requirements-dev.txt en un entorno virtual local.'
}
if ((Test-Path -LiteralPath $zip) -or (Test-Path -LiteralPath "$zip.sha256")) {
    throw "No se sobrescribe una entrega existente: $zip"
}
if (Test-Path -LiteralPath $release) { throw "No se sobrescribe una entrega existente: $release" }

$buildId = [Guid]::NewGuid().ToString('N')
$work = Join-Path (Join-Path $root 'build') $buildId
$stagedExe = Join-Path (Join-Path $work 'dist') 'SamsGameLauncher.exe'
New-Item -ItemType Directory -Path $work -Force | Out-Null
New-Item -ItemType Directory -Path $dist -Force | Out-Null

& python -m PyInstaller --noconfirm --onefile --windowed `
    --name 'SamsGameLauncher' `
    --distpath (Join-Path $work 'dist') `
    --workpath (Join-Path $work 'work') `
    --specpath $work `
    (Join-Path $root 'main.py')
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $stagedExe)) {
    throw 'PyInstaller no pudo generar el ejecutable.'
}

$bundle = Join-Path $work $releaseName
New-Item -ItemType Directory -Path $bundle | Out-Null
Copy-Item -LiteralPath $stagedExe -Destination (Join-Path $bundle 'SamsGameLauncher.exe')
foreach ($item in @('README.md', 'MANUAL_ES.md', 'CHANGELOG.md',
                    'README_ES.md', 'INFORME_VALIDACION.md', 'requirements.txt',
                    'requirements-dev.txt', 'BUILD.ps1', '.gitignore',
                    'main.py', 'sams_launcher', 'tests', 'examples')) {
    Copy-Item -LiteralPath (Join-Path $root $item) -Destination $bundle -Recurse
}
Get-ChildItem -LiteralPath $bundle -Directory -Filter '__pycache__' -Recurse |
    ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force }
New-Item -ItemType Directory -Path (Split-Path -Parent $release) -Force | Out-Null
Move-Item -LiteralPath $bundle -Destination $release
Compress-Archive -Path (Join-Path $release '*') -DestinationPath $zip
$hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
Set-Content -LiteralPath "$zip.sha256" -Value "$hash  $([IO.Path]::GetFileName($zip))" -Encoding ascii
Write-Output "Entrega: $zip"
Write-Output "SHA-256: $hash"
