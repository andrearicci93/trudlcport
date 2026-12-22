<#
TruExtras.ps1 - small window to switch the installed extras (Tru*.asi next to tru.exe) on and off.

  TruExtras.bat                         open the window (finds the Steam install)
  TruExtras.ps1 -Game <folder>          use this game folder
  TruExtras.ps1 -List                   print the state of every extra and leave
  TruExtras.ps1 -Render <file.png>      draw the window into a picture and leave (changes nothing)
  TruExtras.ps1 -SelfTest               test on a made-up folder in %TEMP%; exit 0 = pass

What it does: off = the plugin file is renamed Name.asi -> Name.asi.off (the ASI loader skips it), on = the name is put
back and, when the plugin has its own switch, Enabled=1 is set in its ini. A few plugins have an option of their own: a
second box under the plugin, which sets that 0/1 value in the ini (only shown when the ini has it). It never deletes or overwrites a file, keeps
every other ini setting, does not touch the core (ModLoader, mods, tru.exe) and refuses while the game is running.
It does not install anything: only plugins already in the game folder are listed.
#>
param([string]$Game, [switch]$List, [string]$Render, [switch]$SelfTest)
$ErrorActionPreference = 'Stop'
$It = (Get-UICulture).TwoLetterISOLanguageName -eq 'it'
function T([string]$En, [string]$Ita) { if ($It) { $Ita } else { $En } }

# Known plugins: ini section that holds "Enabled" (empty = no switch of its own), group, title, description.
$Known = [ordered]@{
    TruDoF          = @('DoF', 'extra', (T 'Xbox 360 depth of field' 'Profondità di campo Xbox 360'), (T 'Distant areas blurred as much as on the Xbox.' 'Sfoca le zone lontane quanto la Xbox.'))
    TruMotionBlur   = @('MotionBlur', 'extra', (T 'Xbox 360 motion blur (test)' 'Motion blur Xbox 360 (prova)'), (T 'Trail on fast weapons, gadgets and the motorcycle.' 'Scia su armi, gadget e moto in movimento.'))
    TruXboxGamma    = @('Gamma', 'extra', (T 'Xbox 360 colours' 'Colori Xbox 360'), (T 'Contrast and gamma of the Xbox.' 'Contrasto e gamma della Xbox.'))
    TruFlashShadow  = @('FlashShadow', 'extra', (T 'Flashlight shadows' 'Ombre della torcia'), (T 'The flashlight casts shadows.' 'La torcia proietta le ombre.'))
    TruFlashParity  = @('FlashParity', 'extra', (T 'Xbox 360 flashlight shadows (test)' 'Ombre della torcia Xbox 360 (prova)'), (T 'As on the Xbox: Lara and her gear cast none. Replaces "Flashlight shadows".' 'Come su Xbox: Lara e la sua attrezzatura non ne fanno. Sostituisce "Ombre della torcia".'))
    TruShadowHD     = @('', 'extra', (T 'High-resolution shadows' 'Ombre ad alta risoluzione'), (T 'Sharper shadows; heavy on integrated graphics.' 'Ombre più nitide; pesante sulle schede integrate.'))
    TruAspect       = @('', 'extra', (T 'Ultrawide support' 'Schermi ultrawide'), (T 'Correct menus, PDA and videos at 21:9 and 32:9.' 'Menu, PDA e filmati corretti in 21:9 e 32:9.'))
    TruPhotoMode    = @('PhotoMode', 'extra', (T 'Photo mode' 'Modalità foto'), (T 'Free camera, freeze and screenshots. F10 or L3+R3.' 'Telecamera libera, pausa e foto. F10 o L3+R3.'))
    TruAchievements = @('Achievements', 'extra', (T 'Local achievements' 'Obiettivi locali'), (T 'The Xbox achievements, shown in game.' 'Gli obiettivi Xbox, mostrati in gioco.'))
    TruQoL          = @('TruQoL', 'extra', (T '60 fps limiter' 'Limite a 60 fps'), (T 'Keeps the game at 60 frames per second.' 'Tiene il gioco a 60 fotogrammi al secondo.'))
    TruSkipIntro    = @('SkipIntro', 'extra', (T 'Skip intro videos' 'Salta i video iniziali'), (T 'Goes straight to the menu.' 'Va subito al menu.'))
    TruUnlockAll    = @('UnlockAll', 'extra', (T 'All outfits unlocked (cheat)' 'Tutti i costumi sbloccati (trucco)'), (T 'Every outfit can be chosen.' 'Si può scegliere ogni costume.'))
    TruMenu         = @('Menu', 'tool', (T 'Debug menu' 'Menu di debug'), (T 'For testing only.' 'Solo per le prove.'))
    TruLink         = @('TruLink', 'tool', (T 'Live link' 'Collegamento live'), (T 'For testing only: lets tools talk to the game.' 'Solo per le prove: collega gli strumenti al gioco.'))
}
# Options: a 0/1 value in the plugin's ini section, shown under the plugin: key, title, description.
$Options = @{
    TruDoF = @('Cinematic', (T 'Focus on the character in cutscenes' 'Fuoco sul personaggio nelle cutscene'), (T 'An addition: the original does not have it, on the Xbox either.' 'Un''aggiunta: l''originale non ce l''ha, neanche su Xbox.'))
}
# Two plugins for the same thing: ticking one in the window clears the other.
$Instead = @{ TruFlashParity = 'TruFlashShadow'; TruFlashShadow = 'TruFlashParity' }
# Builds known to stop the game from starting: can be switched off, not on.
$Broken = @{ '22719c83547c76f11732747acf177fa3' = (T 'This version (0.2) stops the game from starting: update to 0.2.1.' "Questa versione (0.2) non fa partire il gioco: serve la 0.2.1.") }

