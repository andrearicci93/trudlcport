<#
.SYNOPSIS
    Troubleshooting report for Tomb Raider: Underworld with the DLC port: hardware, game folder, saves, crashes - one
    text report plus a zip to send. Read only.
.DESCRIPTION
    Collects what is usually asked first when the game does not start, crashes or looks wrong:
      System   Windows version, CPU and logical CPU count (32 or more needs exe stage 51 or /affinity), RAM, graphics
               card and driver, display refresh rates, free space on the game drive
      Game     game folder (found in the Steam libraries or GOG, or -GameDir), tru.exe md5 and exe chain stage, d3d9.dll
               wrapper, plugin loader and .asi plugins with version and md5, mods folder size, save folder (names, sizes,
               dates only - files are not opened)
      Crashes  crash dumps of tru.exe (list; copies with -IncludeDumps), Windows events for tru.exe (application error /
               hang) and display driver resets of the last -Days days, whether Windows writes full dumps for tru.exe
      Frames   bonus while the game runs and ffmpeg is on PATH: -FpsSeconds of the game window recorded, the images
               that differ from the one before counted = real frames per second (overlays may show twice that)
    Nothing in the game folder, the saves or the registry is changed. The only change, and only with -Apply:
      -EnableCrashDumps   HKLM\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps\tru.exe: DumpType 2 (full),
                          DumpCount 5, DumpFolder %LOCALAPPDATA%\CrashDumps (needs an administrator PowerShell)
      -DisableCrashDumps  removes that key again
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File Get-TruDiagnosis.ps1
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File Get-TruDiagnosis.ps1 -GameDir '<your game folder>' -IncludeDumps
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File Get-TruDiagnosis.ps1 -EnableCrashDumps -Apply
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
# md5 of tru.exe -> what it is; more from -HashList (tab separated: md5, name), e.g. the exe hash list of the port
$KnownExe = @{
    '817b2ddc362bb9adc85177b892589704' = 'exe chain stage 49 (mission)'
    '31e73fc7ce89edb1233c24658ef6aa69' = 'exe chain stage 50 (continue)'
    '6751d4f8532d387b5da06d10d5912eea' = 'exe chain stage 51 (threadcap)'
    'c2b13f5faef10b10eae89ae202085c47' = 'exe chain stage 52 (veincam)'
    '7f81a6290b3a95c52a8390261ccac922' = 'exe chain stage 53 (heap512, proposed)'
    '6d3a3a2a4997ba9f9a5d59c005d6ca5e' = 'exe chain stage 54 (animcap, proposed)'
    'd65cfb6295763611d09e2ce53b6b0797' = 'exe chain stage 55 (releasewalk, proposed)'
    'b1b592f5603fd872095443edb3bd6e66' = 'exe chain stage 56 (approach, proposed)'
    'c1f8684555ab4ed9efdf9a43d92fb500' = 'exe chain stage 57 (grenade, proposed)'
    'ddc07aaaee3b2d6e8ed6fb301e845245' = 'exe chain stage 58 (slowcam, proposed)'
    '628efba8a08a7fcea0c4522d683eb177' = 'exe chain stage 59 (shadowbar, proposed)'
    '9d12a21dca2d0637cf2832ad54c4e3e6' = 'exe chain stage 60 (startguard, proposed)'
    '318e5595aa0bcb578ffb219e033621ca' = 'exe chain stage 61 (nodiag, proposed)'
    '074981bd0556ba1fc59d1fbfc68cb049' = 'exe chain stage 62 (notify, proposed)'
}

$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
if (!$OutDir) {
    $OutDir = Join-Path ([System.IO.Path]::GetTempPath()) ('TruDiagnosis_' + $Stamp)
}
$null = New-Item -ItemType Directory -Force -Path $OutDir
$script:LogFile = Join-Path $OutDir ('Get-TruDiagnosis_{0}.log' -f $Stamp)
$script:Report = New-Object System.Collections.Generic.List[string]
$script:Warnings = New-Object System.Collections.Generic.List[string]

function Write-Log {
    param([string]$Message)
    $Line = '{0} {1}' -f (Get-Date -Format 'HH:mm:ss'), $Message
    Add-Content -LiteralPath $script:LogFile -Value $Line -Encoding UTF8
    Write-Verbose $Line
}

function Add-Line {
    param([string]$Text = '')
    # the report is meant to be posted: no Windows user name in paths
    if ($env:USERPROFILE) {
        $Text = $Text.Replace($env:USERPROFILE, '%USERPROFILE%')
    }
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
        return 'stage exe with a changed mask word: ' + $Parts[6]
    }
    return $Parts[1]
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
    $Logical = [Environment]::ProcessorCount
    if ($Logical -ge 32) {
        Add-Warning ("$Logical logical CPUs: the original exe crashes at start with 32 or more; use exe chain stage 51 (#126) " +
            'or start with: start "" /affinity FFFF tru.exe')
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
        return
    }
    Add-Line "  folder       $Dir"
    Write-FreeSpaceLine -Dir $Dir
    $Exe = Join-Path $Dir 'tru.exe'
    if (!(Test-Path -LiteralPath $Exe)) {
        Add-Warning 'tru.exe missing in the game folder'
        return
    }
    Write-ExeLine -Exe $Exe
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
    param([string]$Exe)
    $Md5 = Get-Md5 $Exe
    $What = 'unknown (not in the list; pass -HashList with the exe hash list of #119)'
    if ($KnownExe.ContainsKey($Md5)) {
        $What = $KnownExe[$Md5]
    }
    Add-Line "  tru.exe      $Md5 = $What"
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
        return
    }
    Add-Line "  folder       $Dir"
    # names, sizes and dates only: never open the files (cloud placeholders would be downloaded)
    foreach ($File in @(Get-ChildItem -LiteralPath $Dir -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)) {
        Add-Line ('  {0,-28} {1,10:N0} B  {2}{3}' -f $File.Name, $File.Length, $File.LastWriteTime.ToString('yyyy-MM-dd HH:mm'), (Get-CloudNote $File))
    }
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

