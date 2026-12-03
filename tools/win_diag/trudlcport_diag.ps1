# trudlcport_diag.ps1 - Windows diagnostics for the TRU DLC port (Beneath the Ashes / Lara's Shadow).
# Modes (use DIAG.bat, which starts the 32-bit PowerShell, like the game):
#   Offline      game closed: system, GPU/driver, Direct3D 9 backend, exe, integrity of the installed files, settings, past crashes
#   Live         game running: READ-ONLY access to the game memory (real fps, vein search/attach, in-memory patches,
#                loaded graphics modules), screenshot and dump on a key press, automatic dump if the game crashes
#   Backend      A/B test: replaces d3d9.dll (dgVoodoo as in the VM / native) with backup and restore
#   CrashDumps   enables/disables Windows automatic dumps for tru.exe (requires administrator)
#   Zip          rebuilds trudlcport_diag_result.zip
# Offline and Live do not modify the game or the registry. All output goes to .\trudlcport_diag_out and into the zip trudlcport_diag_result.zip.
param(
    [ValidateSet('Offline', 'Live', 'Backend', 'CrashDumps', 'Zip')][string]$Mode = 'Offline',
    [string]$Game = '',
    [string]$Out = '',
    [string]$Action = '',               # Backend: dgvoodoo | dgvoodoo60 | native | restore    CrashDumps: on | off
    [int]$MarkVk = 0xBB,                # "+" key (VK_OEM_PLUS, Italian keyboard) = marker; the F keys are used by the ModLoader
    [int]$DumpVk = 0xBA,                # "e grave" key (VK_OEM_1, Italian keyboard) = armed dump (fires after 6 s)
    [ValidateSet('Full', 'Mini', 'None')][string]$DumpMode = 'Full',
    [int]$IdleExitSec = 20,             # Live: stops automatically N seconds after the game closes
    [switch]$NoPrompt,                  # Live: no final prompt, no zip (used by LIVE.bat)
    [switch]$SkipHash,                  # Offline: compares sizes only (fast) instead of MD5s
    [switch]$SkipDxdiag
)
$ErrorActionPreference = 'Continue'
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
if (-not $Out) { $Out = Join-Path $Here 'trudlcport_diag_out' }
try { New-Item -ItemType Directory -Force $Out | Out-Null; $probe = Join-Path $Out '.w'; [IO.File]::WriteAllText($probe, 'x'); Remove-Item $probe -Force }
catch { $Out = Join-Path ([Environment]::GetFolderPath('Desktop')) 'trudlcport_diag_out'; New-Item -ItemType Directory -Force $Out | Out-Null }
$ZipPath = Join-Path (Split-Path -Parent $Out) 'trudlcport_diag_result.zip'
$script:Rep = Join-Path $Out ('REPORT_{0}_{1}.txt' -f $Mode.ToLower(), $Stamp)
$script:Find = New-Object System.Collections.Generic.List[string]
$script:Facts = New-Object System.Collections.Generic.List[string]
$Utf8 = New-Object System.Text.UTF8Encoding($true)

function W([string]$s = '') { Write-Host $s; try { [IO.File]::AppendAllText($script:Rep, $s + "`r`n", $Utf8) } catch { } }
function Hdr([string]$t) { W ''; W ('=== ' + $t + ' ==='); }
function Flag([string]$sev, [string]$msg) { $script:Find.Add(('[{0}] {1}' -f $sev, $msg)); W ('  >>> [{0}] {1}' -f $sev, $msg) }
function Fact([string]$s) { $script:Facts.Add($s) }
function Sec([string]$name, [scriptblock]$sb) { Hdr $name; try { & $sb } catch { W ('  ERROR in section: ' + $_.Exception.Message + '  [line ' + $_.InvocationInfo.ScriptLineNumber + ']') } }
function Md5Of([string]$p) {
    $m = [Security.Cryptography.MD5]::Create()
    $fs = New-Object IO.FileStream($p, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite, 1048576)
    try { ([BitConverter]::ToString($m.ComputeHash($fs))).Replace('-', '').ToLower() } finally { $fs.Close(); $m.Dispose() }
}
function RegVal($path, $name) { try { (Get-ItemProperty -Path $path -Name $name -ErrorAction Stop).$name } catch { $null } }