$Latin1 = [Text.Encoding]::GetEncoding(28591)   # one byte = one character, so an ini is written back unchanged

function Get-IniSwitch([string]$Path, [string]$Section, [string]$Key = 'Enabled') {
    # position and value of <Key>= in [Section]; $null when there is none
    if (-not $Section -or -not (Test-Path -LiteralPath $Path)) { return $null }
    $text = $Latin1.GetString([IO.File]::ReadAllBytes($Path))
    $head = [regex]::Match($text, '(?mi)^[ \t]*\[' + [regex]::Escape($Section) + '\]')
    if (-not $head.Success) { return $null }
    $from = $head.Index + $head.Length
    $next = [regex]::Match($text.Substring($from), '(?m)^[ \t]*\[')
    $body = if ($next.Success) { $text.Substring($from, $next.Index) } else { $text.Substring($from) }
    $m = [regex]::Match($body, '(?mi)^[ \t]*' + [regex]::Escape($Key) + '[ \t]*=[ \t]*([^\s;]*)')
    if (-not $m.Success) { return $null }
    [pscustomobject]@{ Text = $text; At = $from + $m.Groups[1].Index; Len = $m.Groups[1].Length; On = ($m.Groups[1].Value -match '^[1-9ty]') }
}

function Get-Extras([string]$Folder) {
    $names = @(Get-ChildItem -LiteralPath $Folder -File | Where-Object { $_.Name -match '^Tru\w+\.asi(\.off)?$' } |
        ForEach-Object { $_.Name -replace '\.asi(\.off)?$', '' } | Sort-Object -Unique)
    $ordered = @($Known.Keys | Where-Object { $names -contains $_ }) + @($names | Where-Object { -not $Known.Contains($_) })
    foreach ($n in $ordered) {
        $k = $Known[$n]; if (-not $k) { $k = @('', 'other', $n, (T 'Unknown plugin.' 'Plugin non riconosciuto.')) }
        $on = Join-Path $Folder "$n.asi"; $off = "$on.off"; $ini = Join-Path $Folder "$n.ini"
        $hasOn = Test-Path -LiteralPath $on; $hasOff = Test-Path -LiteralPath $off
        $sw = Get-IniSwitch $ini $k[0]
        $o = $Options[$n]; $optSw = if ($o) { Get-IniSwitch $ini $k[0] $o[0] }
        $opt = if ($optSw) { [pscustomobject]@{ Key = $o[0]; Title = $o[1]; Text = $o[2]; On = $optSw.On } }
        $note = ''; $lock = $false
        $file = if ($hasOn) { $on } else { $off }
        $bad = $null
        try { $bad = $Broken[(Get-FileHash -LiteralPath $file -Algorithm MD5).Hash.ToLower()] } catch { }   # in use: not checked
        if ($hasOn -and $hasOff) { $lock = $true; $note = T "Both $n.asi and $n.asi.off exist: remove one by hand." "Ci sono sia $n.asi sia $n.asi.off: togline uno a mano." }
        elseif ($bad) { $note = $bad; $lock = -not $hasOn }
        [pscustomobject]@{ Name = $n; Section = $k[0]; Group = $k[1]; Title = $k[2]; Text = $k[3]; Note = $note; Locked = $lock
            On = ($hasOn -and (-not $sw -or $sw.On)); File = $on; Ini = $ini; Option = $opt }
    }
}