function Get-LastFrameCount {
    param([string]$ProgressFile)
    $Hits = @(Select-String -LiteralPath $ProgressFile -Pattern '^frame=(\d+)\s*$')
    if ($Hits.Count -eq 0) {
        return 0
    }
    return [int]$Hits[-1].Matches[0].Groups[1].Value
}

function Invoke-FfmpegQuiet {
    param([string]$Ffmpeg, [string[]]$Arguments)
    $OldPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $Output = @(& $Ffmpeg @Arguments 2>&1)
    $ExitCode = $LASTEXITCODE
    $ErrorActionPreference = $OldPreference
    foreach ($Line in $Output) {
        Add-Content -LiteralPath $script:LogFile -Value ('    ffmpeg: ' + $Line) -Encoding UTF8
    }
    return $ExitCode
}

function Get-FpsBlocker {
    if ($SkipFps) {
        return 'skipped (-SkipFps)'
    }
    if (!(Get-Process -Name 'tru' -ErrorAction SilentlyContinue)) {
        return 'game not running - start it, load a level and run this again for a frame rate measurement'
    }
    if (!(Get-Command 'ffmpeg' -CommandType Application -ErrorAction SilentlyContinue)) {
        return 'ffmpeg not found (on PATH) - no frame rate measurement'
    }
    return ''
}

function Measure-FrameCounts {
    # gdigrab records the game window; mpdecimate drops every image equal to the one before, so what is left are the
    # frames the game really showed
    $Ffmpeg = (Get-Command 'ffmpeg' -CommandType Application | Select-Object -First 1).Source
    $Video = Join-Path $OutDir 'fps_check.mp4'
    $ProgressRecord = Join-Path $OutDir 'fps_check.record.txt'
    $ProgressCount = Join-Path $OutDir 'fps_check.count.txt'
    $RecordExit = Invoke-FfmpegQuiet -Ffmpeg $Ffmpeg -Arguments @('-hide_banner', '-nostats', '-loglevel', 'error', '-y',
        '-progress', $ProgressRecord, '-f', 'gdigrab', '-framerate', '60', '-t', [string]$FpsSeconds, '-i', 'title=Tomb Raider: Underworld',
        '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '12', '-pix_fmt', 'yuv420p', $Video)
    $CountExit = 1
    if ($RecordExit -eq 0) {
        $CountExit = Invoke-FfmpegQuiet -Ffmpeg $Ffmpeg -Arguments @('-hide_banner', '-nostats', '-loglevel', 'error', '-y',
            '-progress', $ProgressCount, '-i', $Video, '-vf', 'mpdecimate', '-fps_mode', 'vfr', '-f', 'null', 'NUL')
    }
    $Result = [pscustomobject]@{
        RecordExit = $RecordExit
        CountExit  = $CountExit
        Captured   = Get-LastFrameCount -ProgressFile $ProgressRecord
        Distinct   = Get-LastFrameCount -ProgressFile $ProgressCount
    }
    Remove-Item -LiteralPath $Video, $ProgressRecord, $ProgressCount -ErrorAction SilentlyContinue
    return $Result
}

function Write-FpsResult {
    param([pscustomobject]$Counts)
    if ($Counts.RecordExit -ne 0 -or $Counts.CountExit -ne 0 -or $Counts.Captured -eq 0) {
        Add-Line ('  measurement failed (ffmpeg exit {0} / {1}, captured {2}; see the log)' -f $Counts.RecordExit, $Counts.CountExit, $Counts.Captured)
        return
    }
    $CapturedPerSecond = $Counts.Captured / [double]$FpsSeconds
    $DistinctPerSecond = $Counts.Distinct / [double]$FpsSeconds
    Add-Line ('  captured     {0:N1} images per second (the limit of this measurement)' -f $CapturedPerSecond)
    Add-Line ('  distinct     {0:N1} per second = frames the game really showed' -f $DistinctPerSecond)
    if ($DistinctPerSecond / $CapturedPerSecond -ge 0.9) {
        Add-Line '  the game is at least this fast; the capture is the limit'
    }
    if ($DistinctPerSecond -lt 25) {
        Add-Warning ('only {0:N0} real frames per second' -f $DistinctPerSecond)
    }
}

function Write-FpsSection {
    $Blocker = Get-FpsBlocker
    if ($Blocker) {
        Add-Line ('  ' + $Blocker)
        return
    }
    Write-Host ('  recording the game window for {0} s: switch to the game now and move the camera the whole time' -f $FpsSeconds)
    Start-Sleep -Seconds 5
    Write-FpsResult -Counts (Measure-FrameCounts)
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
