<#
Thin Windows launcher for the DLC port installer. It holds no install step: it finds (or sets up) a Python with the
pinned modules and starts scripts\install_dlc.py, which does everything (check, install, verify, restore, extras).
Without arguments the guided mode starts (install_dlc.py --wizard); any argument is passed on as it is, e.g.
    .\install.ps1 --game "D:\Steam\steamapps\common\Tomb Raider Underworld" --verify

Python: a Python 3.12 - 3.14 already on the PC (py launcher, python), else uv (pinned version, SHA-256 checked) installs
a private CPython 3.13. Either way the modules go into a private venv under %LOCALAPPDATA%\trudlcport (or
$env:TRU_INSTALLER_HOME), installed from scripts\requirements-installer.txt with pip --require-hashes. Nothing is
installed system-wide and no admin rights are needed. $env:TRU_PYTHON names a Python to use instead.
The read-only setup check (.\install.ps1 check [--game G] [--dlc D] [--json] [--lang de]) sets up nothing: without a
ready venv it runs scripts\tru_setup.py with any Python 3.8+ and names what is missing (modules, ffmpeg, encoders).
#>
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Work = if ($env:TRU_INSTALLER_HOME) { $env:TRU_INSTALLER_HOME } else { Join-Path $env:LOCALAPPDATA 'trudlcport' }
$Req = Join-Path $Root 'scripts\requirements-installer.txt'
$Installer = Join-Path $Root 'scripts\install_dlc.py'
$UvVersion = '0.13.10'
$UvSha256 = '297b3881fe1adfb922becc2c1613202abb41dc83ea5ff43d472aa087ca1f8683'    # uv-x86_64-pc-windows-msvc.zip
$UvPython = '3.13'

function Get-PyVersion([string[]]$Cmd) {
    # "3.13" of a Python command, or $null (the Microsoft Store stub and missing commands give $null)
    try {
        $exe = $Cmd[0]; $rest = @($Cmd | Select-Object -Skip 1)
        $out = & $exe @rest -c 'import sys; print(sys.version_info[0], sys.version_info[1], sep=chr(46))' 2>$null   # no double quotes: PowerShell 5.1 drops them in native arguments
        if ($LASTEXITCODE -eq 0 -and $out -match '^3\.(\d+)$') { return $out.Trim() }
    } catch { }
    return $null
}

function Find-Python([int]$MinMinor = 12, [int]$MaxMinor = 14) {
    $cands = @()
    if ($env:TRU_PYTHON) { $cands += ,@($env:TRU_PYTHON) }
    foreach ($v in '3.13', '3.12', '3.14') { $cands += ,@('py', "-$v") }
    foreach ($n in 'python', 'python3') {
        $c = Get-Command $n -ErrorAction SilentlyContinue
        if ($c -and $c.Source -notmatch '\\WindowsApps\\') { $cands += ,@($c.Source) }
    }
    if ($MinMinor -lt 12) { $cands += ,@('py', '-3') }
    foreach ($c in $cands) {
        $v = Get-PyVersion $c
        if ($v -and [int]($v.Split('.')[1]) -ge $MinMinor -and [int]($v.Split('.')[1]) -le $MaxMinor) { return ,$c }
    }
    return $null
}

function Get-Sha256Hex([string]$Path) {
    # .NET instead of Get-FileHash: Get-FileHash comes from a script module, which Windows PowerShell 5.1 cannot load
    # when it inherits the module path of PowerShell 7 ("Get-FileHash was not recognized", seen 2026-12-21)
    $Stream = [System.IO.File]::OpenRead($Path)
    $Sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        return (-join ($Sha.ComputeHash($Stream) | ForEach-Object { $_.ToString('x2') }))
    } finally {
        $Sha.Dispose(); $Stream.Dispose()
    }
}