function Set-IniSwitch($Switch, [string]$Path, [bool]$On) {
    $value = if ($On) { '1' } else { '0' }
    [IO.File]::WriteAllBytes($Path, $Latin1.GetBytes($Switch.Text.Remove($Switch.At, $Switch.Len).Insert($Switch.At, $value)))
}

function Set-Option($Extra, [bool]$On) {
    if ($Extra.Locked) { throw $Extra.Note }
    $sw = Get-IniSwitch $Extra.Ini $Extra.Section $Extra.Option.Key   # read again: Set-Extra may have changed the ini
    if ($sw -and $sw.On -ne $On) { Set-IniSwitch $sw $Extra.Ini $On }
}

function Set-Extra($Extra, [bool]$On) {
    if ($Extra.Locked) { throw $Extra.Note }
    $off = "$($Extra.File).off"
    if ($On) {
        $sw = Get-IniSwitch $Extra.Ini $Extra.Section
        if ($sw -and -not $sw.On) { Set-IniSwitch $sw $Extra.Ini $true }
        if (-not (Test-Path -LiteralPath $Extra.File)) { [IO.File]::Move($off, $Extra.File) }   # Move never overwrites
    }
    elseif (Test-Path -LiteralPath $Extra.File) { [IO.File]::Move($Extra.File, $off) }
}

