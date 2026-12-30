<#
.SYNOPSIS
    Troubleshooting report for Tomb Raider: Underworld with the DLC port: hardware, game folder, saves, crashes - one
    text report plus a zip to send. Read only.
.DESCRIPTION
    Collects what is usually asked first when the game does not start, crashes or looks wrong:
      System   Windows version, CPU and logical CPU count, RAM, graphics card and driver, display refresh rates, free
               space on the game drive
      Game     game folder (found in the Steam libraries or GOG, or -GameDir), tru.exe md5 = original exe or exe chain
               stage, installed build of the port (from the install record), whether 32 or more logical CPUs are a problem
               for this exe, d3d9.dll wrapper, plugin loader and .asi plugins with version and md5, mods folder size, save
               folder (names, sizes, dates only - files are not opened), whether Windows keeps the game from saving
      Crashes  crash dumps of tru.exe (list; copies with -IncludeDumps), Windows events for tru.exe (application error /
               hang) and display driver resets of the last -Days days, whether Windows writes full dumps for tru.exe
      Frames   bonus while the game runs and ffmpeg is there (PATH, or the one the installer keeps in build\tools):
               -FpsSeconds of the game window recorded, the images
               that differ from the one before counted = real frames per second (overlays may show twice that), and the
               gaps between them = stutters. -FpsVideo measures a video of the game instead
    Nothing in the game folder, the saves or the registry is changed. The only change, and only with -Apply:
      -EnableCrashDumps   HKLM\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps\tru.exe: DumpType 2 (full),
                          DumpCount 5, DumpFolder %LOCALAPPDATA%\CrashDumps (needs an administrator PowerShell)
      -DisableCrashDumps  removes that key again
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File Get-TruDiagnosis.ps1
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File Get-TruDiagnosis.ps1 -GameDir '<your game folder>' -IncludeDumps
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File Get-TruDiagnosis.ps1 -FpsSeconds 60
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File Get-TruDiagnosis.ps1 -EnableCrashDumps -Apply
.NOTES
    2026-12-29  Saves: what keeps the game from saving (#272)
    2026-12-27  finds the ffmpeg of the installer
    2026-12-26  stutters, installed build of the port, original exe by name
    2026-12-17  finds the game when a Steam library is on a missing drive (#133)
    2026-12-13  first version
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$GameDir = '',
    [string]$OutDir = '',
    [ValidateRange(1, 365)][int]$Days = 30,
    [switch]$IncludeDumps,
    [ValidateRange(1, 20)][int]$DumpCount = 3,
    [string[]]$ExcludeName = @(),
    [string]$HashList = '',
    [switch]$NoZip,
    [switch]$SkipFps,
    [ValidateRange(5, 120)][int]$FpsSeconds = 15,
    [string]$FpsVideo = '',
    [switch]$EnableCrashDumps,
    [switch]$DisableCrashDumps,
    [switch]$Apply,
    [switch]$Trace
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($Trace) {
    Set-PSDebug -Trace 1
}
[System.Threading.Thread]::CurrentThread.CurrentCulture = [System.Globalization.CultureInfo]::InvariantCulture

$LocalDumpsKey = 'HKLM:\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps\tru.exe'
# md5 of tru.exe -> what it is; more from -HashList (tab separated: md5, name), e.g. the exe hash list of the port.
# A new stage adds its row here with number and name only: players get this file together with the stage, so a word
# like "proposed" would be wrong for them. Get-ExeStage reads "original" and the stage number from these texts.
$KnownExe = @{
    'b36da327a320eab8b5c8464b27685840' = 'original Steam tru.exe (v1.1)'
    '76b4da2fd9178299065bb83412f324ef' = 'original GOG tru.exe'
    '56d1ce2dffa62f16354063da2df44d5a' = 'original tru.exe, unlocked with Steamless (the file the port patches)'
    '817b2ddc362bb9adc85177b892589704' = 'exe chain stage 49 (mission)'
    '31e73fc7ce89edb1233c24658ef6aa69' = 'exe chain stage 50 (continue)'
    '6751d4f8532d387b5da06d10d5912eea' = 'exe chain stage 51 (threadcap)'
    'c2b13f5faef10b10eae89ae202085c47' = 'exe chain stage 52 (veincam)'
    '7f81a6290b3a95c52a8390261ccac922' = 'exe chain stage 53 (heap512)'
    '6d3a3a2a4997ba9f9a5d59c005d6ca5e' = 'exe chain stage 54 (animcap)'
    'd65cfb6295763611d09e2ce53b6b0797' = 'exe chain stage 55 (releasewalk)'
    'b1b592f5603fd872095443edb3bd6e66' = 'exe chain stage 56 (approach)'
    'c1f8684555ab4ed9efdf9a43d92fb500' = 'exe chain stage 57 (grenade)'
    'ddc07aaaee3b2d6e8ed6fb301e845245' = 'exe chain stage 58 (slowcam)'
    '628efba8a08a7fcea0c4522d683eb177' = 'exe chain stage 59 (shadowbar)'
    '9d12a21dca2d0637cf2832ad54c4e3e6' = 'exe chain stage 60 (startguard)'
    '318e5595aa0bcb578ffb219e033621ca' = 'exe chain stage 61 (nodiag)'
    '074981bd0556ba1fc59d1fbfc68cb049' = 'exe chain stage 62 (notify)'
    '71ec42c5bb51b752e9beb8f283b796eb' = 'exe chain stage 63 (veinreach)'
    'e711d27e40da9c44751def1575585a67' = 'exe chain stage 64 (shadowshot)'
    '96c66d2cae9450538407da10d0eacbe8' = 'exe chain stage 65 (shadowcam)'
    '4ccbee9f10308d04c47b2910863d63e6' = 'exe chain stage 66 (lightorder)'
}
# the first stage that starts on PCs with 32 or more logical CPUs (threadcap); every later stage keeps it
$ThreadFixStage = 51
# first 8 characters of the build id in the install record -> what it is; only published states. A state between two
# releases gets a text that stays true when it becomes one; then its row can take the name of the release
$InstallRecord = 'trudlcport_install.json'
$KnownBuild = @{
    'e4a80f45' = 'release candidate RC1'
    'f25e1ab3' = 'newer than release candidate RC1 (exe chain stage 62)'
    '1d19c144' = 'newer than release candidate RC1 (B362, exe chain stage 62)'
    '8e51e86e' = 'release candidate RC2, first version (B363; the pistols sound wrong after Lara''s Shadow, #276)'
    'fc5b4059' = 'release candidate RC2'
    '4c7dcb99' = 'newer than release candidate RC2 (exe chain stage 65)'
    '1f221d33' = 'newer than release candidate RC2 (exe chain stage 66)'
}
# a gap between two images longer than this counts as a stutter, a hole in the recording longer than this is no gap
$GapLimitMs = 50
$LongGapLimitMs = 100

$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
if (!$OutDir) {
    $OutDir = Join-Path ([System.IO.Path]::GetTempPath()) ('TruDiagnosis_' + $Stamp)
}
$null = New-Item -ItemType Directory -Force -Path $OutDir
$script:LogFile = Join-Path $OutDir ('Get-TruDiagnosis_{0}.log' -f $Stamp)
$script:Report = New-Object System.Collections.Generic.List[string]
$script:Warnings = New-Object System.Collections.Generic.List[string]

function Hide-UserFolder {
    # report and log are meant to be sent: no Windows user name in paths, also not in the short form (NAMEXX~1) of the temp folder
    param([string]$Text)
    if ($env:USERPROFILE) {
        $Text = $Text -replace [regex]::Escape($env:USERPROFILE), '%USERPROFILE%'
    }
    return $Text -replace '[A-Za-z]:[\\/]Users[\\/][^\\/:*?"<>|]+', '%USERPROFILE%'
}

function Write-Log {
    param([string]$Message)
    $Line = '{0} {1}' -f (Get-Date -Format 'HH:mm:ss'), (Hide-UserFolder $Message)
    Add-Content -LiteralPath $script:LogFile -Value $Line -Encoding UTF8
    Write-Verbose $Line
}

function Add-Line {
    param([string]$Text = '')
    $Text = Hide-UserFolder $Text
    $script:Report.Add($Text)
    Write-Host $Text
}

function Add-Warning {
    param([string]$Text)
    $script:Warnings.Add($Text)
    Add-Line ('  [!] ' + $Text)
}

function Invoke-Section {
    param([string]$Title, [scriptblock]$Body)
    Add-Line ''
    Add-Line ('== ' + $Title + ' ==')
    Write-Log "section $Title"
    try {
        & $Body
    } catch {
        Add-Line ('  (section failed: ' + $_.Exception.Message + ')')
        Write-Log ("section $Title failed: " + $_.Exception.Message)
    }
}

function Test-Excluded {
    param([string]$Name)
    foreach ($Pattern in $ExcludeName) {
        if ($Name -like $Pattern) {
            return $true
        }
    }
    return $false
}

function Get-Md5 {
    param([string]$Path)
    return (Get-FileHash -Algorithm MD5 -LiteralPath $Path).Hash.ToLowerInvariant()
}

function Format-Bytes {
    param([double]$Bytes)
    if ($Bytes -ge 1GB) {
        return '{0:N1} GB' -f ($Bytes / 1GB)
    }
    return '{0:N0} MB' -f ($Bytes / 1MB)
}

function Get-RegistryValue {
    param([string]$Key, [string]$Name)
    $Item = Get-ItemProperty -LiteralPath $Key -ErrorAction SilentlyContinue
    if (!$Item -or !$Item.PSObject.Properties[$Name]) {
        return ''
    }
    return [string]$Item.$Name
}

function Get-SteamPath {
    $Candidates = @(
        (Get-RegistryValue -Key 'HKCU:\Software\Valve\Steam' -Name 'SteamPath'),
        (Get-RegistryValue -Key 'HKLM:\SOFTWARE\WOW6432Node\Valve\Steam' -Name 'InstallPath'))
    return [string]($Candidates | Where-Object { $_ } | Select-Object -First 1)
}

function Get-SteamLibraryFolders {
    $SteamPath = Get-SteamPath
    if (!$SteamPath) {
        return @()
    }
    $Folders = New-Object System.Collections.Generic.List[string]
    $Folders.Add(($SteamPath -replace '/', '\'))
    $Vdf = Join-Path $SteamPath 'steamapps\libraryfolders.vdf'
    if (!(Test-Path -LiteralPath $Vdf)) {
        return @($Folders)
    }
    foreach ($Match in [regex]::Matches((Get-Content -LiteralPath $Vdf -Raw), '"path"\s+"([^"]+)"')) {
        $Folders.Add(($Match.Groups[1].Value -replace '\\\\', '\'))
    }
    return @($Folders | Select-Object -Unique)
}

function Get-GogGameFolders {
    $Keys = @('HKLM:\SOFTWARE\WOW6432Node\GOG.com\Games', 'HKLM:\SOFTWARE\GOG.com\Games')
    $Games = @($Keys | ForEach-Object { Get-ChildItem -LiteralPath $_ -ErrorAction SilentlyContinue })
    return @($Games | ForEach-Object { Get-RegistryValue -Key $_.PSPath -Name 'path' } | Where-Object { $_ })
}

function Find-GameDir {
    if ($GameDir) {
        return $GameDir
    }
    # Path.Combine, not Join-Path: Join-Path fails on a library entry whose drive is gone (unplugged disk)
    $SteamCandidates = @(Get-SteamLibraryFolders | ForEach-Object { [System.IO.Path]::Combine($_, 'steamapps\common\Tomb Raider Underworld') })
    $Candidates = $SteamCandidates + @(Get-GogGameFolders)
    $Found = $Candidates | Where-Object { Test-Path -LiteralPath ([System.IO.Path]::Combine($_, 'tru.exe')) } | Select-Object -First 1
    if (!$Found) {
        return ''
    }
    return [string]$Found
}

function Get-HashListPath {
    if ($HashList) {
        return $HashList
    }
    # the exe hash list of the repository this script sits in (tools\win_diag -> docs\data)
    return Join-Path $PSScriptRoot '..\..\docs\data\exe_hash_list.tsv'
}

function Get-HashLabel {
    param([string[]]$Parts)
    if ($Parts[1] -match '^\d') {
        return 'exe chain stage ' + $Parts[1]
    }
    if ($Parts.Count -ge 7 -and $Parts[1] -eq 'mask') {
        $StageExe = 'stage exe'
        if ($KnownExe.ContainsKey($Parts[5])) {
            $StageExe = $KnownExe[$Parts[5]]
        }
        return '{0} with a changed mask word: {1}' -f $StageExe, $Parts[6]
    }
    if ($Parts.Count -ge 8 -and $Parts[1] -eq 'input') {
        return 'original exe: ' + $Parts[7]
    }
    return $Parts[1]
}

function Get-ExeStage {
    # number of the exe chain stage, 0 = an original exe, -1 = not known
    param([string]$Md5)
    if (!$KnownExe.ContainsKey($Md5)) {
        return -1
    }
    if ($KnownExe[$Md5] -like 'original *') {
        return 0
    }
    if ($KnownExe[$Md5] -match '^exe chain stage (\d+)') {
        return [int]$Matches[1]
    }
    return -1
}

function Read-HashList {
    $Path = Get-HashListPath
    if (!(Test-Path -LiteralPath $Path)) {
        if ($HashList) {
            Add-Warning "hash list not found: $HashList"
        }
        return
    }
    foreach ($Row in Get-Content -LiteralPath $Path) {
        $Parts = @($Row -split "`t")
        if ($Parts.Count -lt 2 -or $Parts[0] -notmatch '^[0-9a-fA-F]{32}$') {
            continue
        }
        $Md5 = $Parts[0].ToLowerInvariant()
        if ($KnownExe.ContainsKey($Md5)) {
            continue
        }
        $KnownExe[$Md5] = Get-HashLabel -Parts $Parts
    }
    Write-Log ('hash list {0}: {1} md5 known' -f $Path, $KnownExe.Count)
}

function Write-SystemSection {
    $Os = Get-CimInstance Win32_OperatingSystem
    Add-Line ('  Windows      {0} {1} (build {2}), {3}' -f $Os.Caption, $Os.Version, $Os.BuildNumber, $Os.OSArchitecture)
    foreach ($Cpu in @(Get-CimInstance Win32_Processor)) {
        Add-Line ('  CPU          {0} - {1} cores, {2} logical CPUs' -f $Cpu.Name.Trim(), $Cpu.NumberOfCores, $Cpu.NumberOfLogicalProcessors)
    }
    Add-Line ('  RAM          {0}' -f (Format-Bytes ([double]$Os.TotalVisibleMemorySize * 1KB)))
    foreach ($Gpu in @(Get-CimInstance Win32_VideoController)) {
        Add-Line ('  GPU          {0} - driver {1}, {2}' -f $Gpu.Name, (Format-GpuDriver $Gpu), (Format-GpuMode $Gpu))
    }
}

function Format-GpuDriver {
    param($Gpu)
    $Version = [string]$Gpu.DriverVersion
    if (!$Version) {
        $Version = '?'
    }
    if (!$Gpu.DriverDate) {
        return $Version
    }
    return '{0} ({1})' -f $Version, $Gpu.DriverDate.ToString('yyyy-MM-dd')
}

function Format-GpuMode {
    param($Gpu)
    # WMI reports no mode for an adapter without a display attached (the dedicated GPU of a hybrid-graphics laptop
    # renders for the integrated one, which drives the screen)
    if (!$Gpu.CurrentHorizontalResolution -or !$Gpu.CurrentVerticalResolution) {
        return 'no display mode from WMI (no screen attached to this adapter, e.g. hybrid graphics)'
    }
    $Mode = '{0}x{1}' -f $Gpu.CurrentHorizontalResolution, $Gpu.CurrentVerticalResolution
    if (!$Gpu.CurrentRefreshRate) {
        return $Mode
    }
    return '{0} at {1} Hz' -f $Mode, $Gpu.CurrentRefreshRate
}

function Write-GameSection {
    param([string]$Dir)
    if (!$Dir) {
        Add-Warning 'game folder not found (Steam libraries, GOG) - pass -GameDir'
        Write-ThreadLine -Stage -1
        return
    }
    Add-Line "  folder       $Dir"
    Write-FreeSpaceLine -Dir $Dir
    $Exe = Join-Path $Dir 'tru.exe'
    if (!(Test-Path -LiteralPath $Exe)) {
        Add-Warning 'tru.exe missing in the game folder'
        Write-ThreadLine -Stage -1
        return
    }
    $Md5 = Get-Md5 $Exe
    $Stage = Get-ExeStage -Md5 $Md5
    Write-ExeLine -Md5 $Md5
    Write-BuildLine -Dir $Dir
    Write-OriginalExeLine -Dir $Dir -Stage $Stage
    Write-ThreadLine -Stage $Stage
    Write-WrapperLines -Dir $Dir
    Write-PluginLines -Dir $Dir
    Write-ModsLine -Dir $Dir
}

function Write-FreeSpaceLine {
    param([string]$Dir)
    $Drive = Get-PSDrive -Name $Dir.Substring(0, 1) -ErrorAction SilentlyContinue
    if (!$Drive) {
        return
    }
    Add-Line ('  free space   {0} on {1}:' -f (Format-Bytes $Drive.Free), $Drive.Name)
}

function Write-ExeLine {
    param([string]$Md5)
    $What = 'unknown (not in the list; newer list: docs\data\exe_hash_list.tsv of the port on GitHub, pass it with -HashList)'
    if ($KnownExe.ContainsKey($Md5)) {
        $What = $KnownExe[$Md5]
    }
    Add-Line "  tru.exe      $Md5 = $What"
}

function Get-BuildText {
    param([string]$Path)
    try {
        $Record = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
    } catch {
        Write-Log "install record: $($_.Exception.Message)"
        return "$InstallRecord is there but cannot be read"
    }
    $Fields = @{ build = '?'; build_id = '' }
    foreach ($Name in @('build', 'build_id')) {
        if ($Record -and $Record.PSObject.Properties[$Name] -and $Record.$Name) {
            $Fields[$Name] = [string]$Record.$Name
        }
    }
    if (!$Fields.build_id) {
        return '{0} (no build id: written by an older installer)' -f $Fields.build
    }
    $Id = $Fields.build_id.Substring(0, [Math]::Min(8, $Fields.build_id.Length)).ToLowerInvariant()
    $What = 'not a build this script knows'
    if ($KnownBuild.ContainsKey($Id)) {
        $What = $KnownBuild[$Id]
    }
    return '{0} (id {1}) = {2}' -f $Fields.build, $Id, $What
}

function Write-BuildLine {
    param([string]$Dir)
    $Path = Join-Path $Dir $InstallRecord
    if (!(Test-Path -LiteralPath $Path)) {
        Add-Line "  port build   no install record ($InstallRecord): not installed with the installer of the port, or taken out again"
        return
    }
    Add-Line ('  port build   ' + (Get-BuildText -Path $Path))
}

function Write-OriginalExeLine {
    param([string]$Dir, [int]$Stage)
    if ($Stage -ne 0) {
        return
    }
    if (Test-Path -LiteralPath (Join-Path $Dir $InstallRecord)) {
        Add-Warning ('the port was installed here, but tru.exe is an original one, without the fixes of the port ' +
            '(a file check of Steam or GOG puts it back): run the installer again')
        return
    }
    Add-Warning 'tru.exe is an original one: the port is not installed in this folder'
}

function Write-ThreadLine {
    param([int]$Stage)
    $Logical = [Environment]::ProcessorCount
    if ($Logical -lt 32) {
        return
    }
    if ($Stage -ge $ThreadFixStage) {
        Add-Line "  threads      $Logical logical CPUs: fine, this exe starts with 32 or more (since exe chain stage $ThreadFixStage)"
        return
    }
    $Workaround = 'start "" /affinity FFFF tru.exe'
    if ($Stage -lt 0) {
        Add-Line ("  threads      $Logical logical CPUs: an exe without the fix of exe chain stage $ThreadFixStage crashes at start " +
            "with 32 or more; if the game does not start, try: $Workaround")
        return
    }
    Add-Warning ("$Logical logical CPUs: this exe crashes at start with 32 or more; the tru.exe of the port has the fix " +
        "(since exe chain stage $ThreadFixStage), or start with: $Workaround")
}

function Write-WrapperLines {
    param([string]$Dir)
    $Names = @('d3d9.dll', 'dinput8.dll', 'binkw32.dll', 'dxgi.dll', 'd3d11.dll', 'dgVoodoo.conf', 'dxvk.conf')
    $Present = @($Names | Where-Object { Test-Path -LiteralPath (Join-Path $Dir $_) })
    foreach ($Name in $Present) {
        $Path = Join-Path $Dir $Name
        $Info = (Get-Item -LiteralPath $Path).VersionInfo
        $Label = (@($Info.ProductName, $Info.FileDescription, $Info.FileVersion) | Where-Object { $_ }) -join ' | '
        Add-Line ('  {0,-12} {1} {2}' -f $Name, (Get-Md5 $Path), $Label)
    }
}

function Write-PluginLines {
    param([string]$Dir)
    $Folders = @($Dir, (Join-Path $Dir 'scripts'))
    $Plugins = @($Folders | ForEach-Object { Get-ChildItem -LiteralPath $_ -Filter '*.asi' -File -ErrorAction SilentlyContinue } |
            Where-Object { !(Test-Excluded $_.Name) })
    if ($Plugins.Count -eq 0) {
        Add-Line '  plugin       none (.asi in the game folder or scripts\)'
        return
    }
    foreach ($Plugin in $Plugins) {
        Add-Line ('  plugin       {0,-28} {1} {2}' -f $Plugin.Name, (Get-Md5 $Plugin.FullName), $Plugin.LastWriteTime.ToString('yyyy-MM-dd HH:mm'))
    }
}

function Write-ModsLine {
    param([string]$Dir)
    $Mods = Join-Path $Dir 'mods'
    if (!(Test-Path -LiteralPath $Mods)) {
        return
    }
    $Files = @(Get-ChildItem -LiteralPath $Mods -Recurse -File -ErrorAction SilentlyContinue)
    $Size = ($Files | Measure-Object -Property Length -Sum).Sum
    Add-Line ('  mods\        {0} files, {1}' -f $Files.Count, (Format-Bytes ([double]$Size)))
}

function Write-SavesSection {
    $Dir = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Eidos\Tomb Raider - Underworld'
    if (!(Test-Path -LiteralPath $Dir)) {
        Add-Line "  no save folder at $Dir"
        Write-SaveBlockLines -Dir $Dir
        return
    }
    Add-Line "  folder       $Dir"
    # names, sizes and dates only: never open the files (cloud placeholders would be downloaded)
    foreach ($File in @(Get-ChildItem -LiteralPath $Dir -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)) {
        $ReadOnlyNote = ''
        if ($File.IsReadOnly) {
            $ReadOnlyNote = '  (write-protected)'
        }
        Add-Line ('  {0,-28} {1,10:N0} B  {2}{3}{4}' -f $File.Name, $File.Length, $File.LastWriteTime.ToString('yyyy-MM-dd HH:mm'), $ReadOnlyNote,
            (Get-CloudNote $File))
        # the game writes this one by itself; another write-protected save only cannot be saved over
        if ($File.IsReadOnly -and $File.Name -eq 'Autosave.TRUSave') {
            Add-Warning 'Autosave.TRUSave is write-protected, the game cannot save: Properties > take the tick off "Read-only"'
        }
    }
    Write-SaveBlockLines -Dir $Dir
}

function Write-SaveBlockLines {
    # what can keep the game from writing its saves; nothing is written to try it
    param([string]$Dir)
    if ($env:OneDrive -and $Dir.StartsWith($env:OneDrive + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
        Add-Line '  the documents folder is in OneDrive'
    }
    $OtherAntivirus = @(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction SilentlyContinue |
        Where-Object { $_.displayName -notmatch '^(Windows|Microsoft) Defender' } | ForEach-Object { $_.displayName } | Select-Object -Unique)
    if ($OtherAntivirus.Count) {
        Add-Line ('  other antivirus: {0} (it may protect the documents folder, too)' -f ($OtherAntivirus -join ', '))
    }
    $State = Get-FolderProtection
    Add-Line ('  Windows "Controlled folder access": {0}' -f $State)
    $Blocked = @(Get-BlockedWrites)
    if ($Blocked.Count) {
        Add-Warning ('Windows kept tru.exe from writing {0} time(s) in {1} days, last {2}: allow tru.exe under Controlled folder access' -f
            $Blocked.Count, $Days, $Blocked[0].TimeCreated.ToString('yyyy-MM-dd HH:mm'))
    } elseif ($State -eq 'on') {
        Add-Warning 'Controlled folder access is on: when the game cannot save, allow tru.exe there'
    }
    Add-Line '  This report cannot see every write protection. When the game cannot save: try to create a text file in the save folder'
}

function Get-FolderProtection {
    # with another antivirus Defender may be off, then the call fails or has no value
    try {
        $Value = [int](Get-MpPreference -ErrorAction Stop).EnableControlledFolderAccess
    } catch {
        return 'not known (Windows Defender gives no answer)'
    }
    $Names = @{ 0 = 'off'; 1 = 'on'; 2 = 'only recorded, blocks nothing'; 3 = 'only for disk sectors'; 4 = 'only recorded, blocks nothing' }
    if ($Names.ContainsKey($Value)) {
        return $Names[$Value]
    }
    return "value $Value"
}

function Get-BlockedWrites {
    # Defender event 1123 = a program was stopped by Controlled folder access; its field 8 is the program
    $Filter = @{ LogName = 'Microsoft-Windows-Windows Defender/Operational'; Id = 1123; StartTime = (Get-Date).AddDays(-$Days) }
    return @(Get-WinEvent -FilterHashtable $Filter -ErrorAction SilentlyContinue |
        Where-Object { $_.Properties.Count -gt 7 -and [string]$_.Properties[7].Value -match '(^|\\)tru\.exe$' })
}

function Get-CloudNote {
    param([System.IO.FileInfo]$File)
    # Offline (0x1000) or RecallOnDataAccess (0x400000, OneDrive files on demand)
    if (([int]$File.Attributes -band 0x401000) -eq 0) {
        return ''
    }
    return '  (cloud placeholder, not on this PC)'
}

function Write-CrashSection {
    $Since = (Get-Date).AddDays(-$Days)
    Write-DumpLines
    Write-FullDumpLine
    Write-AppEventLines -Since $Since
    Write-DriverResetLines -Since $Since
}

function Write-DumpLines {
    $DumpDir = Join-Path $env:LOCALAPPDATA 'CrashDumps'
    $Dumps = @(Get-ChildItem -LiteralPath $DumpDir -Filter 'tru.exe*.dmp' -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)
    Add-Line ('  crash dumps  {0} in {1}' -f $Dumps.Count, $DumpDir)
    foreach ($Dump in ($Dumps | Select-Object -First $DumpCount)) {
        Add-Line ('    {0}  {1}  {2}' -f $Dump.LastWriteTime.ToString('yyyy-MM-dd HH:mm'), (Format-Bytes $Dump.Length), $Dump.Name)
        Copy-DumpToReport -Dump $Dump
    }
}

function Copy-DumpToReport {
    param([System.IO.FileInfo]$Dump)
    if (!$IncludeDumps) {
        return
    }
    Copy-Item -LiteralPath $Dump.FullName -Destination (Join-Path $OutDir $Dump.Name)
}

function Write-FullDumpLine {
    $Local = Get-ItemProperty -LiteralPath $LocalDumpsKey -ErrorAction SilentlyContinue
    if (!$Local) {
        Add-Line '  full dumps   off (Windows keeps only small reports; -EnableCrashDumps -Apply turns them on)'
        return
    }
    Add-Line ('  full dumps   on for tru.exe (DumpType {0})' -f $Local.DumpType)
}

function Get-EventFault {
    param([System.Diagnostics.Eventing.Reader.EventRecord]$LogEvent)
    $Fault = ''
    if ($LogEvent.Message -match '(?m)(Faulting module name|Name des fehlerhaften Moduls):\s*([^,\r\n]+)') {
        $Fault = ' module ' + $Matches[2].Trim()
    }
    if ($LogEvent.Message -match '(?m)(Exception code|Ausnahmecode):\s*(0x[0-9a-fA-F]+)') {
        $Fault += ' code ' + $Matches[2]
    }
    return $Fault
}

function Write-AppEventLines {
    param([datetime]$Since)
    $Filter = @{ LogName = 'Application'; Id = 1000, 1002; StartTime = $Since }
    $AppEvents = @(Get-WinEvent -FilterHashtable $Filter -ErrorAction SilentlyContinue | Where-Object { $_.Message -match 'tru\.exe' })
    Add-Line ('  tru.exe events (application error 1000 / hang 1002) in {0} days: {1}' -f $Days, $AppEvents.Count)
    foreach ($LogEvent in ($AppEvents | Select-Object -First 10)) {
        Add-Line ('    {0}  id {1}{2}' -f $LogEvent.TimeCreated.ToString('yyyy-MM-dd HH:mm'), $LogEvent.Id, (Get-EventFault $LogEvent))
    }
}

function Write-DriverResetLines {
    param([datetime]$Since)
    $Filter = @{ LogName = 'System'; Id = 4101; StartTime = $Since }
    $DriverResets = @(Get-WinEvent -FilterHashtable $Filter -ErrorAction SilentlyContinue)
    Add-Line ('  display driver resets (event 4101) in {0} days: {1}' -f $Days, $DriverResets.Count)
    foreach ($LogEvent in ($DriverResets | Select-Object -First 5)) {
        Add-Line ('    {0}' -f $LogEvent.TimeCreated.ToString('yyyy-MM-dd HH:mm'))
    }
}

function Get-ImageTimes {
    # ffmpeg's framecrc list: one line per image "0, dts, pts, duration, size, checksum", in units of the line "#tb 0: 1/60"
    param([string]$ListFile)
    $TimeBase = 0.0
    $Times = New-Object System.Collections.Generic.List[double]
    foreach ($Line in [System.IO.File]::ReadAllLines($ListFile)) {
        if ($Line -match '^#tb 0:\s*(\d+)/(\d+)') {
            $TimeBase = [double]$Matches[1] / [double]$Matches[2]
            continue
        }
        if ($Line -match '^0,\s*-?\d+,\s*(-?\d+),') {
            $Times.Add([double]$Matches[1] * $TimeBase)
        }
    }
    return , $Times.ToArray()
}

function Get-HoleTime {
    # ms between the recorded images First .. Last in which the recording itself had no image for more than the limit
    param([double[]]$Recorded, [int]$First, [int]$Last)
    $Sum = 0.0
    for ($Image = $First + 1; $Image -le $Last; $Image++) {
        $Step = [Math]::Round(1000 * ($Recorded[$Image] - $Recorded[$Image - 1]), 1)
        if ($Step -gt $GapLimitMs) {
            $Sum += $Step
        }
    }
    return $Sum
}

function Get-FrameGaps {
    # one entry per new image: how long it stayed. The last one stays to the end of the recording, or a game that stands
    # still at the end would not be seen. Holes of the recording are taken off: nobody saw what the game did then
    param([double[]]$Recorded, [double[]]$New)
    $First = 0
    for ($Image = 0; $Image -lt $New.Count; $Image++) {
        $End = $Recorded[-1]
        if ($Image + 1 -lt $New.Count) {
            $End = $New[$Image + 1]
        }
        $Last = $First
        while ($Last + 1 -lt $Recorded.Count -and $Recorded[$Last] -lt $End) {
            $Last++
        }
        $Length = 1000 * ($End - $New[$Image]) - (Get-HoleTime -Recorded $Recorded -First $First -Last $Last)
        [pscustomobject]@{ At = $New[$Image]; Milliseconds = [Math]::Round($Length, 1) }
        $First = $Last
    }
}

function Invoke-FfmpegQuiet {
    param([string]$Ffmpeg, [string[]]$Arguments)
    $OldPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $Output = @(& $Ffmpeg @Arguments 2>&1)
    $ExitCode = $LASTEXITCODE
    $ErrorActionPreference = $OldPreference
    foreach ($Line in $Output) {
        Add-Content -LiteralPath $script:LogFile -Value ('    ffmpeg: ' + (Hide-UserFolder $Line)) -Encoding UTF8
    }
    return $ExitCode
}

function Find-Ffmpeg {
    # PATH, then the folder the installer unpacks its own ffmpeg into (scripts/tru_find.py tools_dir): TRU_TOOLS_DIR,
    # else build\tools of this checkout. Empty without one
    $Command = Get-Command 'ffmpeg' -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Command) {
        return $Command.Source
    }
    $ToolsDir = $env:TRU_TOOLS_DIR
    if (!$ToolsDir) {
        $ToolsDir = Join-Path $PSScriptRoot '..\..\build\tools'
    }
    $Folders = @(Get-ChildItem -LiteralPath $ToolsDir -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '^ffmpeg-[0-9]' } | Sort-Object -Property Name)
    foreach ($Folder in $Folders) {
        $Program = Join-Path $Folder.FullName 'ffmpeg.exe'
        if (Test-Path -LiteralPath $Program -PathType Leaf) {
            return $Program
        }
    }
    return ''
}

function Get-FpsBlocker {
    if ($SkipFps) {
        return 'skipped (-SkipFps)'
    }
    if (!(Find-Ffmpeg)) {
        return ('ffmpeg not found on PATH or in build\tools of the installer, so the frame rate was not measured. ' +
            'Install it ("winget install Gyan.FFmpeg" or ' +
            'https://ffmpeg.org/download.html), open a new PowerShell window, start the game, load a level and run this again')
    }
    if ($FpsVideo) {
        if (!(Test-Path -LiteralPath $FpsVideo -PathType Leaf)) {
            return "video not found: $FpsVideo"
        }
        return ''
    }
    if (!(Get-Process -Name 'tru' -ErrorAction SilentlyContinue)) {
        return 'game not running - start it, load a level and run this again for a frame rate measurement'
    }
    return ''
}

function Measure-Images {
    # gdigrab records the game window; mpdecimate drops every image equal to the one before, so what is left are the
    # frames the game really showed. Both lists keep the times of the recording
    $Ffmpeg = Find-Ffmpeg
    Write-Log "ffmpeg: $Ffmpeg"
    $OwnVideo = Join-Path $OutDir 'fps_check.mp4'
    $RecordedList = Join-Path $OutDir 'fps_check.recorded.txt'
    $NewList = Join-Path $OutDir 'fps_check.new.txt'
    $Video = $OwnVideo
    $RecordExit = 0
    if ($FpsVideo) {
        $Video = $FpsVideo
    } else {
        $RecordExit = Invoke-FfmpegQuiet -Ffmpeg $Ffmpeg -Arguments @('-hide_banner', '-nostats', '-loglevel', 'error', '-y',
            '-f', 'gdigrab', '-framerate', '60', '-t', [string]$FpsSeconds, '-i', 'title=Tomb Raider: Underworld',
            '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '12', '-pix_fmt', 'yuv420p', $OwnVideo)
    }
    $CountExit = 1
    if ($RecordExit -eq 0) {
        $CountExit = Invoke-FfmpegQuiet -Ffmpeg $Ffmpeg -Arguments @('-hide_banner', '-nostats', '-loglevel', 'error', '-y', '-i', $Video,
            '-map', '0:v:0', '-fps_mode', 'passthrough', '-f', 'framecrc', $RecordedList,
            '-map', '0:v:0', '-vf', 'mpdecimate', '-fps_mode', 'passthrough', '-f', 'framecrc', $NewList)
    }
    $Result = [pscustomobject]@{ RecordExit = $RecordExit; CountExit = $CountExit; Recorded = @(); New = @() }
    if ($CountExit -eq 0) {
        $Result.Recorded = Get-ImageTimes -ListFile $RecordedList
        $Result.New = Get-ImageTimes -ListFile $NewList
    }
    Remove-Item -LiteralPath $RecordedList, $NewList -ErrorAction SilentlyContinue
    if (!$FpsVideo) {
        Remove-Item -LiteralPath $OwnVideo -ErrorAction SilentlyContinue
    }
    return $Result
}

function Write-HoleLine {
    param([double[]]$Steps)
    $Holes = @($Steps | Where-Object { $_ -gt $GapLimitMs } | Sort-Object -Descending)
    if ($Holes.Count -eq 0) {
        return
    }
    Add-Line ('  recording    itself without an image for more than {0} ms: {1} times, longest {2:N0} ms (not counted as gaps; the recording or the whole PC was busy)' -f $GapLimitMs, $Holes.Count, $Holes[0])
}

function Write-GapLines {
    param([pscustomobject]$Images, [double]$CapturedPerSecond)
    if ($Images.New.Count -lt 2) {
        Add-Line '  gaps         the picture never changed: camera not moved, game minimised, or full screen that cannot be recorded (try windowed mode)'
        return
    }
    if ($CapturedPerSecond -lt 25) {
        Add-Line '  gaps         not measured: too few images per second for that; try again with a lower resolution in the game'
        return
    }
    $Gaps = @(Get-FrameGaps -Recorded $Images.Recorded -New $Images.New | Sort-Object -Property @{ Expression = 'Milliseconds'; Descending = $true }, At)
    $Short = @($Gaps | Where-Object { $_.Milliseconds -gt $GapLimitMs })
    $Long = @($Gaps | Where-Object { $_.Milliseconds -gt $LongGapLimitMs })
    Add-Line ('  longest gap  {0:N0} ms between two new images' -f $Gaps[0].Milliseconds)
    Add-Line ('  gaps         {0} over {1} ms, {2} of them over {3} ms' -f $Short.Count, $GapLimitMs, $Long.Count, $LongGapLimitMs)
    if ($Short.Count -gt 0) {
        $Longest = @($Short | Select-Object -First 5 | ForEach-Object { '{0:N0} ms at {1:N1} s' -f $_.Milliseconds, $_.At })
        Add-Line ('  longest five ' + ($Longest -join ', '))
    }
    $Recorded = $Images.Recorded
    $Steps = @(for ($Image = 1; $Image -lt $Recorded.Count; $Image++) { [Math]::Round(1000 * ($Recorded[$Image] - $Recorded[$Image - 1]), 1) })
    Write-HoleLine -Steps $Steps
    # two images of the game can fall between two recorded ones, so a steady game shows its own frame time plus one step
    $Step = ($Steps | Where-Object { $_ -le $GapLimitMs } | Measure-Object -Maximum).Maximum
    $Usual = $Gaps[[int][Math]::Floor($Gaps.Count / 2)].Milliseconds
    $Source = 'the script records at most 60 images per second (here {0:N1})' -f $CapturedPerSecond
    if ($FpsVideo) {
        $Source = 'the video has {0:N1} images per second' -f $CapturedPerSecond
    }
    Add-Line ('  limits       {0}: a gap is exact to about {1:N0} ms, shorter stutters are not seen' -f $Source, $Step)
    Add-Line ('               the usual gap here is {0:N0} ms: up to about {1:N0} ms can come from the recording itself' -f $Usual, ($Usual + $Step))
    Add-Line '               a camera that stands still or hardly moves looks like a gap too: only gaps while the camera moved are stutters'
}

function Write-FpsResult {
    param([pscustomobject]$Images)
    if ($Images.RecordExit -ne 0 -or $Images.CountExit -ne 0 -or $Images.Recorded.Count -lt 2) {
        Add-Line ('  measurement failed (ffmpeg exit {0} / {1}, captured {2}; see the log)' -f $Images.RecordExit, $Images.CountExit, $Images.Recorded.Count)
        return
    }
    $CapturedPerSecond = ($Images.Recorded.Count - 1) / ($Images.Recorded[-1] - $Images.Recorded[0])
    $DistinctPerSecond = $CapturedPerSecond * $Images.New.Count / $Images.Recorded.Count
    if ($FpsVideo) {
        Add-Line "  measured     the video $(Split-Path -Leaf $FpsVideo), not the running game"
    }
    Add-Line ('  captured     {0:N1} images per second (the limit of this measurement)' -f $CapturedPerSecond)
    Add-Line ('  distinct     {0:N1} per second = frames the game really showed' -f $DistinctPerSecond)
    if ($DistinctPerSecond / $CapturedPerSecond -ge 0.9) {
        Add-Line '  the game is at least this fast; the capture is the limit'
    }
    if ($DistinctPerSecond -lt 25) {
        Add-Warning ('only {0:N0} real frames per second' -f $DistinctPerSecond)
    }
    Write-GapLines -Images $Images -CapturedPerSecond $CapturedPerSecond
}

function Write-FpsSection {
    $Blocker = Get-FpsBlocker
    if ($Blocker) {
        Add-Line ('  ' + $Blocker)
        return
    }
    if (!$FpsVideo) {
        Write-Host ('  recording the game window for {0} s: switch to the game now and move the camera the whole time' -f $FpsSeconds)
        Start-Sleep -Seconds 5
    }
    Write-FpsResult -Images (Measure-Images)
}

function Test-Administrator {
    $Principal = New-Object Security.Principal.WindowsPrincipal ([Security.Principal.WindowsIdentity]::GetCurrent())
    return $Principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-CrashDumpAction {
    if ($DisableCrashDumps) {
        return 'remove the key'
    }
    return 'DumpType 2, DumpCount 5, DumpFolder %LOCALAPPDATA%\CrashDumps'
}

function Enable-CrashDump {
    $null = New-Item -Path $LocalDumpsKey -Force
    $null = New-ItemProperty -LiteralPath $LocalDumpsKey -Name DumpType -PropertyType DWord -Value 2 -Force
    $null = New-ItemProperty -LiteralPath $LocalDumpsKey -Name DumpCount -PropertyType DWord -Value 5 -Force
    $null = New-ItemProperty -LiteralPath $LocalDumpsKey -Name DumpFolder -PropertyType ExpandString -Value '%LOCALAPPDATA%\CrashDumps' -Force
    Write-Log 'LocalDumps key for tru.exe written (DumpType 2)'
    Write-Host 'Done: the next crash of tru.exe writes a full dump. Undo with -DisableCrashDumps -Apply.'
}

function Disable-CrashDump {
    Remove-Item -LiteralPath $LocalDumpsKey -ErrorAction SilentlyContinue
    Write-Log 'LocalDumps key for tru.exe removed'
    Write-Host 'Done: full dumps for tru.exe are off.'
}

function Set-CrashDumpSetting {
    $Action = Get-CrashDumpAction
    Write-Host ('Change: {0} -> {1}' -f $LocalDumpsKey, $Action)
    if (!$Apply) {
        Write-Host 'Dry run: nothing changed. Add -Apply in an administrator PowerShell.'
        return 0
    }
    if (!(Test-Administrator)) {
        Write-Host 'Needs an administrator PowerShell (HKLM). Nothing changed.'
        return 1
    }
    if (!$PSCmdlet.ShouldProcess($LocalDumpsKey, $Action)) {
        return 0
    }
    if ($DisableCrashDumps) {
        Disable-CrashDump
        return 0
    }
    Enable-CrashDump
    return 0
}

if ($EnableCrashDumps -and $DisableCrashDumps) {
    Write-Host '-EnableCrashDumps and -DisableCrashDumps exclude each other.'
    exit 2
}
if ($EnableCrashDumps -or $DisableCrashDumps) {
    exit (Set-CrashDumpSetting)
}

Write-Log "Get-TruDiagnosis start, out $OutDir"
Read-HashList
$FoundGameDir = Find-GameDir
Add-Line ('Tomb Raider: Underworld - troubleshooting report, {0}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm'))
Invoke-Section 'System' { Write-SystemSection }
Invoke-Section 'Game' { Write-GameSection -Dir $FoundGameDir }
Invoke-Section 'Saves' { Write-SavesSection }
Invoke-Section 'Crashes' { Write-CrashSection }
Invoke-Section 'Frame rate (bonus, only while the game runs)' { Write-FpsSection }
Add-Line ''
Add-Line ('== Summary: {0} warning(s) ==' -f $script:Warnings.Count)
foreach ($Warning in $script:Warnings) {
    Add-Line ('  - ' + $Warning)
}
$ReportFile = Join-Path $OutDir 'TruDiagnosis.txt'
Set-Content -LiteralPath $ReportFile -Value $script:Report -Encoding UTF8
Write-Host ''
Write-Host "report: $ReportFile"
if (!$NoZip) {
    $ZipFile = Join-Path (Split-Path -Parent $OutDir) ('TruDiagnosis_{0}.zip' -f $Stamp)
    Compress-Archive -Path (Join-Path $OutDir '*') -DestinationPath $ZipFile -Force
    Write-Host "zip (send this file): $ZipFile"
}
Write-Log 'Get-TruDiagnosis end'
exit 0