function Expand-ZipFile([string]$Zip, [string]$Destination) {
    # .NET instead of Expand-Archive (same script-module reason); overwrites, refuses entries outside $Destination
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $Base = [System.IO.Path]::GetFullPath($Destination).TrimEnd('\') + '\'
    $Archive = [System.IO.Compression.ZipFile]::OpenRead($Zip)
    try {
        foreach ($Entry in $Archive.Entries) {
            if (!$Entry.Name) { continue }
            $Target = [System.IO.Path]::GetFullPath((Join-Path $Base $Entry.FullName))
            if (!$Target.StartsWith($Base, [System.StringComparison]::OrdinalIgnoreCase)) { throw "zip entry outside the folder: $($Entry.FullName)" }
            New-Item -ItemType Directory -Force ([System.IO.Path]::GetDirectoryName($Target)) | Out-Null
            [System.IO.Compression.ZipFileExtensions]::ExtractToFile($Entry, $Target, $true)
        }
    } finally {
        $Archive.Dispose()
    }
}

function Get-Uv {
    $dir = Join-Path $Work "uv-$UvVersion"
    $uv = Join-Path $dir 'uv.exe'
    if (Test-Path $uv) { return $uv }
    New-Item -ItemType Directory -Force $dir | Out-Null
    $zip = Join-Path $dir 'uv.zip'
    $url = "https://github.com/astral-sh/uv/releases/download/$UvVersion/uv-x86_64-pc-windows-msvc.zip"
    Write-Host "Downloading uv $UvVersion ($url)"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip
    $sha = Get-Sha256Hex $zip
    if ($sha -ne $UvSha256) { throw "uv download has SHA-256 $sha, expected ${UvSha256}: not used" }
    Expand-ZipFile $zip $dir
    if (-not (Test-Path $uv)) { throw "uv.exe not found in $zip" }
    return $uv
}

# one venv per requirements file content: a changed pin makes a new venv, an old one is left alone
$stamp = (Get-Sha256Hex $Req).Substring(0, 12)
$Venv = Join-Path $Work "venv-$stamp"
$VenvPy = Join-Path $Venv 'Scripts\python.exe'
$Ready = Join-Path $Venv '.trudlcport-ready'

function Test-Venv {
    # the marker alone is not enough: a venv whose modules are gone or broken (half-deleted folder, a moved Python)
    # is set up again. Imports the pinned modules of requirements-installer.txt.
    if (-not (Test-Path $Ready) -or -not (Test-Path $VenvPy)) { return $false }
    $Previous = $ErrorActionPreference; $ErrorActionPreference = 'Continue'   # stderr of a native command must not throw
    try {
        & $VenvPy -I -c 'import bsdiff4, numpy' 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    } finally {
        $ErrorActionPreference = $Previous
    }
}

function ConvertTo-NativeArgument([string]$Value) {
    # Windows PowerShell 5.1 (and 7.0 - 7.2, or $PSNativeCommandArgumentPassing = 'Legacy') puts quotes around an
    # argument with a space but escapes nothing inside it: a folder typed as "<game folder>\" reaches Python as
    # <game folder>" and the arguments after it run into this one. Doubling the trailing backslashes keeps them.
    # A value with a quote in it comes from install.bat (powershell.exe -File already split "...\" that way): left
    # as it is, Python gets the same split as before (install_dlc.py / tru_setup.py then report it clearly).
    $Modern = $PSVersionTable.PSVersion -ge [version]'7.3' -and $PSNativeCommandArgumentPassing -ne 'Legacy'
    if ($Modern -or $Value.Contains('"') -or $Value -notmatch '\s') { return $Value }
    return ($Value -replace '(\\+)$', '$1$1')
}

$argsOut = @($args)                     # an array even for one argument (a lone string would splat by character)
if ($argsOut.Count -eq 0) { $argsOut = @('--wizard') }

# the read-only setup check (check / games / processes) needs no modules: without a ready venv it runs with any
# Python 3.8+ as it is, like install.sh check, and nothing is set up or downloaded (the check then names what is
# missing: numpy, bsdiff4, ffmpeg, the encoders, with the vendor way)
if ($argsOut[0] -in @('check', 'games', 'processes') -and -not (Test-Venv)) {
    $py = Find-Python -MinMinor 8 -MaxMinor 99
    if (-not $py) {
        Write-Host 'No Python 3.8+ found for the setup check: install Python 3.13 (winget install Python.Python.3.13, or https://www.python.org/downloads/windows/) and start again; nothing was downloaded'
        exit 1
    }
    $exe = $py[0]; $rest = @($py | Select-Object -Skip 1)
    $checkArgs = @($argsOut | ForEach-Object { ConvertTo-NativeArgument $_ })
    & $exe @rest -I (Join-Path $Root 'scripts\tru_setup.py') @checkArgs
    exit $LASTEXITCODE
}

if (-not (Test-Venv)) {
    if (Test-Path $Ready) { Write-Host "The venv $Venv lacks its modules (bsdiff4, numpy): setting it up again" }
    if ($env:TRU_INSTALLER_NO_SETUP -eq '1') {   # tests: stop here instead of setting up (no download)
        Write-Host 'TRU_INSTALLER_NO_SETUP=1: the venv is not ready and is not set up now'; exit 3
    }
    New-Item -ItemType Directory -Force $Work | Out-Null
    $py = Find-Python
    $ok = $false
    if ($py) {
        Write-Host "Python $(Get-PyVersion $py) found ($($py -join ' ')): setting up $Venv"
        $exe = $py[0]; $rest = @($py | Select-Object -Skip 1)
        & $exe @rest -m venv $Venv
        if ($LASTEXITCODE -eq 0) {
            & $VenvPy -m pip install --disable-pip-version-check --no-input --require-hashes -r $Req
            $ok = ($LASTEXITCODE -eq 0)
        }
    }
    if (-not $ok) {
        Write-Host "No usable Python 3.12 - 3.14 (or its venv / pip failed): uv sets up a private Python $UvPython"
        $uv = Get-Uv
        $env:UV_PYTHON_INSTALL_DIR = Join-Path $Work 'python'
        & $uv python install --no-bin --no-registry $UvPython; if ($LASTEXITCODE) { throw 'uv python install failed' }
        & $uv venv --allow-existing --python $UvPython $Venv; if ($LASTEXITCODE) { throw 'uv venv failed' }
        & $uv pip install --python $VenvPy --require-hashes -r $Req; if ($LASTEXITCODE) { throw 'uv pip install failed' }
    }
    Set-Content -Path $Ready -Value $stamp -Encoding ascii
    if (-not (Test-Venv)) { throw "The venv $Venv was set up but bsdiff4 / numpy do not import: see the pip output above" }
}

# the first word picks another front end: gui = the window (scripts\tru_setup_gui.py), check / games / processes /
# build-copy = the setup check (scripts\tru_setup.py, read only except build-copy's own output folder)
if ($argsOut[0] -eq 'gui') {
    $Installer = Join-Path $Root 'scripts\tru_setup_gui.py'
    $argsOut = @($argsOut | Select-Object -Skip 1)
} elseif ($argsOut[0] -in @('check', 'games', 'processes', 'build-copy')) {
    $Installer = Join-Path $Root 'scripts\tru_setup.py'
}
$argsOut = @($argsOut | ForEach-Object { ConvertTo-NativeArgument $_ })
& $VenvPy -I $Installer @argsOut
exit $LASTEXITCODE