# ---------------------------------------------------------------- game folder
function Find-Game {
    if ($Game -and (Test-Path (Join-Path $Game 'tru.exe'))) { return $Game.TrimEnd('\') }
    if (Test-Path (Join-Path $Here 'tru.exe')) { return $Here }
    $cands = New-Object System.Collections.Generic.List[string]
    try { $p = Get-Process tru -ErrorAction SilentlyContinue | Select-Object -First 1; if ($p -and $p.Path) { $cands.Add((Split-Path -Parent $p.Path)) } } catch { }
    $steam = @()
    foreach ($k in 'HKCU:\Software\Valve\Steam', 'HKLM:\SOFTWARE\WOW6432Node\Valve\Steam', 'HKLM:\SOFTWARE\Valve\Steam') {
        foreach ($n in 'SteamPath', 'InstallPath') { $v = RegVal $k $n; if ($v) { $steam += ($v -replace '/', '\') } }
    }
    foreach ($s in ($steam | Select-Object -Unique)) {
        $cands.Add((Join-Path $s 'steamapps\common\Tomb Raider Underworld'))
        $vdf = Join-Path $s 'steamapps\libraryfolders.vdf'
        if (Test-Path $vdf) { foreach ($m in [regex]::Matches((Get-Content $vdf -Raw), '"path"\s+"([^"]+)"')) { $cands.Add((Join-Path ($m.Groups[1].Value -replace '\\\\', '\') 'steamapps\common\Tomb Raider Underworld')) } }
    }
    $cands.Add('C:\Program Files (x86)\Steam\steamapps\common\Tomb Raider Underworld')
    foreach ($c in $cands) { if ($c -and (Test-Path (Join-Path $c 'tru.exe'))) { return $c } }
    return $null
}

# ---------------------------------------------------------------- PE
function Read-Pe([string]$p) {
    $b = [IO.File]::ReadAllBytes($p)
    $pe = [BitConverter]::ToInt32($b, 0x3c); $n = [BitConverter]::ToUInt16($b, $pe + 6); $opt = [BitConverter]::ToUInt16($b, $pe + 20)
    $base = [BitConverter]::ToUInt32($b, $pe + 24 + 28); $so = $pe + 24 + $opt; $secs = @()
    for ($i = 0; $i -lt $n; $i++) {
        $o = $so + 40 * $i
        $secs += [pscustomobject]@{ Name = ([Text.Encoding]::ASCII.GetString($b, $o, 8)).TrimEnd([char]0); Va = [BitConverter]::ToUInt32($b, $o + 12) + $base; Vs = [BitConverter]::ToUInt32($b, $o + 8); Raw = [BitConverter]::ToUInt32($b, $o + 20); Rs = [BitConverter]::ToUInt32($b, $o + 16) }
    }
    [pscustomobject]@{ Bytes = $b; Base = $base; Secs = $secs }
}
function Pe-Bytes($pe, [uint32]$va, [int]$n) {
    foreach ($s in $pe.Secs) { if ($va -ge $s.Va -and $va -lt ($s.Va + [Math]::Max($s.Vs, $s.Rs))) { $o = [int]($s.Raw + $va - $s.Va); if ($o + $n -le $pe.Bytes.Length) { return $pe.Bytes[$o..($o + $n - 1)] } } }
    return $null
}
function Hex($a) { if ($a -eq $null) { return $null } ([BitConverter]::ToString([byte[]]$a)).Replace('-', '').ToLower() }

# known exes: md5 -> description
$KnownExe = @{
    '2b7ee74c37394be208195efd0952cd5f' = 'PATCHED port exe (release B269/B270: wall-run, shadow FX, guards)'
    'b36da327a320eab8b5c8464b27685840' = 'ORIGINAL Steam v1.1 exe (packed): the port is NOT active'
    '56d1ce2dffa62f16354063da2df44d5a' = 'original exe unpacked with Steamless (not patched yet)'
}
# signatures expected in the release exe (VA, expected bytes, description)
$ExeMarkers = @(
    @{ Va = 0x441fb0; Hex = 'e94beedf00'; Name = 'hook @0x441fb0 (native-script 0 guard)' },
    @{ Va = 0x1240f80; Hex = '8d83a7fdffff83f8070f85012053ff'; Name = 'vein attach cave (case 608) @0x1240f80' }
)

# ================================================================ OFFLINE
function Do-Offline {
    W ('trudlcport_diag OFFLINE  ' + (Get-Date -Format 's') + '  host=' + $env:COMPUTERNAME + '  user=' + $env:USERNAME)
    W ('PowerShell ' + $PSVersionTable.PSVersion + ', ' + ([IntPtr]::Size * 8) + '-bit')

    Sec 'SYSTEM AND GPU' {
        $os = Get-CimInstance Win32_OperatingSystem; $cs = Get-CimInstance Win32_ComputerSystem
        W ('Windows: {0} build {1} {2}' -f $os.Caption, $os.BuildNumber, $os.OSArchitecture)
        W ('PC: {0} {1}   RAM {2:N1} GB' -f $cs.Manufacturer, $cs.Model, ($cs.TotalPhysicalMemory / 1GB))
        foreach ($c in (Get-CimInstance Win32_Processor)) { W ('CPU: {0}  ({1} cores, {2} threads)' -f $c.Name.Trim(), $c.NumberOfCores, $c.NumberOfLogicalProcessors) }
        $gpus = @(Get-CimInstance Win32_VideoController)
        foreach ($g in $gpus) {
            W ('GPU: {0}  driver {1} ({2})  VRAM(WMI, max 4 GB) {3:N1} GB  {4}x{5} @ {6} Hz  status {7}' -f $g.Name, $g.DriverVersion, ($(if ($g.DriverDate) { $g.DriverDate.ToString('yyyy-MM-dd') } else { '?' })), ($g.AdapterRAM / 1GB), $g.CurrentHorizontalResolution, $g.CurrentVerticalResolution, $g.CurrentRefreshRate, $g.Status)
            Fact ('GPU ' + $g.Name + ' drv ' + $g.DriverVersion)
            if ($g.CurrentRefreshRate -gt 62) { Flag 'i' ('Display at {0} Hz: without a 60 fps cap the game runs at up to {0} fps (physics and wall-run break above 60).' -f $g.CurrentRefreshRate) }
        }
        if ($gpus.Count -gt 1) { Flag 'i' ('Multiple GPUs present ({0}): check which one tru.exe uses (Settings > Display > Graphics).' -f ($gpus | ForEach-Object { $_.Name } | Out-String).Trim().Replace("`r`n", ' / ')) }
        $hags = RegVal 'HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers' 'HwSchMode'
        W ('Hardware-accelerated GPU scheduling (HAGS): ' + $(if ($hags -eq 2) { 'ON' } elseif ($hags -eq 1) { 'off' } else { 'n/a' }))
        $gm = RegVal 'HKCU:\Software\Microsoft\GameBar' 'AutoGameModeEnabled'; W ('Game Mode: ' + $(if ($gm -eq 1) { 'on' } elseif ($gm -eq 0) { 'off' } else { 'n/a' }))
        try { W ('Power plan: ' + ((powercfg /getactivescheme) -join ' ')) } catch { }
        $dxv = RegVal 'HKLM:\SOFTWARE\Microsoft\DirectX' 'Version'; W ('DirectX (registry): ' + $dxv)
        foreach ($e in (Get-ChildItem Env: | Where-Object { $_.Name -match '^(DXVK|__GL|MESA|D3D|WINE)' })) { W ('Environment variable: {0}={1}' -f $e.Name, $e.Value); Flag 'i' ('Graphics environment variable ' + $e.Name) }
        # monitor
        try { Add-Type -AssemblyName System.Windows.Forms; foreach ($s in [Windows.Forms.Screen]::AllScreens) { W ('Monitor: {0}  {1}x{2}{3}' -f $s.DeviceName, $s.Bounds.Width, $s.Bounds.Height, $(if ($s.Primary) { ' (primary)' } else { '' })) } } catch { }
    }

    Sec 'PROCESSES THAT AFFECT FPS / OVERLAYS' {
        $names = 'RTSS', 'RTSSHooksLoader64', 'RTSSHooksLoader', 'MSIAfterburner', 'GameOverlayUI', 'steamwebhelper', 'Discord', 'obs64', 'obs32', 'nvcontainer', 'NVIDIA Overlay', 'NVIDIA Share', 'RadeonSoftware', 'AMDRSServ', 'cncmd', 'LosslessScaling', 'SpecialK64', 'SpecialK32', 'GeForceNOW', 'Lightshot', 'Overwolf', 'tru'
        $ps = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $names -contains $_.ProcessName })
        if ($ps.Count -eq 0) { W 'none of the known processes is running' }
        foreach ($p in $ps) { W ('  {0} (pid {1})' -f $p.ProcessName, $p.Id) }
        if ($ps | Where-Object { $_.ProcessName -eq 'tru' }) { Flag 'i' 'tru.exe is running: close the game for a complete offline check.' }
        if ($ps | Where-Object { $_.ProcessName -match 'RTSS|Afterburner' }) { W '  (RTSS/Afterburner present: they can cap the fps, or inject overlays into the game)' }
    }

    $g = Find-Game
    if (-not $g) { Hdr 'GAME FOLDER'; Flag '!' 'Game folder not found: run again and specify it (DIAG.bat asks for the path).'; return }
    $exe = Join-Path $g 'tru.exe'

    Sec 'GAME: FOLDER, EXE, DIRECT3D 9 BACKEND' {
        W ('Folder: ' + $g)
        $fi = Get-Item $exe
        $em = Md5Of $exe
        W ('tru.exe: {0} bytes, MD5 {1}, modified {2}' -f $fi.Length, $em, $fi.LastWriteTime.ToString('s'))
        Fact ('tru.exe md5 ' + $em)
        if ($KnownExe.ContainsKey($em)) { W ('  recognized: ' + $KnownExe[$em]) }
        if ($em -eq '2b7ee74c37394be208195efd0952cd5f') { W '  OK: this is the patched release exe.' }
        elseif ($em -eq 'b36da327a320eab8b5c8464b27685840' -or $em -eq '56d1ce2dffa62f16354063da2df44d5a') { Flag '!' 'tru.exe is the ORIGINAL one, not the patched port exe: wall-run and fixes cannot work. Causes: installer run with --no-exe, or Steam verified/re-downloaded the game. FIX: DIAG.bat > 3 (applies only the exe patch).' }
        else { Flag '!' ('tru.exe has an unknown MD5 (' + $em + '): it is not the B270 release exe.') }
        try {
            $pe = Read-Pe $exe
            W ('PE sections: ' + (($pe.Secs | ForEach-Object { $_.Name }) -join ' '))
            $has = @($pe.Secs | ForEach-Object { $_.Name })
            foreach ($need in '.tuload', '.tuext', '.tufx', '.tufin') { if ($has -notcontains $need) { Flag '!' ('Port exe section ' + $need + ' is missing.') } }
            foreach ($mk in $ExeMarkers) {
                $got = Hex (Pe-Bytes $pe ([uint32]$mk.Va) ($mk.Hex.Length / 2))
                if ($got -eq $mk.Hex) { W ('  signature OK     : ' + $mk.Name) } else { W ('  signature MISSING: ' + $mk.Name + '  (found ' + $got + ')'); if ($em -eq '2b7ee74c37394be208195efd0952cd5f') { Flag '!' ('Signature ' + $mk.Name + ' does not match although the MD5 is the expected one: check the PE reading.') } }
            }
        } catch { W ('  PE not readable: ' + $_.Exception.Message) }
        foreach ($n in 'tru.exe.steam_original', 'tru.exe.unpacked.exe', 'trudlcport_install.json') { $q = Join-Path $g $n; if (Test-Path $q) { $f = Get-Item $q; W ('  present: {0} ({1} bytes, {2})' -f $n, $f.Length, $f.LastWriteTime.ToString('s')) } else { W ('  absent : ' + $n) } }
        $up = Join-Path $g 'tru.exe.unpacked.exe'
        if (Test-Path $up) { $um = Md5Of $up; W ('  tru.exe.unpacked.exe MD5 ' + $um); if ($um -ne '56d1ce2dffa62f16354063da2df44d5a') { Flag 'i' 'tru.exe.unpacked.exe has an MD5 different from the expected one (56d1ce2d...): Steamless was run without --realign. The fix (DIAG.bat > 3) rebuilds it by itself.' } }

        Hdr 'Files in the game folder that can replace/alter Direct3D 9'
        $watch = 'd3d9.dll', 'd3d8.dll', 'd3d11.dll', 'd3d12.dll', 'dxgi.dll', 'ddraw.dll', 'dinput.dll', 'dinput8.dll', 'winmm.dll', 'version.dll', 'dsound.dll', 'opengl32.dll', 'xinput1_3.dll', 'xinput9_1_0.dll', 'binkw32.dll', 'ModLoader.asi', 'dgVoodoo.conf', 'dxvk.conf', 'dxwrapper.ini', 'dxwrapper.dll', 'ReShade.ini', 'ReShade32.dll', 'SpecialK32.dll'
        $wrapper = 'none: the game uses the Windows Direct3D 9 (native)'
        foreach ($n in $watch) {
            $q = Join-Path $g $n
            if (Test-Path $q) {
                $f = Get-Item $q; $vi = $f.VersionInfo
                W ('  {0,-18} {1,9} bytes  {2}  ver {3}  [{4} | {5}]' -f $n, $f.Length, $f.LastWriteTime.ToString('yyyy-MM-dd'), $vi.FileVersion, $vi.ProductName, $vi.FileDescription)
                if ($n -eq 'd3d9.dll') {
                    $d = ($vi.ProductName + ' ' + $vi.FileDescription + ' ' + $vi.CompanyName)
                    if ($d -match 'DXVK') { $wrapper = 'DXVK (' + $vi.FileVersion + ')' } elseif ($d -match 'dgVoodoo') { $wrapper = 'dgVoodoo2 (' + $vi.FileVersion + ')' } elseif ($d -match 'dxwrapper') { $wrapper = 'dxwrapper' } else { $wrapper = 'UNKNOWN d3d9.dll in the game folder: ' + $d }
                }
            }
        }
        W ('=> BACKEND D3D9 in use (from the folder): ' + $wrapper)
        Fact ('backend d3d9: ' + $wrapper)
        if ($wrapper -like 'none*') { Flag 'i' 'Backend = Windows NATIVE Direct3D 9. The VM used dgVoodoo2 (-> D3D11): shader/texture/constant differences between the two are the most likely cause of graphics-only defects (trousers). A/B test with DIAG.bat > 4.' }
        elseif ($wrapper -like 'dgVoodoo*') { Flag 'i' 'Backend = dgVoodoo2 (as in the VM).' }
        foreach ($cf in 'dgVoodoo.conf', 'dxvk.conf') { $q = Join-Path $g $cf; if (Test-Path $q) { W ('--- ' + $cf + ' (relevant active lines)'); Get-Content $q | Where-Object { $_ -match '^\s*(OutputAPI|FPSLimit|FullScreenMode|ScalingMode|Adapters|DesktopResolution|dxvk\.|d3d9\.)' } | ForEach-Object { W ('    ' + $_.Trim()) } } }
        $asi = @(Get-ChildItem $g -Filter *.asi -ErrorAction SilentlyContinue); foreach ($a in $asi) { W ('  ASI: ' + $a.Name) }
        if (-not (Test-Path (Join-Path $g 'ModLoader.asi')) -or -not (Test-Path (Join-Path $g 'binkw32.dll'))) { Flag '!' 'ModLoader.asi or binkw32.dll missing from the game folder: the mods/DLC may not be loaded.' }
        $cr = Get-ChildItem (Join-Path $g 'movies') -Filter 'credits_DLC*.bik' -ErrorAction SilentlyContinue; W ('Credits movies: ' + $(if ($cr) { ($cr | ForEach-Object { $_.Name }) -join ', ' } else { 'none' }))

        # Steam
        $acf = $null; $sa = Split-Path -Parent (Split-Path -Parent $g)
        $cand = Join-Path $sa 'appmanifest_8140.acf'; if (Test-Path $cand) { $acf = $cand }
        if ($acf) {
            $t = Get-Content $acf -Raw; W '--- Steam appmanifest_8140.acf'
            foreach ($k in 'buildid', 'LastUpdated', 'StateFlags', 'AutoUpdateBehavior', 'BetaKey', 'SizeOnDisk', 'LastOwner') { $m = [regex]::Match($t, '"' + $k + '"\s+"([^"]*)"'); if ($m.Success) { $v = $m.Groups[1].Value; if ($k -eq 'LastUpdated') { try { $v = $v + ' = ' + ([DateTimeOffset]::FromUnixTimeSeconds([long]$v).LocalDateTime.ToString('s')) } catch { } }; W ('    {0} = {1}' -f $k, $v) } }
            $m = [regex]::Match($t, '"LastUpdated"\s+"(\d+)"')
            if ($m.Success) { try { $lu = [DateTimeOffset]::FromUnixTimeSeconds([long]$m.Groups[1].Value).LocalDateTime; if ($lu -gt $fi.LastWriteTime.AddMinutes(1) -and $em -ne '2b7ee74c37394be208195efd0952cd5f') { Flag 'i' ('Steam updated/verified the game on ' + $lu.ToString('s') + ' (after the tru.exe date): if the exe is back to the original one, Steam may have done it.') } } catch { } }
        }
    }

    Sec 'PORT INSTALLATION: FILE INTEGRITY (mods\)' {
        $mods = Join-Path $g 'mods'
        if (-not (Test-Path $mods)) { Flag '!' 'The mods\ folder is missing from the game.'; return }
        $recP = Join-Path $g 'trudlcport_install.json'; $rec = $null
        if (Test-Path $recP) { try { $rec = Get-Content $recP -Raw | ConvertFrom-Json } catch { W ('  install record unreadable: ' + $_.Exception.Message) } }
        $exp = @{}; $expSize = @{}; $expDlc = @{}
        $tsv = Join-Path $Here 'expected_B270_acqua.tsv'
        if (Test-Path $tsv) { foreach ($l in (Get-Content $tsv)) { if ($l.StartsWith('#') -or -not $l.Trim()) { continue }; $f = $l.Split("`t"); $exp[$f[0].ToLower()] = $f[1]; $expSize[$f[0].ToLower()] = [long]$f[2]; $expDlc[$f[0].ToLower()] = $f[3] } }
        W ('Built-in reference: B270_acqua, ' + $exp.Count + ' files')
        $recFiles = @{}
        if ($rec) {
            W ('Install record: build {0}, date {1}, {2} files, mods backup: {3}, exe backup: {4}' -f $rec.build, $rec.time, @($rec.files.PSObject.Properties).Count, $rec.mods_backup, $rec.exe_backup)
            Fact ('install build ' + $rec.build)
            foreach ($p in $rec.files.PSObject.Properties) { $recFiles[$p.Name.ToLower()] = $p.Value }
            if ($rec.build -ne 'B270_acqua') { Flag 'i' ('Installed build = ' + $rec.build + ' (the built-in reference is B270_acqua: comparisons with the reference only hold for identical files).') }
        } else { Flag '!' 'No trudlcport_install.json record: installation not done with install_dlc.py, or wrong folder.' }
        # compare record <-> reference
        if ($rec -and $exp.Count) {
            $diff = 0; $miss = 0; foreach ($k in $exp.Keys) { if (-not $recFiles.ContainsKey($k)) { $miss++ } elseif ($recFiles[$k] -ne $exp[$k]) { $diff++ } }
            W ('Record vs reference B270_acqua: {0} files with a different MD5, {1} missing from the record' -f $diff, $miss)
            if ($diff -gt 0 -or $miss -gt 0) { Flag '!' ('The installation is NOT the B270_acqua reference build (' + $diff + ' different, ' + $miss + ' missing): the data is not what was tested in the VM.') }
        }
        $ref = if ($recFiles.Count) { $recFiles } else { $exp }
        $refName = if ($recFiles.Count) { 'record' } else { 'B270 reference' }
        $bad = New-Object System.Collections.Generic.List[string]; $okc = 0; $i = 0; $tot = $ref.Count
        $t0 = Get-Date
        foreach ($k in ($ref.Keys | Sort-Object)) {
            $i++
            $p = Join-Path $mods ($k -replace '/', '\')
            if (-not (Test-Path $p)) { $bad.Add('missing: ' + $k); continue }
            if ($SkipHash) { $sz = (Get-Item $p).Length; if ($expSize.ContainsKey($k) -and $sz -ne $expSize[$k]) { $bad.Add('different size: ' + $k) } else { $okc++ } }
            else { if ((Md5Of $p) -ne $ref[$k]) { $bad.Add('modified: ' + $k) } else { $okc++ } }
            if ($i % 40 -eq 0) { Write-Host ('  checking file {0}/{1} ...' -f $i, $tot) }
        }
        W ('Check vs {0}: {1} OK, {2} problems out of {3} files ({4:N0} s){5}' -f $refName, $okc, $bad.Count, $tot, ((Get-Date) - $t0).TotalSeconds, $(if ($SkipHash) { '  [sizes only]' } else { '' }))
        Fact ('mods files ok ' + $okc + '/' + $tot + ' problems ' + $bad.Count)
        $bad | Select-Object -First 60 | ForEach-Object { W ('   ' + $_) }
        if ($bad.Count -gt 60) { W ('   ... more: ' + ($bad.Count - 60)) }
        if ($bad.Count -gt 0) { Flag '!' ('Installation damaged/different: ' + $bad.Count + ' files. Run install_dlc.py again (--verify, then reinstall).') } else { W '  All installed files match: the DATA is the reference data.'; Flag 'i' 'Installed data identical to the reference: the defects do NOT come from the files but from exe/environment/graphics backend/fps.' }
        # extra files in mods\
        $extra = @(Get-ChildItem $mods -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName.Substring($mods.Length + 1).Replace('\', '/').ToLower() } | Where-Object { -not $ref.ContainsKey($_) })
        W ('Files in mods\ that are NOT part of the installation: ' + $extra.Count)
        $extra | Select-Object -First 25 | ForEach-Object { W ('   + ' + $_) }
        if ($extra.Count -gt 0) { Flag 'i' ('There are ' + $extra.Count + ' extra files in mods\ (other mods?): they can change the behaviour.') }
        # costume / doppelganger (trousers) and wall-run files
        W '--- key files (doppelganger costume, player):'
        foreach ($n in 'dlc_doppel_costume_a.drm', 'lara_doppelganger.drm', 'doppelganger.drm', 'doppelganger_casual.drm', 'dlc2_costumes.drm', 'dlc2_costumes_map.drm', 'player_tru_dlc2_extension.drm', 'co_dlc_lara.drm', 'dlc_dispatcher.drm') {
            $p = Join-Path $mods $n
            if (Test-Path $p) { $h = if ($SkipHash) { '(not computed)' } else { Md5Of $p }; $st = if ($exp.ContainsKey($n) -and -not $SkipHash) { if ($exp[$n] -eq $h) { 'ok' } else { 'DIFFERENT from the reference' } } else { '' }; W ('   {0,-34} {1}  {2}' -f $n, $h, $st) } else { W ('   {0,-34} ABSENT' -f $n) }
        }
        $bk = @(Get-ChildItem $g -Directory -Filter 'mods_backup_*' -ErrorAction SilentlyContinue); if ($bk.Count) { W ('Previous mods backup folders: ' + (($bk | ForEach-Object { $_.Name }) -join ', ')) }
    }

    Sec 'GAME SETTINGS (registry) AND SAVES' {
        foreach ($k in 'HKCU:\Software\Crystal Dynamics', 'HKCU:\Software\Eidos', 'HKLM:\SOFTWARE\WOW6432Node\Crystal Dynamics', 'HKLM:\SOFTWARE\WOW6432Node\Eidos') {
            if (Test-Path $k) {
                W ($k)
                Get-ChildItem $k -Recurse -ErrorAction SilentlyContinue | ForEach-Object {
                    W ('  ' + $_.Name)
                    try { (Get-ItemProperty $_.PSPath).PSObject.Properties | Where-Object { $_.Name -notmatch '^PS' } | ForEach-Object { $v = $_.Value; if ($v -is [byte[]]) { $v = 'bin(' + $v.Length + ')' }; W ('     {0} = {1}' -f $_.Name, $v) } } catch { }
                }
            }
        }
        $vs = $null; foreach ($k in 'HKCU:\Software\Crystal Dynamics\Tomb Raider: Underworld', 'HKCU:\Software\Eidos\Tomb Raider: Underworld') { if (Test-Path $k) { Get-ChildItem $k -Recurse -ErrorAction SilentlyContinue | ForEach-Object { try { $p = Get-ItemProperty $_.PSPath; if ($p.PSObject.Properties.Name -contains 'EnableVSync') { $vs = $p.EnableVSync } } catch { } } } }
        if ($vs -ne $null) { W ('EnableVSync = ' + $vs); if ($vs -eq 0) { Flag 'i' 'EnableVSync=0 in the game registry: no fps cap from the game.' } }
        $ud = Join-Path (Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $g))) 'userdata'
        if (Test-Path $ud) { Get-ChildItem $ud -Directory | ForEach-Object { $r = Join-Path $_.FullName '8140\remote'; if (Test-Path $r) { W ('Steam cloud saves ' + $r); Get-ChildItem $r -File -ErrorAction SilentlyContinue | Select-Object -First 30 | ForEach-Object { W ('   {0} {1} bytes {2}' -f $_.Name, $_.Length, $_.LastWriteTime.ToString('s')) } } } }
        if (Test-Path $ud) { $shots = @(Get-ChildItem (Join-Path $ud '*\760\remote\8140\screenshots') -File -Filter *.jpg -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 4); foreach ($sh in $shots) { try { Copy-Item $sh.FullName (Join-Path $Out ('steam_shot_' + $sh.Name)) -Force; W ('Steam screenshot copied: ' + $sh.Name) } catch { } } }
        $per = RegVal 'HKCU:\Software\Microsoft\DirectX\UserGpuPreferences' $exe; if ($per) { W ('GPU preference for tru.exe: ' + $per) }
        foreach ($lk in 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers', 'HKLM:\Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers') { $v = RegVal $lk $exe; if ($v) { W ('Compatibility for tru.exe (' + $lk.Substring(0, 4) + '): ' + $v); Flag 'i' ('Compatibility mode set on tru.exe: ' + $v) } }
    }

    Sec 'RECENT CRASHES AND ERRORS (last 30 days)' {
        $since = (Get-Date).AddDays(-30)
        try {
            $ev = @(Get-WinEvent -FilterHashtable @{ LogName = 'Application'; StartTime = $since; Id = 1000, 1001, 1002 } -ErrorAction SilentlyContinue | Where-Object { ($_.Id -ne 1001 -and $_.Properties.Count -gt 0 -and [string]$_.Properties[0].Value -match 'tru\.exe') -or ($_.Id -eq 1001 -and $_.Message -match 'tru\.exe|LiveKernelEvent') })
            W ('Application Error/WER events for tru.exe: ' + $ev.Count)
            $grp = @{}
            foreach ($e in $ev) {
                if ($e.Id -eq 1000 -and $e.Properties.Count -ge 8) {
                    # standard indices of event 1000 (language independent): 3 module, 6 exception code, 7 offset
                    $key = ('{0} | {1} | offset {2}' -f $e.Properties[3].Value, $e.Properties[6].Value, $e.Properties[7].Value)
                    if ($grp.ContainsKey($key)) { $grp[$key]++ } else { $grp[$key] = 1 }
                }
            }
            foreach ($k in $grp.Keys) { W ('   {0}x  {1}' -f $grp[$k], $k) }
            if ($grp.Count) { Flag '!' ('tru.exe crashes recorded by Windows: ' + (($grp.Keys | ForEach-Object { $_ }) -join ' ;; ')) }
            $ev | Select-Object -First 8 | ForEach-Object { W ('--- {0} id {1}' -f $_.TimeCreated.ToString('s'), $_.Id); W (($_.Message -split "`r?`n" | Select-Object -First 14) -join "`r`n") }
        } catch { W ('  reading the Application log failed: ' + $_.Exception.Message) }
        try {
            $gev = @()
            foreach ($pn in 'Display', 'nvlddmkm', 'amdkmdag', 'amdwddmg', 'igfx', 'Microsoft-Windows-WHEA-Logger') {
                try { $gev += @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; StartTime = $since; ProviderName = $pn } -MaxEvents 15 -ErrorAction Stop) } catch { }
            }
            $gev = @($gev | Sort-Object TimeCreated -Descending | Select-Object -First 25)
            W ('GPU-related system events (TDR/driver reset): ' + $gev.Count)
            foreach ($e in $gev) { W ('   {0}  {1} id {2}: {3}' -f $e.TimeCreated.ToString('s'), $e.ProviderName, $e.Id, (($e.Message -split "`r?`n")[0])) }
            if (@($gev | Where-Object { $_.ProviderName -match 'Display|nvlddmkm|amdkmdag|igfx' }).Count) { Flag '!' 'The display driver was reset (TDR) recently: also send the native Direct3D 9 test (option 3).' }
        } catch { W ('  reading the System log failed: ' + $_.Exception.Message) }
        $dd = @(); foreach ($d in 'C:\TRU_dumps', 'C:\TRU_dumps\wer', (Join-Path $env:LOCALAPPDATA 'CrashDumps'), (Join-Path $env:LOCALAPPDATA 'Microsoft\Windows\WER\ReportArchive')) { if (Test-Path $d) { $dd += Get-ChildItem $d -Recurse -File -Include '*.dmp', '*.wer' -ErrorAction SilentlyContinue } }
        $dd = @($dd | Where-Object { $_.Name -match 'tru' -or $_.DirectoryName -match 'TRU_dumps|tru' } | Sort-Object LastWriteTime -Descending)
        W ('tru.exe crash dumps/reports found: ' + $dd.Count)
        $dd | Select-Object -First 10 | ForEach-Object { W ('   {0}  {1:N0} MB  {2}' -f $_.LastWriteTime.ToString('s'), ($_.Length / 1MB), $_.FullName) }
        $copied = 0
        foreach ($d in ($dd | Where-Object { $_.Extension -eq '.dmp' -and $_.Length -lt 400MB } | Select-Object -First 2)) { try { Copy-Item $d.FullName (Join-Path $Out ('crash_' + $d.Name)) -Force; $copied++ } catch { } }
        if ($copied) { W ('   (copied to the output folder: ' + $copied + ')') }
        $ld = RegVal 'HKLM:\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps\tru.exe' 'DumpFolder'; W ('Windows automatic dumps for tru.exe: ' + $(if ($ld) { 'ENABLED in ' + $ld } else { 'not enabled (DIAG.bat > 5 to enable them)' }))
        $log = Get-ChildItem $g -Recurse -Include 'engine.log', 'ErrorHandler*.txt', '*.log' -ErrorAction SilentlyContinue | Where-Object { $_.Length -lt 20MB } | Select-Object -First 8
        foreach ($l in $log) { W ('game log: ' + $l.FullName + ' ' + $l.Length); try { Copy-Item $l.FullName (Join-Path $Out ('gamelog_' + $l.Name)) -Force } catch { } }
    }

    if (-not $SkipDxdiag) {
        Sec 'DXDIAG (Direct3D, driver, feature levels)' {
            $f = Join-Path $Out 'dxdiag.txt'; Remove-Item $f -ErrorAction SilentlyContinue
            try {
                $p = Start-Process dxdiag -ArgumentList '/whql:off', '/t', ('"' + $f + '"') -PassThru
                if (-not $p.WaitForExit(120000)) { try { Stop-Process -Id $p.Id -ErrorAction SilentlyContinue } catch { } }
            } catch { W ('  dxdiag failed: ' + $_.Exception.Message) }
            if (Test-Path $f) {
                $t = Get-Content $f
                $t | Where-Object { $_ -match 'DirectX Version|Card name:|Chip type:|Driver Version:|Driver Date|DDI Version|Feature Levels|Driver Model|Display Memory|Current Mode|Monitor Name|Native Mode|Hardware-Accelerated|DxDiag Version|Not Found|Problem Code|ProblemCode' } | Select-Object -First 40 | ForEach-Object { W ('  ' + $_.Trim()) }
                W '  (full dxdiag.txt in the output folder)'
            } else { W '  dxdiag.txt not created' }
        }
    }
}

# ================================================================ BACKEND A/B
function Do-Backend {
    $g = Find-Game; if (-not $g) { W 'Game folder not found.'; return }
    $state = Join-Path $g 'trudlcport_backend_swap.json'
    $src = Join-Path $Here 'backends\dgvoodoo_vm'
    function SaveState($s) { $s | ConvertTo-Json | Set-Content $state -Encoding UTF8 }
    if ($Action -eq 'restore') {
        if (-not (Test-Path $state)) { W 'No replacement to restore.'; return }
        $s = Get-Content $state -Raw | ConvertFrom-Json
        foreach ($f in @($s.copied)) { $p = Join-Path $g $f; if (Test-Path $p) { Remove-Item $p -Force; W ('removed ' + $f) } }
        foreach ($f in @($s.backed)) { $b = Join-Path $g ($f + '.diag_bak'); if (Test-Path $b) { Move-Item $b (Join-Path $g $f) -Force; W ('restored ' + $f) } }
        Remove-Item $state -Force; W 'Backend restored to how it was before.'; return
    }
    if (Test-Path $state) { W 'A replacement is already active: choose "restore" first.'; return }
    $copied = @(); $backed = @()
    foreach ($f in 'd3d9.dll', 'dgVoodoo.conf') { $p = Join-Path $g $f; if (Test-Path $p) { Move-Item $p ($p + '.diag_bak') -Force; $backed += $f; W ('backup: ' + $f + ' -> ' + $f + '.diag_bak') } }
    if ($Action -eq 'native') { W 'Removed d3d9.dll from the folder (if present): the game will use the Windows NATIVE Direct3D 9.' }
    elseif ($Action -eq 'dgvoodoo' -or $Action -eq 'dgvoodoo60') {
        $conf = if ($Action -eq 'dgvoodoo60') { 'dgVoodoo_60fps.conf' } else { 'dgVoodoo.conf' }
        Copy-Item (Join-Path $src 'D3D9.dll') (Join-Path $g 'd3d9.dll') -Force; $copied += 'd3d9.dll'
        Copy-Item (Join-Path $src $conf) (Join-Path $g 'dgVoodoo.conf') -Force; $copied += 'dgVoodoo.conf'
        W ('Installed dgVoodoo2 (D3D9.dll + ' + $conf + ', same pair as the VM' + $(if ($Action -eq 'dgvoodoo60') { ', FPSLimit 60' } else { ', FPSLimit 0' }) + ').')
    } else { W 'Unknown action.'; return }
    SaveState @{ action = $Action; time = (Get-Date -Format 's'); copied = $copied; backed = $backed }
    W 'Now start the game from Steam and try again (trousers / wall-run). To go back: option "restore".'
}

function Do-CrashDumps {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent(); $adm = (New-Object Security.Principal.WindowsPrincipal($id)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $adm) { W 'Administrator rights are required: restarting with an elevation request...'; Start-Process powershell.exe -Verb RunAs -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File "' + $MyInvocation.ScriptName + '" -Mode CrashDumps -Action ' + $Action) ; return }
    $k = 'HKLM:\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps\tru.exe'
    if ($Action -eq 'off') { Remove-Item $k -Force -ErrorAction SilentlyContinue; W 'Automatic dumps disabled.'; return }
    New-Item -ItemType Directory -Force 'C:\TRU_dumps\wer' | Out-Null
    New-Item -Path $k -Force | Out-Null
    New-ItemProperty $k -Name DumpFolder -Value 'C:\TRU_dumps\wer' -PropertyType ExpandString -Force | Out-Null
    New-ItemProperty $k -Name DumpCount -Value 3 -PropertyType DWord -Force | Out-Null
    New-ItemProperty $k -Name DumpType -Value 2 -PropertyType DWord -Force | Out-Null
    W 'Automatic dumps ENABLED for tru.exe in C:\TRU_dumps\wer (full, max 3, files can be 1-3 GB). If the game crashes, the dump is created automatically. Disable with DIAG.bat > 5 > off.'
}

# ================================================================ LIVE
function Do-Live {
    W ('trudlcport_diag LIVE  ' + (Get-Date -Format 's') + '  PowerShell ' + ([IntPtr]::Size * 8) + '-bit')
    if ([IntPtr]::Size -ne 4) { W 'WARNING: 64-bit PowerShell: dumps of the game (32-bit) will have unusable thread contexts. Use DIAG.bat (it starts SysWOW64).' }
    $cs = Join-Path $Here 'TruLive.cs'
    if (-not (Test-Path $cs)) { W 'TruLive.cs missing.'; return }
    try { Add-Type -Path $cs -ReferencedAssemblies 'System.Core', 'System.Drawing', 'System.Windows.Forms' -IgnoreWarnings -ErrorAction Stop }
    catch { W ('Compiling TruLive.cs failed (antivirus/policy?): ' + $_.Exception.Message); W 'If Defender blocked the script: see README.txt, section "Antivirus".'; return }
    $stop = Join-Path $Out 'STOP.txt'; Remove-Item $stop -ErrorAction SilentlyContinue
    W ''
    W 'INSTRUCTIONS: 1) start the game from Steam (DLC2 for the wall-run). 2) Play normally.'
    W '  key +  = MARKER: press it ONCE just before the attempt (wall-run, ledge...); sampling is then dense for 20 s.'
    W '  key e-grave = ARMED DUMP: after 6 s (beep) it takes a screenshot + full dump (the game freezes for 10-60 s): use it ONCE on the defect.'
    W '  To finish: close the game (the tool exits by itself after 20 s) or press Ctrl+C in this window.'
    W ''
    $sum = ''
    try { $sum = [TruLive]::Run($Out, $Stamp, $MarkVk, $DumpVk, $DumpMode, $stop, $IdleExitSec) }
    finally {
        if ($sum) { W ''; W $sum }
        # compress the dumps (separate from the main zip)
        try { Add-Type -AssemblyName System.IO.Compression.FileSystem } catch { }
        foreach ($d in (Get-ChildItem $Out -Filter *.dmp -ErrorAction SilentlyContinue)) {
            $z = $d.FullName + '.zip'
            if (-not (Test-Path $z)) { try { Write-Host ('  compressing ' + $d.Name + ' ...'); $za = [IO.Compression.ZipFile]::Open($z, 'Create'); [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($za, $d.FullName, $d.Name, 'Optimal'); $za.Dispose() } catch { W ('  compression failed: ' + $_.Exception.Message) } }
        }
        if (-not $NoPrompt) {
            try {
                $n = Read-Host 'Free notes (what you saw, where, when; Enter to skip)'
                if ($n) { [IO.File]::WriteAllText((Join-Path $Out ('NOTE_' + $Stamp + '.txt')), $n, $Utf8) }
            } catch { }
            try { Do-Zip } catch { }     # also after Ctrl+C (the finally block runs)
        }
    }
}

# ================================================================ ZIP
function Do-Zip {
    try { Add-Type -AssemblyName System.IO.Compression.FileSystem } catch { }
    if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }
    $za = [IO.Compression.ZipFile]::Open($ZipPath, 'Create'); $n = 0
    foreach ($f in (Get-ChildItem $Out -Recurse -File)) {
        if ($f.Length -gt 300MB) { continue }
        $rel = $f.FullName.Substring($Out.Length).TrimStart('\')
        try { [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($za, $f.FullName, $rel, 'Optimal'); $n++ } catch { }
    }
    $za.Dispose()
    $big = @(Get-ChildItem $Out -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.Length -gt 300MB -and $_.Extension -ne '.dmp' } )
    if (-not $big.Count) { $big = @(Get-ChildItem $Out -Recurse -File -Filter *.dmp -ErrorAction SilentlyContinue | Where-Object { $_.Length -gt 300MB }) }
    Write-Host ''
    Write-Host ('Zip ready: {0}  ({1} files, {2:N1} MB)' -f $ZipPath, $n, ((Get-Item $ZipPath).Length / 1MB))
    foreach ($b in $big) { Write-Host ('Dump to send SEPARATELY (too large for the zip): {0}  ({1:N0} MB)' -f $b.FullName, ($b.Length / 1MB)) }
}

# ================================================================ main
try {
    switch ($Mode) {
        'Offline' {
            Do-Offline
            Hdr 'SUMMARY'
            if ($script:Facts.Count) { $script:Facts | ForEach-Object { W ('  - ' + $_) } }
            if ($script:Find.Count) { W ''; $script:Find | ForEach-Object { W ('  ' + $_) } } else { W '  no particular findings.' }
            $sin = Join-Path $Out ('SINTESI_offline_' + $Stamp + '.txt'); Copy-Item $script:Rep $sin -Force
            Do-Zip
        }
        'Live' { Do-Live }
        'Backend' { Do-Backend }
        'CrashDumps' { Do-CrashDumps }
        'Zip' { Do-Zip }
    }
} catch { Write-Host ('ERROR: ' + $_.Exception.Message); Write-Host $_.ScriptStackTrace; try { Do-Zip } catch { } }