function Test-GameRunning([string]$Folder) {
    foreach ($p in @(Get-Process -Name 'tru' -ErrorAction SilentlyContinue)) {
        try { if ((Split-Path $p.Path) -eq $Folder.TrimEnd('\')) { return $true } } catch { return $true }
    }
    $false
}

function Find-Game {
    $steam = (Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath
    if (-not $steam) { return $null }
    $roots = @($steam); $vdf = Join-Path $steam 'steamapps\libraryfolders.vdf'
    if (Test-Path -LiteralPath $vdf) {
        $roots += [regex]::Matches([IO.File]::ReadAllText($vdf), '"path"\s+"([^"]+)"') | ForEach-Object { $_.Groups[1].Value -replace '\\\\', '\' }
    }
    foreach ($r in $roots) {
        $g = [IO.Path]::Combine($r, 'steamapps\common\Tomb Raider Underworld')   # Combine: a library may be on a missing drive
        if ([IO.File]::Exists([IO.Path]::Combine($g, 'tru.exe'))) { return [IO.Path]::GetFullPath($g) }
    }
}

function Invoke-SelfTest {
    $script:fail = 0
    function Check($what, $ok) { if ($ok) { "pass  $what" } else { $script:fail++; "FAIL  $what" } }
    $d = Join-Path ([IO.Path]::GetTempPath()) ('truextras_' + [guid]::NewGuid().ToString('N')); [void](New-Item -ItemType Directory $d)
    $ini = "; caf$([char]0xe9) Enabled=0`r`n[Other]`r`nEnabled=0`r`n[DoF]`r`n; Enabled=0 comment`r`nEnabled=0 ; tail`r`nProbe=1`n"
    foreach ($f in 'TruDoF.asi', 'TruPhotoMode.asi.off', 'TruFoo.asi', 'TruLink.asi', 'TruLink.asi.off', 'ModLoader.asi', 'TruDoF.asi.01') { [IO.File]::WriteAllText("$d\$f", $f) }
    [IO.File]::WriteAllBytes("$d\TruDoF.ini", $Latin1.GetBytes($ini))
    $e = @{}; Get-Extras $d | ForEach-Object { $e[$_.Name] = $_ }
    Check 'lists the four plugins, not ModLoader nor .asi.01' ((($e.Keys | Sort-Object) -join ',') -eq 'TruDoF,TruFoo,TruLink,TruPhotoMode')
    Check 'loaded with Enabled=0 counts as off' (-not $e.TruDoF.On)
    Check 'no ini switch: loaded = on' $e.TruFoo.On
    Check 'renamed file = off' (-not $e.TruPhotoMode.On)
    Check 'both names present = locked' $e.TruLink.Locked
    $threw = $false; try { Set-Extra $e.TruLink $false } catch { $threw = $true }
    Check 'locked extra is refused, both files kept' ($threw -and (Test-Path "$d\TruLink.asi") -and (Test-Path "$d\TruLink.asi.off"))
    Set-Extra $e.TruDoF $true
    $want = $ini.Replace("Enabled=0 ; tail", "Enabled=1 ; tail")
    Check 'on: only that Enabled changed, every other byte kept' ($Latin1.GetString([IO.File]::ReadAllBytes("$d\TruDoF.ini")) -ceq $want)
    Check 'no option when the ini has no such key' (-not $e.TruDoF.Option)
    $want += "Cinematic = 0`r`n"; [IO.File]::WriteAllBytes("$d\TruDoF.ini", $Latin1.GetBytes($want))
    $dof = Get-Extras $d | Where-Object Name -eq 'TruDoF'
    Check 'option found, off' ($dof.Option -and -not $dof.Option.On)
    Set-Option $dof $true
    Check 'option on: only that value changed' ($Latin1.GetString([IO.File]::ReadAllBytes("$d\TruDoF.ini")) -ceq $want.Replace('Cinematic = 0', 'Cinematic = 1'))
    $dof = Get-Extras $d | Where-Object Name -eq 'TruDoF'; $wasOn = $dof.Option.On; Set-Option $dof $false
    Check 'option off again: back to the same bytes, plugin still on' ($wasOn -and $dof.On -and $Latin1.GetString([IO.File]::ReadAllBytes("$d\TruDoF.ini")) -ceq $want)
    Set-Extra $e.TruPhotoMode $true; Set-Extra $e.TruFoo $false
    Check 'on renames back, content kept' ([IO.File]::ReadAllText("$d\TruPhotoMode.asi") -eq 'TruPhotoMode.asi.off' -and -not (Test-Path "$d\TruPhotoMode.asi.off"))
    Check 'off renames' ((Test-Path "$d\TruFoo.asi.off") -and -not (Test-Path "$d\TruFoo.asi"))
    $Broken[(Get-FileHash "$d\TruFoo.asi.off" -Algorithm MD5).Hash.ToLower()] = 'bad build'
    $foo = Get-Extras $d | Where-Object Name -eq 'TruFoo'
    Check 'known bad build cannot be switched on' ($foo.Locked -and $foo.Note -eq 'bad build')
    Check 'seven plugin files and one ini still there' (@(Get-ChildItem $d -File).Count -eq 8)
    Remove-Item -LiteralPath $d -Recurse -Force
    if ($script:fail) { "SELFTEST FAIL ($script:fail)"; exit 1 }
    'SELFTEST PASS'; exit 0
}

if ($SelfTest) { Invoke-SelfTest }
if (-not $Game) { $Game = Find-Game }
if ($List) {
    if (-not $Game) { throw 'game folder not found, use -Game' }
    Get-Extras $Game | Select-Object Name, On, Locked, Title, Note | Format-Table -AutoSize | Out-String -Width 200
    exit 0
}

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -Namespace Tru -Name Dpi -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[void][Tru.Dpi]::SetProcessDPIAware()
[Windows.Forms.Application]::EnableVisualStyles()
$AppTitle = 'Tomb Raider Underworld - Extra'
function Show-Message([string]$Text, [string]$Icon = 'Warning') { [void][Windows.Forms.MessageBox]::Show($Text, $AppTitle, 'OK', $Icon) }

if (-not $Game -or -not (Test-Path -LiteralPath (Join-Path $Game 'tru.exe'))) {
    $dlg = New-Object Windows.Forms.FolderBrowserDialog
    $dlg.Description = T 'Choose the game folder (the one with tru.exe)' 'Scegli la cartella del gioco (quella con tru.exe)'
    if ($dlg.ShowDialog() -ne 'OK') { exit 1 }
    $Game = $dlg.SelectedPath
    if (-not (Test-Path -LiteralPath (Join-Path $Game 'tru.exe'))) { Show-Message (T 'There is no tru.exe in that folder.' 'In quella cartella non c''è tru.exe.'); exit 1 }
}

$g = [Drawing.Graphics]::FromHwnd([IntPtr]::Zero); $script:Dpi = $g.DpiX / 96; $g.Dispose()
function Px([int]$v) { [int]($v * $script:Dpi) }
$form = New-Object Windows.Forms.Form
$form.Text = $AppTitle; $form.StartPosition = 'CenterScreen'; $form.FormBorderStyle = 'FixedDialog'; $form.MaximizeBox = $false
$form.BackColor = [Drawing.Color]::White; $form.Font = New-Object Drawing.Font('Segoe UI', 9.5)
$form.ClientSize = New-Object Drawing.Size((Px 480), (Px 560))
$bold = New-Object Drawing.Font('Segoe UI Semibold', 10.5)
$panel = New-Object Windows.Forms.Panel
$panel.AutoScroll = $true
$form.Controls.Add($panel)
$boxes = @{}; $optionBoxes = @{}

function New-Label([string]$Text, [int]$X, [int]$Y, [Drawing.Color]$Color) {
    $l = New-Object Windows.Forms.Label
    $l.Text = $Text; $l.ForeColor = $Color; $l.AutoSize = $true; $l.UseMnemonic = $false
    $l.MaximumSize = New-Object Drawing.Size((Px 400), 0); $l.Location = New-Object Drawing.Point((Px $X), $Y)
    $panel.Controls.Add($l); $l
}
function Update-Rows {
    $panel.Controls.Clear(); $boxes.Clear(); $optionBoxes.Clear(); $script:extras = @(Get-Extras $Game); $y = Px 12; $group = 'extra'
    if (-not $script:extras) { [void](New-Label (T 'No extra is installed in this folder.' 'In questa cartella non è installato nessun extra.') 20 $y ([Drawing.Color]::DimGray)); $y += Px 40 }
    foreach ($x in $script:extras) {
        if ($x.Group -ne $group) {
            $group = $x.Group
            $name = if ($group -eq 'tool') { T 'Testing tools' 'Strumenti di prova' } else { T 'Other plugins' 'Altri plugin' }
            $h = New-Label $name 18 ($y + (Px 4)) ([Drawing.Color]::Gray); $y = $h.Bottom + (Px 8)
        }
        $c = New-Object Windows.Forms.CheckBox
        $c.Text = $x.Title; $c.Font = $bold; $c.AutoSize = $true; $c.UseMnemonic = $false; $c.Checked = $x.On; $c.Enabled = -not $x.Locked
        $c.Location = New-Object Drawing.Point((Px 20), $y); $panel.Controls.Add($c); $boxes[$x.Name] = $c
        if ($Instead[$x.Name]) {
            $c.Tag = $Instead[$x.Name]
            $c.Add_CheckedChanged({ if ($this.Checked -and $boxes[$this.Tag]) { $boxes[$this.Tag].Checked = $false } })
        }
        $l = New-Label $x.Text 38 ($c.Bottom) ([Drawing.Color]::DimGray); $y = $l.Bottom
        if ($x.Note) { $l = New-Label $x.Note 38 $y ([Drawing.Color]::Firebrick); $y = $l.Bottom }
        if ($x.Option) {
            $o = New-Object Windows.Forms.CheckBox
            $o.Text = $x.Option.Title; $o.AutoSize = $true; $o.UseMnemonic = $false; $o.Checked = $x.Option.On
            $o.Enabled = $c.Enabled -and $c.Checked   # an option does nothing while its plugin is off
            $o.Location = New-Object Drawing.Point((Px 40), ($y + (Px 4))); $panel.Controls.Add($o); $optionBoxes[$x.Name] = $o
            $c.Name = $x.Name
            $c.Add_CheckedChanged({ $optionBoxes[$this.Name].Enabled = $this.Checked })
            $l = New-Label $x.Option.Text 58 ($o.Bottom) ([Drawing.Color]::DimGray); $y = $l.Bottom
        }
        $y += Px 10
    }
    $script:rowsHeight = $y
}
function Save-Extras {
    if (Test-GameRunning $Game) { Show-Message (T 'Close the game first.' 'Prima chiudi il gioco.'); return $false }
    try {
        foreach ($x in $script:extras) { if (-not $x.Locked -and $boxes[$x.Name].Checked -ne $x.On) { Set-Extra $x $boxes[$x.Name].Checked } }
        foreach ($x in $script:extras) { if ($x.Option -and -not $x.Locked -and $optionBoxes[$x.Name].Checked -ne $x.Option.On) { Set-Option $x $optionBoxes[$x.Name].Checked } }
    }
    catch { Show-Message ((T 'Not everything was saved: ' 'Non ho salvato tutto: ') + $_.Exception.Message) 'Error'; Update-Rows; return $false }
    Update-Rows; $true
}

$status = New-Object Windows.Forms.Label
$status.AutoSize = $false; $status.TextAlign = 'MiddleLeft'; $status.ForeColor = [Drawing.Color]::SeaGreen
$save = New-Object Windows.Forms.Button; $save.Text = T 'Save' 'Salva'
$play = New-Object Windows.Forms.Button; $play.Text = T 'Save and play' 'Salva e gioca'
foreach ($b in $save, $play) { $b.Size = New-Object Drawing.Size((Px 116), (Px 32)); $b.BackColor = [Drawing.SystemColors]::Control }
$form.Controls.AddRange(@($status, $save, $play)); $form.AcceptButton = $save
$save.Add_Click({ $status.Text = ''; if (Save-Extras) { $status.Text = T 'Saved' 'Salvato' } })
$play.Add_Click({
        $status.Text = ''
        if (Save-Extras) {
            if ($Game -like '*\steamapps\common\*') { Start-Process 'steam://rungameid/8140' } else { Start-Process (Join-Path $Game 'tru.exe') -WorkingDirectory $Game }
            $form.Close()
        }
    })
Update-Rows
$limit = [int]([Windows.Forms.Screen]::PrimaryScreen.WorkingArea.Height * 0.8)
$height = [Math]::Min($script:rowsHeight + (Px 4), $limit)
$form.ClientSize = New-Object Drawing.Size((Px 480), ($height + (Px 56)))
$panel.SetBounds(0, 0, (Px 480), $height)
$status.SetBounds((Px 20), ($height + (Px 12)), (Px 190), (Px 32))
$save.Location = New-Object Drawing.Point((Px 220), ($height + (Px 12)))
$play.Location = New-Object Drawing.Point((Px 344), ($height + (Px 12)))

if ($Render) {
    $form.Show(); [Windows.Forms.Application]::DoEvents()
    $bmp = New-Object Drawing.Bitmap($form.Width, $form.Height)
    $form.DrawToBitmap($bmp, (New-Object Drawing.Rectangle(0, 0, $form.Width, $form.Height)))
    $bmp.Save($Render); $form.Close(); exit 0
}
[void]$form.ShowDialog()
