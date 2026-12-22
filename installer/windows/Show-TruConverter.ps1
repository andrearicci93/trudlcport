#Requires -Version 5.1
<#
.SYNOPSIS
    trudlcport converter, window face (WPF): the same checks and installs as Invoke-TruConverter.ps1, with fields, one
    row per tool, progress bar, log and summary. Light / dark mode, languages from language files with flags.

.DESCRIPTION
    Working name, like the converter. One engine, two faces: the window loads Invoke-TruConverter.ps1 with -NoRun
    (functions and tables only) and calls the same functions; there is no second logic here. Every run (Check, Apply,
    the search for the game at start) runs in its own background runspace, so the window never blocks; the engine
    hands log lines, rows and progress through a queue that a timer of the window reads.

    Troubleshooting: the button runs the engine with -Diagnose (Get-TruDiagnosis.ps1, read only) in the background;
    while the game runs it asks to move the camera (frame rate measurement); afterwards the summary shows the report
    and zip paths and the button "Open folder" opens the report folder.

    Check changes nothing (like the terminal without -Apply). Apply installs missing tools after a confirmation, as
    chosen per tool row with the button "Install / Path" (install, use a path, skip, or ask during the run), runs the
    build steps in the work folder and writes into the game folder only after one more question (every replaced file
    is kept with a time suffix). Verify checks the installed files against the install record, Restore undoes the
    last install after a question. Questions of the engine (e.g. a SHA-256 that differs from the source) appear as a
    dialog.

    Build steps: the list "Build steps" shows the steps of converter\steps.psd1 (the same file and reader as the
    engine, converter\TruConverterChain.ps1) with their state; a step's window text is the key Step.<id> of the
    language files, else the English title of the step file.

    Extras: the group "Extras" lists the manifests extras\<id>\extra.json (the same reader as the engine,
    converter\TruConverterExtras.ps1): one switch per extra with name, version, category, default and a status dot; the
    tooltip shows what the manifest says was tested, the source and the files. The buttons run the engine with
    -CheckExtras (the upstream gate tools/extras_check.py on the installed tru.exe), -Extras <chosen> -Install /
    -Verify / -Restore - the same functions as the terminal. Install and remove ask again in the engine.

    Languages: every window text comes from lang\TruConverter.<code>.xml. The file marked reference="true" (English)
    is complete and decides which keys exist; a key missing in another language shows the reference text and writes
    one "missing key" line into the window log. A new language is a new file, no code change: the flags are built from
    the files found. -CheckLanguages compares all files with the reference (missing / extra keys, placeholders {0}).
    Texts of the engine (row details, log lines) stay English, as in the terminal.

    Light / dark: the default follows the Windows app mode (registry AppsUseLightTheme, read only); the sun / moon
    button in the head switches for this window only.

    Nothing is saved: no settings file, language and mode are not remembered. One log file per window run in
    <work folder>\logs\Show-TruConverter_<time>.log; the engine writes its own log next to it.

.PARAMETER GameDir
    Game folder (with tru.exe); counts as confirmed.
.PARAMETER DlcDir
    Folder with the Xbox 360 DLC files (subfolders are searched).
.PARAMETER WorkDir
    Work folder (state.json, logs, bin, venv). Default: the converter's default (trudlcport-work next to the scripts).
.PARAMETER Language
    Language code of a language file (e.g. de, en, it); default: the Windows display language if a file exists for it,
    else the reference language.
.PARAMETER Theme
    system (default: the Windows app mode), light or dark. Not saved.
.PARAMETER LangDir
    Folder of the language files; default: lang next to this script (tests use other folders).
.PARAMETER StepsFile
    The step file (default: converter\steps.psd1 next to this script); handed to the engine.
.PARAMETER ExtrasDir
    The extras folder (extras\<id>\extra.json); default: extras\ of the repository; handed to the engine.
.PARAMETER AutoCheck
    Start "Check" when the window opens.
.PARAMETER CheckLanguages
    No window: compare every language file with the reference and print the result; exit code 0 = all good, 1 = a
    problem (missing / extra / empty / doubled keys, placeholders that differ, unreadable file, code or reference
    marker wrong, a key the window uses that the reference lacks).
.PARAMETER TestSnapshot
    Tests only: PNG path. After the first run the window saves an image of itself (only the window, rendered by WPF,
    nothing else on the screen) and closes. Engine questions get their default answer, Apply is refused; the window
    closes itself after 300 s at the latest.
.PARAMETER TestToggle
    Tests only, with -TestSnapshot: after the first image switch the mode and the language in code (as the sun / moon
    button and the next flag do) and save a second image <name>_toggled.png.
.PARAMETER TestMock
    Tests only: handed to the engine (see Invoke-TruConverter.ps1).
.PARAMETER TestRender
    Tests only: PNG path. The window is built but never shown (no window on the screen, no engine run): fields, tool
    rows and the build step list are laid out at 1100 x 980 and saved as an image, then the script ends.
.PARAMETER TestState
    Tests only, with -TestRender: a state.json of the engine; its build steps (chain.steps) fill the step list, its
    extras results (extras) the extras list.
.PARAMETER Trace
    PowerShell line trace (Set-PSDebug -Trace 1) for the window and the engine.
.PARAMETER NoWindow
    Only define functions and texts, no window (for tests).
.PARAMETER WhatIf
    Every run of the engine from this window only plans: nothing is installed, built or written into the game folder
    (the engine's -WhatIf). The window log is written.

.EXAMPLE
    powershell.exe -NoProfile -STA -File .\Show-TruConverter.ps1
.EXAMPLE
    powershell.exe -NoProfile -STA -File .\Show-TruConverter.ps1 -DlcDir '..\xbox-content' -Theme dark -AutoCheck
.EXAMPLE
    powershell.exe -NoProfile -File .\Show-TruConverter.ps1 -CheckLanguages
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$GameDir,
    [string]$DlcDir,
    [string]$WorkDir,
    [string]$Language = '',
    [ValidateSet('system', 'light', 'dark')][string]$Theme = 'system',
    [string]$LangDir,
    [string]$StepsFile,
    [string]$ExtrasDir,
    [switch]$AutoCheck,
    [switch]$CheckLanguages,
    [string]$TestSnapshot,
    [switch]$TestToggle,
    [string]$TestMock,
    [string]$TestRender,
    [string]$TestState,
    [switch]$Trace,
    [switch]$NoWindow
)

$ErrorActionPreference = 'Stop'
if ($PSBoundParameters.ContainsKey('Debug')) { $DebugPreference = 'Continue' }
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase, System.Windows.Forms

$GuiDir = $PSScriptRoot
$GuiScriptPath = $PSCommandPath
$EnginePath = Join-Path $GuiDir 'Invoke-TruConverter.ps1'
$ChainScriptPath = Join-Path $GuiDir 'converter\TruConverterChain.ps1'
$StepsPath = if ($StepsFile) { [IO.Path]::GetFullPath($StepsFile) } else { Join-Path $GuiDir 'converter\steps.psd1' }
$ExtrasScriptPath = Join-Path $GuiDir 'converter\TruConverterExtras.ps1'
$ExtrasPath = if ($ExtrasDir) { [IO.Path]::GetFullPath($ExtrasDir) } else { Join-Path (Split-Path -Parent (Split-Path -Parent $GuiDir)) 'extras' }
$LanguageFolder = if ($LangDir) { $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($LangDir) } else { Join-Path $GuiDir 'lang' }
$LanguageFilter = 'TruConverter.*.xml'
$Script:GuiLogFile = $null
$Script:Lang = ''
$Script:RefLang = ''
$Script:Languages = @{}
$Script:MissingSeen = @{}
$Script:FlagButtons = @{}
$Script:ThemeName = 'light'
$Script:Controls = @{}
$Script:BoundTexts = @{}
$Script:Job = $null
$Script:Sync = $null
$Script:Asking = $false
$Script:ToolChoices = @{}
$Script:ToolStates = @{}
$Script:ToolColors = @{}
$Script:SummaryRows = New-Object 'System.Collections.ObjectModel.ObservableCollection[object]'
$Script:StepRows = New-Object 'System.Collections.ObjectModel.ObservableCollection[object]'
$Script:StepTitles = @{}
$Script:StepPercent = 0
$Script:StepSpan = 0
$Script:LastExit = $null
$Script:SnapshotDone = $false
$ToolKeys = @('Python', 'Packages', 'Ffmpeg', 'Steamless', 'RadVideo', 'ModLoader')
$ToolExeNames = @{ Python = 'python.exe'; Packages = 'python.exe'; Ffmpeg = 'ffmpeg.exe'; Steamless = 'Steamless.CLI.exe'; RadVideo = 'radvideo64.exe'; ModLoader = 'ModLoader.asi' }
$GuiStates = @('ready', 'missing', 'warning', 'info', 'none')
# states of a build step (engine: Set-TruChainResult) -> text key Chain.<state> and status colour
$ChainStates = @{ pending = 'Gray'; running = 'DarkGreen'; done = 'Green'; failed = 'Red'; blocked = 'Red'; skipped = 'Gray'; planned = 'Gray'; todo = 'Yellow' }
# states of an extra (engine: Set-TruExtraResult, Write-TruExtraBlock) -> text key ExtraState.<state>; categories of
# the upstream manifests -> ExtraCategory.<category>
$ExtraStates = @('none', 'released', 'blocked', 'unchecked', 'installed', 'notinstalled', 'removed', 'ok', 'changed', 'planned', 'todo', 'refused', 'broken')
$ExtraCategories = @('parity', 'qol', 'cheat', 'enhancement')
$Script:ExtraRows = [ordered]@{}
$Script:ExtrasRead = $null
$Script:CheatHeader = $null
$Script:RunMode = ''
$Script:DiagnosisReport = ''
$Script:DiagnosisFolder = ''
# the chain reader (functions only), shared with the engine: the step list comes from the same file and reader
. $ChainScriptPath
# the extras reader (functions only), shared with the engine: the extras list comes from the same manifests and reader
. $ExtrasScriptPath

# ---- colours (light / dark) -----------------------------------------------------------------------------------------
# brushes of the window (DynamicResource keys in the XAML); the XAML holds the light values as a start
$Palettes = @{
    light = [ordered]@{
        WindowBg = '#F7F7F7'; CardBg = '#FFFFFF'; Text = '#1F2328'; SubText = '#555555'; DetailText = '#444444'
        InputBg = '#FFFFFF'; InputBorder = '#ABADB3'; ButtonBg = '#FDFDFD'; ButtonBorder = '#ADADAD'
        ButtonHover = '#E5F1FB'; ButtonPressed = '#CCE4F7'; HeaderBg = '#F0F0F0'; GroupBorder = '#D5DFE5'
        Track = '#E6E6E6'; ProgressFill = '#06B025'; Accent = '#2E7D32'; HoverBg = '#E5F1FB'; SelectBg = '#CCE4F7'
        ScrollBg = '#F0F0F0'; ScrollThumb = '#C2C3C9'
    }
    dark  = [ordered]@{
        WindowBg = '#16181C'; CardBg = '#1F2227'; Text = '#E6E8EB'; SubText = '#A3AAB5'; DetailText = '#C3C8D0'
        InputBg = '#16181C'; InputBorder = '#3A4048'; ButtonBg = '#2A2E35'; ButtonBorder = '#3A4048'
        ButtonHover = '#343944'; ButtonPressed = '#3E4552'; HeaderBg = '#252930'; GroupBorder = '#2E333A'
        Track = '#2E333A'; ProgressFill = '#3FA34D'; Accent = '#66BB6A'; HoverBg = '#282C33'; SelectBg = '#2B3E66'
        ScrollBg = '#1F2227'; ScrollThumb = '#4A505A'
    }
}
# console colour names of the engine -> readable colours on the background of each mode
$StatusColors = @{
    light = @{ DarkGreen = '#1B5E20'; Green = '#2E7D32'; Yellow = '#9A6700'; Red = '#C62828'; Gray = '#555555' }
    dark  = @{ DarkGreen = '#4CAF50'; Green = '#8BD48F'; Yellow = '#E8B84A'; Red = '#FF8A80'; Gray = '#9AA0A8' }
}

# ---- log of the window ----------------------------------------------------------------------------------------------
function Write-GuiLog {
    param([string]$Message, [ValidateSet('INFO', 'VERBOSE', 'DEBUG', 'WARN', 'ERROR')][string]$Level = 'INFO')
    $Line = '{0} [{1}] {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff'), $Level, $Message
    # -WhatIf:$false: the window log is written also with -WhatIf
    if ($Script:GuiLogFile) { Add-Content -LiteralPath $Script:GuiLogFile -Value $Line -Encoding UTF8 -WhatIf:$false }
    switch ($Level) {
        'VERBOSE' { Write-Verbose $Message }
        'DEBUG' { Write-Debug $Message }
        'WARN' { Write-Warning $Message }
        'ERROR' { Write-Host $Message -ForegroundColor Red }
    }
}

function Resolve-GuiWorkDir {
    # the folder of the window log: -WorkDir, else the converter's default
    if ($WorkDir) { return [IO.Path]::GetFullPath($WorkDir) }
    return (Join-Path $GuiDir 'trudlcport-work')
}

function Open-GuiLog {
    $LogDir = Join-Path (Resolve-GuiWorkDir) 'logs'
    New-Item -ItemType Directory -Force -Path $LogDir -WhatIf:$false | Out-Null
    $Script:GuiLogFile = Join-Path $LogDir ('Show-TruConverter_{0}.log' -f (Get-Date -Format 'yyyyMMdd_HHmmss'))
    Write-GuiLog ('window started: PowerShell {0}, {1}, engine {2}, languages {3}' -f $PSVersionTable.PSVersion, [System.Threading.Thread]::CurrentThread.GetApartmentState(), $EnginePath, $LanguageFolder)
}

# ---- language files -------------------------------------------------------------------------------------------------
function Get-GuiLanguageFiles {
    if (!(Test-Path -LiteralPath $LanguageFolder -PathType Container)) { return @() }
    return @(Get-ChildItem -LiteralPath $LanguageFolder -Filter $LanguageFilter -File | Sort-Object Name)
}

function Get-GuiLanguageFileCode {
    # TruConverter.<code>.xml -> <code>
    param([string]$Path)
    return [regex]::Match((Split-Path -Leaf $Path), '^TruConverter\.([^.]+)\.xml$').Groups[1].Value
}

function Read-GuiLanguageFile {
    # one language file: <language code=".." name=".." [reference="true"]> <flag .../> <text key="..">..</text> ...
    # read without DTD and without external entities (a language file is data, never code)
    param([string]$Path)
    $Settings = New-Object System.Xml.XmlReaderSettings
    $Settings.DtdProcessing = [System.Xml.DtdProcessing]::Prohibit
    $Settings.XmlResolver = $null
    $Reader = [System.Xml.XmlReader]::Create($Path, $Settings)
    $Document = New-Object System.Xml.XmlDocument
    try { $Document.Load($Reader) }
    finally { $Reader.Dispose() }
    $Root = $Document.DocumentElement
    if ($Root.LocalName -ne 'language') { throw ('root element is <{0}>, expected <language>' -f $Root.LocalName) }
    $Texts = [ordered]@{}
    $Duplicates = New-Object 'System.Collections.Generic.List[string]'
    foreach ($Node in $Root.SelectNodes('text')) {
        $Key = $Node.GetAttribute('key')
        if ($Texts.Contains($Key)) {
            $Duplicates.Add($Key)
            continue
        }
        $Texts[$Key] = $Node.InnerText
    }
    return [pscustomobject]@{
        FileCode   = Get-GuiLanguageFileCode -Path $Path
        Code       = $Root.GetAttribute('code')
        Name       = $Root.GetAttribute('name')
        Reference  = ($Root.GetAttribute('reference') -eq 'true')
        Flag       = $Root.SelectSingleNode('flag')
        Texts      = $Texts
        Duplicates = $Duplicates.ToArray()
        Path       = $Path
    }
}

function Initialize-GuiLanguages {
    # reads every language file; $false when no reference language was found
    foreach ($File in (Get-GuiLanguageFiles)) {
        $LanguageData = Read-GuiLanguageFileSafe -Path $File.FullName
        if (!$LanguageData) { continue }
        $Script:Languages[$LanguageData.FileCode] = $LanguageData
        if ($LanguageData.Reference -and !$Script:RefLang) { $Script:RefLang = $LanguageData.FileCode }
    }
    if (!$Script:RefLang) {
        Write-GuiLog ('no reference language file (reference="true") in {0}' -f $LanguageFolder) -Level ERROR
        return $false
    }
    foreach ($Code in @($Script:Languages.Keys | Sort-Object)) { Write-GuiLanguageState -Code $Code }
    $Script:Lang = Get-GuiDefaultLanguage
    return $true
}

function Read-GuiLanguageFileSafe {
    param([string]$Path)
    try { return (Read-GuiLanguageFile -Path $Path) }
    catch { Write-GuiLog ('language file {0} not read: {1}' -f $Path, $_.Exception.Message) -Level WARN }
    return $null
}

function Write-GuiLanguageState {
    # one log line per language at start: what the comparison with the reference finds
    param([string]$Code)
    $Result = Compare-GuiLanguage -Target $Script:Languages[$Code] -Reference $Script:Languages[$Script:RefLang]
    $Count = $Result.Problems.Count
    $Message = 'language {0} ({1}): {2} texts, {3} problem(s)' -f $Code, $Script:Languages[$Code].Name, $Script:Languages[$Code].Texts.Count, $Count
    if (!$Count) {
        Write-GuiLog $Message -Level VERBOSE
        return
    }
    $Shown = @($Result.Problems | Select-Object -First 3) -join '; '
    Write-GuiLog ('{0}: {1}{2} - full list: -CheckLanguages' -f $Message, $Shown, $(if ($Count -gt 3) { '; ...' } else { '' })) -Level WARN
}

function Get-GuiDefaultLanguage {
    # -Language if a file exists for it, else the Windows display language if a file exists, else the reference
    if ($Language -and $Script:Languages.ContainsKey($Language)) { return $Language }
    if ($Language) {
        Write-GuiLog ('language "{0}": no file TruConverter.{0}.xml - reference language {1} used' -f $Language, $Script:RefLang) -Level WARN
        return $Script:RefLang
    }
    $UiCode = (Get-UICulture).TwoLetterISOLanguageName
    if ($Script:Languages.ContainsKey($UiCode)) { return $UiCode }
    return $Script:RefLang
}

function Get-GuiText {
    # text of the current language; a key this language lacks: the reference text + one log line "missing key"
    param([string]$Key)
    $Current = $Script:Languages[$Script:Lang]
    if ($Current -and $Current.Texts.Contains($Key)) { return $Current.Texts[$Key] }
    Write-GuiMissingKey -Key $Key
    return (Get-GuiReferenceText -Key $Key)
}

function Get-GuiReferenceText {
    param([string]$Key)
    $Reference = $Script:Languages[$Script:RefLang]
    if ($Reference -and $Reference.Texts.Contains($Key)) { return $Reference.Texts[$Key] }
    return $Key
}

function Write-GuiMissingKey {
    # once per language and key
    param([string]$Key)
    $SeenKey = '{0}|{1}' -f $Script:Lang, $Key
    if ($Script:MissingSeen.ContainsKey($SeenKey)) { return }
    $Script:MissingSeen[$SeenKey] = $true
    Write-GuiLog ('missing key "{0}" in language {1} - text of the reference language {2} used' -f $Key, $Script:Lang, $Script:RefLang) -Level WARN
}

function Format-GuiText {
    # a text with placeholders {0}, {1}; placeholders that do not fit the values: the reference text + a log line
    param([string]$Key, [object[]]$Values)
    $Pattern = Get-GuiText -Key $Key
    try { return ($Pattern -f $Values) }
    catch { Write-GuiLog ('text "{0}" in language {1}: placeholders do not fit ({2}) - reference text used' -f $Key, $Script:Lang, $_.Exception.Message) -Level WARN }
    return ((Get-GuiReferenceText -Key $Key) -f $Values)
}

# ---- language check (-CheckLanguages, and one log line per language at start) --------------------------------------
function Get-GuiPlaceholders {
    # '{0}{1}' - the placeholder numbers of a text, sorted, each once; '-' for none
    param([string]$Text)
    $Numbers = @([regex]::Matches($Text, '(?<!\{)\{(\d+)(?:[,:][^}]*)?\}') | ForEach-Object { [int]$_.Groups[1].Value } | Sort-Object -Unique)
    if (!$Numbers.Count) { return '-' }
    return (@($Numbers | ForEach-Object { '{' + $_ + '}' }) -join '')
}

function Compare-GuiLanguage {
    # one language against the reference; Problems = readable lines, empty = good
    param([pscustomobject]$Target, [pscustomobject]$Reference)
    $Problems = New-Object 'System.Collections.Generic.List[string]'
    if ($Target.Code -ne $Target.FileCode) { $Problems.Add(('code="{0}" does not match the file name ({1})' -f $Target.Code, $Target.FileCode)) }
    if (!$Target.Name) { $Problems.Add('no name="..." (tooltip of the flag)') }
    foreach ($Key in $Target.Duplicates) { $Problems.Add(('key twice: {0}' -f $Key)) }
    foreach ($Key in $Reference.Texts.Keys) {
        if (!$Target.Texts.Contains($Key)) { $Problems.Add(('missing key: {0}' -f $Key)) }
    }
    foreach ($Key in $Target.Texts.Keys) { Add-GuiKeyProblem -Problems $Problems -Key $Key -Target $Target -Reference $Reference }
    return [pscustomobject]@{ Code = $Target.FileCode; Problems = $Problems.ToArray() }
}

function Add-GuiKeyProblem {
    param([System.Collections.Generic.List[string]]$Problems, [string]$Key, [pscustomobject]$Target, [pscustomobject]$Reference)
    if (!$Key) {
        $Problems.Add('a <text> without key="..."')
        return
    }
    if (!$Reference.Texts.Contains($Key)) {
        $Problems.Add(('extra key (not in the reference): {0}' -f $Key))
        return
    }
    if ([string]::IsNullOrWhiteSpace($Target.Texts[$Key])) { $Problems.Add(('empty text: {0}' -f $Key)) }
    $Want = Get-GuiPlaceholders -Text $Reference.Texts[$Key]
    $Have = Get-GuiPlaceholders -Text $Target.Texts[$Key]
    if ($Want -ne $Have) { $Problems.Add(('placeholders differ: {0} (reference {1}, here {2})' -f $Key, $Want, $Have)) }
}

function Get-GuiCodeKeys {
    # keys the window asks for: literal keys of Get-GuiText / Format-GuiText / Set-GuiBoundText -Key / $SuffixKey in this
    # file + the families built at run time
    $Source = [IO.File]::ReadAllText($GuiScriptPath)
    $Keys = @([regex]::Matches($Source, "(?:(?:Get|Format)-GuiText\s+|-(?:Suffix)?Key\s+|\`$SuffixKey\s*=\s*)'([A-Za-z][\w.]*)'") | ForEach-Object { $_.Groups[1].Value })
    $Keys += @($GuiStates | ForEach-Object { 'State.' + $_ })
    $Keys += @($ToolKeys | ForEach-Object { 'Tool.' + $_ })
    $Keys += @($ChainStates.Keys | ForEach-Object { 'Chain.' + $_ })
    $Keys += @(Get-GuiStepIds | ForEach-Object { 'Step.' + $_ })
    $Keys += @($ExtraStates | ForEach-Object { 'ExtraState.' + $_ })
    $Keys += @($ExtraCategories | ForEach-Object { 'ExtraCategory.' + $_ })
    return @($Keys | Sort-Object -Unique)
}

function Get-GuiStepIds {
    # the step ids of the step file: each one wants a window text Step.<id> in the reference language
    $Chain = Read-TruChainFile -Path $StepsPath
    return @($Chain.Steps | ForEach-Object { $_.Id })
}

function Write-GuiCheckLine {
    param([string]$Text, [string]$Color = 'Gray')
    Write-Host $Text -ForegroundColor $Color
    Write-GuiLog $Text
}

function Invoke-GuiLanguageCheck {
    # -CheckLanguages: every language file against the reference; returns the exit code (0 = good, 1 = problems)
    $Files = @(Get-GuiLanguageFiles)
    Write-GuiCheckLine ('Language files in {0}: {1}' -f $LanguageFolder, $Files.Count)
    $Read = @($Files | ForEach-Object { Read-GuiLanguageFileSafe -Path $_.FullName } | Where-Object { $_ })
    $Failed = $Files.Count - $Read.Count
    $References = @($Read | Where-Object { $_.Reference })
    if ($Failed) { Write-GuiCheckLine ('{0} file(s) not readable (see the warnings above)' -f $Failed) 'Red' }
    if ($References.Count -ne 1) {
        Write-GuiCheckLine ('exactly one file must be marked reference="true", found {0}' -f $References.Count) 'Red'
        return 1
    }
    $Reference = $References[0]
    $ProblemCount = $Failed + (Test-GuiReferenceKeys -Reference $Reference)
    foreach ($LanguageData in $Read) { $ProblemCount += Write-GuiLanguageResult -Target $LanguageData -Reference $Reference }
    $Color = if ($ProblemCount) { 'Red' } else { 'Green' }
    Write-GuiCheckLine ('Result: {0} problem(s) in {1} file(s), reference {2} with {3} keys' -f $ProblemCount, $Files.Count, $Reference.FileCode, $Reference.Texts.Count) $Color
    if ($ProblemCount) { return 1 }
    return 0
}

function Test-GuiReferenceKeys {
    # keys the window uses that the reference lacks (problems), and reference keys no code line names (info only)
    param([pscustomobject]$Reference)
    $CodeKeys = @(Get-GuiCodeKeys)
    $Lacking = @($CodeKeys | Where-Object { !$Reference.Texts.Contains($_) })
    $Source = [IO.File]::ReadAllText($GuiScriptPath)
    $Unused = @($Reference.Texts.Keys | Where-Object { $CodeKeys -notcontains $_ -and !$Source.Contains("'" + $_ + "'") })
    Write-GuiCheckLine ('code: {0} keys used, {1} not in the reference{2}' -f $CodeKeys.Count, $Lacking.Count, $(if ($Lacking.Count) { ': ' + ($Lacking -join ', ') } else { '' })) $(if ($Lacking.Count) { 'Red' } else { 'Gray' })
    if ($Unused.Count) { Write-GuiCheckLine ('info: reference keys no code line names: {0}' -f ($Unused -join ', ')) }
    return $Lacking.Count
}

function Write-GuiLanguageResult {
    param([pscustomobject]$Target, [pscustomobject]$Reference)
    $Result = Compare-GuiLanguage -Target $Target -Reference $Reference
    $Role = if ($Target.Reference) { 'reference' } else { 'translation' }
    $Flag = if ($Target.Flag) { 'flag' } else { 'no flag (the button shows the code)' }
    if (!$Result.Problems.Count) {
        Write-GuiCheckLine ('ok   {0} ({1}, {2}): {3} texts, {4}' -f $Target.FileCode, $Target.Name, $Role, $Target.Texts.Count, $Flag) 'Green'
        return 0
    }
    Write-GuiCheckLine ('FAIL {0} ({1}, {2}): {3} problem(s)' -f $Target.FileCode, $Target.Name, $Role, $Result.Problems.Count) 'Red'
    foreach ($Problem in $Result.Problems) { Write-GuiCheckLine ('     ' + $Problem) 'Red' }
    return $Result.Problems.Count
}

# ---- window (XAML) --------------------------------------------------------------------------------------------------
# template parts carry Name instead of x:Name: they belong to the template, not to the window (FindName cannot see them)
$XamlText = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="trudlcport converter" Width="1100" Height="980" MinWidth="860" MinHeight="720"
        Background="{DynamicResource WindowBg}" Foreground="{DynamicResource Text}"
        WindowStartupLocation="CenterScreen" FontFamily="Segoe UI" FontSize="13">
  <Window.Resources>
    <SolidColorBrush x:Key="WindowBg" Color="#F7F7F7"/>
    <SolidColorBrush x:Key="CardBg" Color="#FFFFFF"/>
    <SolidColorBrush x:Key="Text" Color="#1F2328"/>
    <SolidColorBrush x:Key="SubText" Color="#555555"/>
    <SolidColorBrush x:Key="DetailText" Color="#444444"/>
    <SolidColorBrush x:Key="InputBg" Color="#FFFFFF"/>
    <SolidColorBrush x:Key="InputBorder" Color="#ABADB3"/>
    <SolidColorBrush x:Key="ButtonBg" Color="#FDFDFD"/>
    <SolidColorBrush x:Key="ButtonBorder" Color="#ADADAD"/>
    <SolidColorBrush x:Key="ButtonHover" Color="#E5F1FB"/>
    <SolidColorBrush x:Key="ButtonPressed" Color="#CCE4F7"/>
    <SolidColorBrush x:Key="HeaderBg" Color="#F0F0F0"/>
    <SolidColorBrush x:Key="GroupBorder" Color="#D5DFE5"/>
    <SolidColorBrush x:Key="Track" Color="#E6E6E6"/>
    <SolidColorBrush x:Key="ProgressFill" Color="#06B025"/>
    <SolidColorBrush x:Key="Accent" Color="#2E7D32"/>
    <SolidColorBrush x:Key="HoverBg" Color="#E5F1FB"/>
    <SolidColorBrush x:Key="SelectBg" Color="#CCE4F7"/>
    <SolidColorBrush x:Key="ScrollBg" Color="#F0F0F0"/>
    <SolidColorBrush x:Key="ScrollThumb" Color="#C2C3C9"/>

    <Style TargetType="Button">
      <Setter Property="Foreground" Value="{DynamicResource Text}"/>
      <Setter Property="Background" Value="{DynamicResource ButtonBg}"/>
      <Setter Property="BorderBrush" Value="{DynamicResource ButtonBorder}"/>
      <Setter Property="BorderThickness" Value="1"/>
      <Setter Property="Padding" Value="10,3"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="Button">
            <Border Background="{TemplateBinding Background}" BorderBrush="{TemplateBinding BorderBrush}"
                    BorderThickness="{TemplateBinding BorderThickness}" Padding="{TemplateBinding Padding}"
                    CornerRadius="3" SnapsToDevicePixels="True">
              <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center" RecognizesAccessKey="False"/>
            </Border>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
      <Style.Triggers>
        <Trigger Property="IsDefault" Value="True"><Setter Property="BorderBrush" Value="{DynamicResource Accent}"/></Trigger>
        <Trigger Property="IsMouseOver" Value="True"><Setter Property="Background" Value="{DynamicResource ButtonHover}"/></Trigger>
        <Trigger Property="IsPressed" Value="True"><Setter Property="Background" Value="{DynamicResource ButtonPressed}"/></Trigger>
        <Trigger Property="IsEnabled" Value="False"><Setter Property="Opacity" Value="0.5"/></Trigger>
      </Style.Triggers>
    </Style>
    <Style x:Key="Flag" TargetType="Button" BasedOn="{StaticResource {x:Type Button}}">
      <Setter Property="Padding" Value="5,4"/>
      <Setter Property="BorderThickness" Value="2"/>
      <Setter Property="Margin" Value="6,0,0,0"/>
      <Setter Property="VerticalAlignment" Value="Top"/>
    </Style>
    <Style x:Key="Action" TargetType="Button" BasedOn="{StaticResource {x:Type Button}}">
      <Setter Property="Padding" Value="16,5"/>
      <Setter Property="Margin" Value="8,0,0,0"/>
      <Setter Property="MinWidth" Value="100"/>
    </Style>
    <Style x:Key="Small" TargetType="Button" BasedOn="{StaticResource {x:Type Button}}">
      <Setter Property="Padding" Value="10,2"/>
      <Setter Property="Margin" Value="6,2,0,2"/>
    </Style>
    <Style x:Key="Label" TargetType="TextBlock">
      <Setter Property="VerticalAlignment" Value="Center"/>
      <Setter Property="Margin" Value="0,0,10,0"/>
    </Style>
    <Style x:Key="Cell" TargetType="TextBlock">
      <Setter Property="VerticalAlignment" Value="Center"/>
      <Setter Property="Margin" Value="0,0,10,0"/>
      <Setter Property="TextTrimming" Value="CharacterEllipsis"/>
    </Style>

    <Style TargetType="TextBox">
      <Setter Property="Foreground" Value="{DynamicResource Text}"/>
      <Setter Property="Background" Value="{DynamicResource InputBg}"/>
      <Setter Property="BorderBrush" Value="{DynamicResource InputBorder}"/>
      <Setter Property="CaretBrush" Value="{DynamicResource Text}"/>
      <Setter Property="SelectionBrush" Value="{DynamicResource Accent}"/>
    </Style>
    <Style TargetType="CheckBox">
      <Setter Property="Foreground" Value="{DynamicResource Text}"/>
    </Style>
    <Style TargetType="ProgressBar">
      <Setter Property="Background" Value="{DynamicResource Track}"/>
      <Setter Property="Foreground" Value="{DynamicResource ProgressFill}"/>
      <Setter Property="BorderBrush" Value="{DynamicResource InputBorder}"/>
    </Style>
    <Style TargetType="GroupBox">
      <Setter Property="Foreground" Value="{DynamicResource Text}"/>
      <Setter Property="BorderBrush" Value="{DynamicResource GroupBorder}"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="GroupBox">
            <DockPanel>
              <ContentPresenter DockPanel.Dock="Top" ContentSource="Header" Margin="2,0,0,4" TextElement.FontWeight="SemiBold"/>
              <Border Background="{DynamicResource CardBg}" BorderBrush="{TemplateBinding BorderBrush}" BorderThickness="1"
                      CornerRadius="3" Padding="{TemplateBinding Padding}">
                <ContentPresenter/>
              </Border>
            </DockPanel>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>

    <Style TargetType="ComboBoxItem">
      <Setter Property="Foreground" Value="{DynamicResource Text}"/>
      <Setter Property="Background" Value="Transparent"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="ComboBoxItem">
            <Border Background="{TemplateBinding Background}" Padding="6,3">
              <ContentPresenter/>
            </Border>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
      <Style.Triggers>
        <Trigger Property="IsSelected" Value="True"><Setter Property="Background" Value="{DynamicResource SelectBg}"/></Trigger>
        <Trigger Property="IsHighlighted" Value="True"><Setter Property="Background" Value="{DynamicResource HoverBg}"/></Trigger>
      </Style.Triggers>
    </Style>
    <Style TargetType="ComboBox">
      <Setter Property="Foreground" Value="{DynamicResource Text}"/>
      <Setter Property="Background" Value="{DynamicResource InputBg}"/>
      <Setter Property="BorderBrush" Value="{DynamicResource InputBorder}"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="ComboBox">
            <Grid>
              <Border Background="{TemplateBinding Background}" BorderBrush="{TemplateBinding BorderBrush}" BorderThickness="1"/>
              <ToggleButton Focusable="False" ClickMode="Press" HorizontalAlignment="Right" Width="22"
                            IsChecked="{Binding IsDropDownOpen, Mode=TwoWay, RelativeSource={RelativeSource TemplatedParent}}">
                <ToggleButton.Template>
                  <ControlTemplate TargetType="ToggleButton">
                    <Border Background="Transparent">
                      <Path Data="M 0 0 L 4 4 L 8 0 Z" Fill="{DynamicResource SubText}" HorizontalAlignment="Center" VerticalAlignment="Center"/>
                    </Border>
                  </ControlTemplate>
                </ToggleButton.Template>
              </ToggleButton>
              <TextBox Name="PART_EditableTextBox" Margin="1,1,22,1" Padding="2,1" Background="Transparent" BorderThickness="0"
                       Foreground="{TemplateBinding Foreground}" VerticalContentAlignment="Center"/>
              <Popup Name="PART_Popup" IsOpen="{TemplateBinding IsDropDownOpen}" Placement="Bottom" AllowsTransparency="True" Focusable="False">
                <Border Background="{DynamicResource CardBg}" BorderBrush="{DynamicResource InputBorder}" BorderThickness="1"
                        MinWidth="{TemplateBinding ActualWidth}" MaxHeight="{TemplateBinding MaxDropDownHeight}">
                  <ScrollViewer>
                    <ItemsPresenter/>
                  </ScrollViewer>
                </Border>
              </Popup>
            </Grid>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>

    <Style TargetType="ListView">
      <Setter Property="Foreground" Value="{DynamicResource Text}"/>
      <Setter Property="Background" Value="{DynamicResource CardBg}"/>
      <Setter Property="BorderBrush" Value="{DynamicResource InputBorder}"/>
    </Style>
    <Style TargetType="GridViewColumnHeader">
      <Setter Property="Foreground" Value="{DynamicResource Text}"/>
      <Setter Property="Background" Value="{DynamicResource HeaderBg}"/>
      <Setter Property="BorderBrush" Value="{DynamicResource GroupBorder}"/>
      <Setter Property="HorizontalContentAlignment" Value="Left"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="GridViewColumnHeader">
            <Grid>
              <Border Background="{TemplateBinding Background}" BorderBrush="{TemplateBinding BorderBrush}" BorderThickness="0,0,1,1" Padding="6,3">
                <ContentPresenter HorizontalAlignment="{TemplateBinding HorizontalContentAlignment}" VerticalAlignment="Center"/>
              </Border>
              <Thumb Name="PART_HeaderGripper" HorizontalAlignment="Right" Width="6" Cursor="SizeWE">
                <Thumb.Template>
                  <ControlTemplate TargetType="Thumb">
                    <Border Background="Transparent"/>
                  </ControlTemplate>
                </Thumb.Template>
              </Thumb>
            </Grid>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>

    <Style x:Key="ScrollPage" TargetType="RepeatButton">
      <Setter Property="Focusable" Value="False"/>
      <Setter Property="IsTabStop" Value="False"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="RepeatButton">
            <Border Background="Transparent"/>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style x:Key="ScrollThumbStyle" TargetType="Thumb">
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="Thumb">
            <Border Background="{DynamicResource ScrollThumb}" CornerRadius="4" Margin="2"/>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <ControlTemplate x:Key="VerticalScrollBar" TargetType="ScrollBar">
      <Border Background="{TemplateBinding Background}">
        <Track Name="PART_Track" IsDirectionReversed="True">
          <Track.DecreaseRepeatButton><RepeatButton Style="{StaticResource ScrollPage}" Command="ScrollBar.PageUpCommand"/></Track.DecreaseRepeatButton>
          <Track.Thumb><Thumb Style="{StaticResource ScrollThumbStyle}"/></Track.Thumb>
          <Track.IncreaseRepeatButton><RepeatButton Style="{StaticResource ScrollPage}" Command="ScrollBar.PageDownCommand"/></Track.IncreaseRepeatButton>
        </Track>
      </Border>
    </ControlTemplate>
    <ControlTemplate x:Key="HorizontalScrollBar" TargetType="ScrollBar">
      <Border Background="{TemplateBinding Background}">
        <Track Name="PART_Track" IsDirectionReversed="False">
          <Track.DecreaseRepeatButton><RepeatButton Style="{StaticResource ScrollPage}" Command="ScrollBar.PageLeftCommand"/></Track.DecreaseRepeatButton>
          <Track.Thumb><Thumb Style="{StaticResource ScrollThumbStyle}"/></Track.Thumb>
          <Track.IncreaseRepeatButton><RepeatButton Style="{StaticResource ScrollPage}" Command="ScrollBar.PageRightCommand"/></Track.IncreaseRepeatButton>
        </Track>
      </Border>
    </ControlTemplate>
    <!-- Background as a property: the list's scroll viewer paints its corner with the scroll bar's background -->
    <Style TargetType="ScrollBar">
      <Setter Property="Background" Value="{DynamicResource ScrollBg}"/>
      <Setter Property="Template" Value="{StaticResource VerticalScrollBar}"/>
      <Setter Property="Width" Value="12"/>
      <Setter Property="MinWidth" Value="12"/>
      <Style.Triggers>
        <Trigger Property="Orientation" Value="Horizontal">
          <Setter Property="Template" Value="{StaticResource HorizontalScrollBar}"/>
          <Setter Property="Width" Value="Auto"/>
          <Setter Property="MinWidth" Value="0"/>
          <Setter Property="Height" Value="12"/>
          <Setter Property="MinHeight" Value="12"/>
        </Trigger>
      </Style.Triggers>
    </Style>
  </Window.Resources>
  <Border x:Name="RootBorder" Background="{DynamicResource WindowBg}" Padding="14">
    <DockPanel>
      <DockPanel DockPanel.Dock="Top" Margin="0,0,0,12">
        <StackPanel x:Name="FlagPanel" DockPanel.Dock="Right" Orientation="Horizontal" VerticalAlignment="Top"/>
        <Button x:Name="ThemeButton" DockPanel.Dock="Right" Style="{StaticResource Flag}">
          <Grid Width="22" Height="14">
            <Canvas x:Name="SunIcon" Width="14" Height="14" HorizontalAlignment="Center">
              <Ellipse Canvas.Left="4" Canvas.Top="4" Width="6" Height="6" Fill="{DynamicResource Text}"/>
              <Path Data="M7,0 L7,2.4 M7,11.6 L7,14 M0,7 L2.4,7 M11.6,7 L14,7 M2,2 L3.7,3.7 M10.3,10.3 L12,12 M2,12 L3.7,10.3 M10.3,3.7 L12,2"
                    Stroke="{DynamicResource Text}" StrokeThickness="1.4"/>
            </Canvas>
            <Path x:Name="MoonIcon" Fill="{DynamicResource Text}" HorizontalAlignment="Center" VerticalAlignment="Center">
              <Path.Data>
                <CombinedGeometry GeometryCombineMode="Exclude">
                  <CombinedGeometry.Geometry1><EllipseGeometry Center="7,7" RadiusX="6.5" RadiusY="6.5"/></CombinedGeometry.Geometry1>
                  <CombinedGeometry.Geometry2><EllipseGeometry Center="10.5,4" RadiusX="5.5" RadiusY="5.5"/></CombinedGeometry.Geometry2>
                </CombinedGeometry>
              </Path.Data>
            </Path>
          </Grid>
        </Button>
        <StackPanel>
          <TextBlock x:Name="TitleText" FontSize="22" FontWeight="SemiBold"/>
          <TextBlock x:Name="SubtitleText" Foreground="{DynamicResource SubText}" TextWrapping="Wrap"/>
        </StackPanel>
      </DockPanel>

      <DockPanel DockPanel.Dock="Bottom" Margin="0,12,0,0" LastChildFill="True">
        <Button x:Name="CloseButton" DockPanel.Dock="Right" Style="{StaticResource Action}"/>
        <Button x:Name="ApplyButton" DockPanel.Dock="Right" Style="{StaticResource Action}"/>
        <Button x:Name="RestoreButton" DockPanel.Dock="Right" Style="{StaticResource Action}"/>
        <Button x:Name="VerifyButton" DockPanel.Dock="Right" Style="{StaticResource Action}"/>
        <Button x:Name="CheckButton" DockPanel.Dock="Right" Style="{StaticResource Action}" IsDefault="True"/>
        <Button x:Name="DiagnoseButton" DockPanel.Dock="Right" Style="{StaticResource Action}"/>
        <Button x:Name="DiagnoseOpenButton" DockPanel.Dock="Right" Style="{StaticResource Action}" Visibility="Collapsed"/>
        <TextBlock x:Name="VerdictText" VerticalAlignment="Center" FontWeight="SemiBold" TextWrapping="Wrap"/>
      </DockPanel>

      <Grid>
        <Grid.RowDefinitions>
          <RowDefinition Height="Auto"/>
          <RowDefinition Height="Auto"/>
          <RowDefinition Height="Auto"/>
          <RowDefinition Height="270"/>
          <RowDefinition Height="*"/>
        </Grid.RowDefinitions>

        <Grid Grid.Row="0">
          <Grid.ColumnDefinitions>
            <ColumnDefinition Width="190"/>
            <ColumnDefinition Width="*"/>
            <ColumnDefinition Width="Auto"/>
            <ColumnDefinition Width="Auto"/>
          </Grid.ColumnDefinitions>
          <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
          </Grid.RowDefinitions>
          <TextBlock x:Name="GameLabel" Grid.Row="0" Grid.Column="0" Style="{StaticResource Label}"/>
          <ComboBox x:Name="GameBox" Grid.Row="0" Grid.Column="1" IsEditable="True" Margin="0,2" MinHeight="24"/>
          <Button x:Name="GameBrowse" Grid.Row="0" Grid.Column="2" Style="{StaticResource Small}"/>
          <CheckBox x:Name="GameConfirm" Grid.Row="0" Grid.Column="3" VerticalAlignment="Center" Margin="10,0,0,0"/>
          <TextBlock x:Name="GameHint" Grid.Row="1" Grid.Column="1" Grid.ColumnSpan="3" Foreground="{DynamicResource SubText}" Margin="0,0,0,6" TextTrimming="CharacterEllipsis"/>
          <TextBlock x:Name="DlcLabel" Grid.Row="2" Grid.Column="0" Style="{StaticResource Label}"/>
          <TextBox x:Name="DlcBox" Grid.Row="2" Grid.Column="1" Margin="0,2" MinHeight="24" VerticalContentAlignment="Center"/>
          <Button x:Name="DlcBrowse" Grid.Row="2" Grid.Column="2" Style="{StaticResource Small}"/>
          <TextBlock x:Name="WorkLabel" Grid.Row="3" Grid.Column="0" Style="{StaticResource Label}"/>
          <TextBox x:Name="WorkBox" Grid.Row="3" Grid.Column="1" Margin="0,2" MinHeight="24" VerticalContentAlignment="Center"/>
          <Button x:Name="WorkBrowse" Grid.Row="3" Grid.Column="2" Style="{StaticResource Small}"/>
        </Grid>

        <GroupBox x:Name="ToolsGroup" Grid.Row="1" Margin="0,12,0,0" Padding="6">
          <Grid>
            <Grid.ColumnDefinitions>
              <ColumnDefinition Width="200"/>
              <ColumnDefinition Width="20"/>
              <ColumnDefinition Width="100"/>
              <ColumnDefinition Width="*"/>
              <ColumnDefinition Width="170"/>
              <ColumnDefinition Width="Auto"/>
            </Grid.ColumnDefinitions>
            <Grid.RowDefinitions>
              <RowDefinition Height="Auto"/>
              <RowDefinition Height="Auto"/>
              <RowDefinition Height="Auto"/>
              <RowDefinition Height="Auto"/>
              <RowDefinition Height="Auto"/>
              <RowDefinition Height="Auto"/>
            </Grid.RowDefinitions>
            <TextBlock x:Name="ToolNamePython" Grid.Row="0" Grid.Column="0" Style="{StaticResource Cell}" FontWeight="SemiBold"/>
            <Ellipse x:Name="ToolDotPython" Grid.Row="0" Grid.Column="1" Width="11" Height="11"/>
            <TextBlock x:Name="ToolStatePython" Grid.Row="0" Grid.Column="2" Style="{StaticResource Cell}"/>
            <TextBlock x:Name="ToolDetailPython" Grid.Row="0" Grid.Column="3" Style="{StaticResource Cell}" Foreground="{DynamicResource DetailText}"/>
            <TextBlock x:Name="ToolChoicePython" Grid.Row="0" Grid.Column="4" Style="{StaticResource Cell}" Foreground="{DynamicResource SubText}"/>
            <Button x:Name="ToolButtonPython" Grid.Row="0" Grid.Column="5" Style="{StaticResource Small}"/>
            <TextBlock x:Name="ToolNamePackages" Grid.Row="1" Grid.Column="0" Style="{StaticResource Cell}" FontWeight="SemiBold"/>
            <Ellipse x:Name="ToolDotPackages" Grid.Row="1" Grid.Column="1" Width="11" Height="11"/>
            <TextBlock x:Name="ToolStatePackages" Grid.Row="1" Grid.Column="2" Style="{StaticResource Cell}"/>
            <TextBlock x:Name="ToolDetailPackages" Grid.Row="1" Grid.Column="3" Style="{StaticResource Cell}" Foreground="{DynamicResource DetailText}"/>
            <TextBlock x:Name="ToolChoicePackages" Grid.Row="1" Grid.Column="4" Style="{StaticResource Cell}" Foreground="{DynamicResource SubText}"/>
            <Button x:Name="ToolButtonPackages" Grid.Row="1" Grid.Column="5" Style="{StaticResource Small}"/>
            <TextBlock x:Name="ToolNameFfmpeg" Grid.Row="2" Grid.Column="0" Style="{StaticResource Cell}" FontWeight="SemiBold"/>
            <Ellipse x:Name="ToolDotFfmpeg" Grid.Row="2" Grid.Column="1" Width="11" Height="11"/>
            <TextBlock x:Name="ToolStateFfmpeg" Grid.Row="2" Grid.Column="2" Style="{StaticResource Cell}"/>
            <TextBlock x:Name="ToolDetailFfmpeg" Grid.Row="2" Grid.Column="3" Style="{StaticResource Cell}" Foreground="{DynamicResource DetailText}"/>
            <TextBlock x:Name="ToolChoiceFfmpeg" Grid.Row="2" Grid.Column="4" Style="{StaticResource Cell}" Foreground="{DynamicResource SubText}"/>
            <Button x:Name="ToolButtonFfmpeg" Grid.Row="2" Grid.Column="5" Style="{StaticResource Small}"/>
            <TextBlock x:Name="ToolNameSteamless" Grid.Row="3" Grid.Column="0" Style="{StaticResource Cell}" FontWeight="SemiBold"/>
            <Ellipse x:Name="ToolDotSteamless" Grid.Row="3" Grid.Column="1" Width="11" Height="11"/>
            <TextBlock x:Name="ToolStateSteamless" Grid.Row="3" Grid.Column="2" Style="{StaticResource Cell}"/>
            <TextBlock x:Name="ToolDetailSteamless" Grid.Row="3" Grid.Column="3" Style="{StaticResource Cell}" Foreground="{DynamicResource DetailText}"/>
            <TextBlock x:Name="ToolChoiceSteamless" Grid.Row="3" Grid.Column="4" Style="{StaticResource Cell}" Foreground="{DynamicResource SubText}"/>
            <Button x:Name="ToolButtonSteamless" Grid.Row="3" Grid.Column="5" Style="{StaticResource Small}"/>
            <TextBlock x:Name="ToolNameRadVideo" Grid.Row="4" Grid.Column="0" Style="{StaticResource Cell}" FontWeight="SemiBold"/>
            <Ellipse x:Name="ToolDotRadVideo" Grid.Row="4" Grid.Column="1" Width="11" Height="11"/>
            <TextBlock x:Name="ToolStateRadVideo" Grid.Row="4" Grid.Column="2" Style="{StaticResource Cell}"/>
            <TextBlock x:Name="ToolDetailRadVideo" Grid.Row="4" Grid.Column="3" Style="{StaticResource Cell}" Foreground="{DynamicResource DetailText}"/>
            <TextBlock x:Name="ToolChoiceRadVideo" Grid.Row="4" Grid.Column="4" Style="{StaticResource Cell}" Foreground="{DynamicResource SubText}"/>
            <Button x:Name="ToolButtonRadVideo" Grid.Row="4" Grid.Column="5" Style="{StaticResource Small}"/>
            <TextBlock x:Name="ToolNameModLoader" Grid.Row="5" Grid.Column="0" Style="{StaticResource Cell}" FontWeight="SemiBold"/>
            <Ellipse x:Name="ToolDotModLoader" Grid.Row="5" Grid.Column="1" Width="11" Height="11"/>
            <TextBlock x:Name="ToolStateModLoader" Grid.Row="5" Grid.Column="2" Style="{StaticResource Cell}"/>
            <TextBlock x:Name="ToolDetailModLoader" Grid.Row="5" Grid.Column="3" Style="{StaticResource Cell}" Foreground="{DynamicResource DetailText}"/>
            <TextBlock x:Name="ToolChoiceModLoader" Grid.Row="5" Grid.Column="4" Style="{StaticResource Cell}" Foreground="{DynamicResource SubText}"/>
            <Button x:Name="ToolButtonModLoader" Grid.Row="5" Grid.Column="5" Style="{StaticResource Small}"/>
          </Grid>
        </GroupBox>

        <StackPanel Grid.Row="2" Margin="0,12,0,0">
          <ProgressBar x:Name="Progress" Height="16" Minimum="0" Maximum="100"/>
          <TextBlock x:Name="ProgressText" Foreground="{DynamicResource DetailText}" Margin="0,4,0,0" TextTrimming="CharacterEllipsis"/>
        </StackPanel>

        <Grid Grid.Row="3" Margin="0,10,0,0">
          <Grid.ColumnDefinitions>
            <ColumnDefinition Width="5*"/>
            <ColumnDefinition Width="4*"/>
          </Grid.ColumnDefinitions>
          <GroupBox x:Name="StepsGroup" Grid.Column="0" Margin="0,0,6,0" Padding="4">
            <ListView x:Name="StepList" FontSize="12">
              <ListView.ItemContainerStyle>
                <Style TargetType="ListViewItem">
                  <Setter Property="Foreground" Value="{Binding Brush}"/>
                  <Setter Property="ToolTip" Value="{Binding Detail}"/>
                </Style>
              </ListView.ItemContainerStyle>
              <ListView.View>
                <GridView>
                  <GridViewColumn Width="290" DisplayMemberBinding="{Binding Name}"/>
                  <GridViewColumn Width="110" DisplayMemberBinding="{Binding StateText}"/>
                  <GridViewColumn Width="900" DisplayMemberBinding="{Binding Detail}"/>
                </GridView>
              </ListView.View>
            </ListView>
          </GroupBox>
          <!-- one row per extra (built in code from the manifests): switch, dot, category, default, state -->
          <GroupBox x:Name="ExtrasGroup" Grid.Column="1" Margin="6,0,0,0" Padding="6">
            <DockPanel>
              <TextBlock x:Name="ExtrasHint" DockPanel.Dock="Top" Foreground="{DynamicResource SubText}" TextWrapping="Wrap" Margin="0,0,0,4" FontSize="12"/>
              <WrapPanel DockPanel.Dock="Bottom" Margin="0,4,0,0">
                <Button x:Name="ExtrasCheckButton" Style="{StaticResource Small}"/>
                <Button x:Name="ExtrasInstallButton" Style="{StaticResource Small}"/>
                <Button x:Name="ExtrasVerifyButton" Style="{StaticResource Small}"/>
                <Button x:Name="ExtrasRemoveButton" Style="{StaticResource Small}"/>
              </WrapPanel>
              <ScrollViewer VerticalScrollBarVisibility="Auto" HorizontalScrollBarVisibility="Disabled">
                <StackPanel x:Name="ExtrasPanel"/>
              </ScrollViewer>
            </DockPanel>
          </GroupBox>
        </Grid>

        <Grid Grid.Row="4" Margin="0,10,0,0">
          <Grid.ColumnDefinitions>
            <ColumnDefinition Width="5*"/>
            <ColumnDefinition Width="6*"/>
          </Grid.ColumnDefinitions>
          <GroupBox x:Name="LogGroup" Grid.Column="0" Margin="0,0,6,0" Padding="4">
            <TextBox x:Name="LogBox" IsReadOnly="True" FontFamily="Consolas" FontSize="11.5" TextWrapping="NoWrap"
                     VerticalScrollBarVisibility="Auto" HorizontalScrollBarVisibility="Auto"/>
          </GroupBox>
          <GroupBox x:Name="SummaryGroup" Grid.Column="1" Margin="6,0,0,0" Padding="4">
            <ListView x:Name="SummaryList" FontSize="12">
              <ListView.ItemContainerStyle>
                <Style TargetType="ListViewItem">
                  <Setter Property="Foreground" Value="{Binding Brush}"/>
                  <Setter Property="ToolTip" Value="{Binding Detail}"/>
                </Style>
              </ListView.ItemContainerStyle>
              <ListView.View>
                <GridView>
                  <GridViewColumn Width="190" DisplayMemberBinding="{Binding Item}"/>
                  <GridViewColumn Width="80" DisplayMemberBinding="{Binding StateText}"/>
                  <GridViewColumn Width="900" DisplayMemberBinding="{Binding Detail}"/>
                </GridView>
              </ListView.View>
            </ListView>
          </GroupBox>
        </Grid>
      </Grid>
    </DockPanel>
  </Border>
</Window>
'@

# the British flag of the English language file (<flag pattern="union-jack"/>): a fixed drawing of this script
$UnionJackXaml = @'
<Canvas xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" Width="22" Height="14" ClipToBounds="True">
  <Rectangle Width="22" Height="14" Fill="#012169"/>
  <Line X1="0" Y1="0" X2="22" Y2="14" Stroke="White" StrokeThickness="3"/>
  <Line X1="22" Y1="0" X2="0" Y2="14" Stroke="White" StrokeThickness="3"/>
  <Line X1="0" Y1="0" X2="22" Y2="14" Stroke="#C8102E" StrokeThickness="1"/>
  <Line X1="22" Y1="0" X2="0" Y2="14" Stroke="#C8102E" StrokeThickness="1"/>
  <Rectangle Canvas.Left="9" Width="4" Height="14" Fill="White"/>
  <Rectangle Canvas.Top="5" Width="22" Height="4" Fill="White"/>
  <Rectangle Canvas.Left="10" Width="2" Height="14" Fill="#C8102E"/>
  <Rectangle Canvas.Top="6" Width="22" Height="2" Fill="#C8102E"/>
</Canvas>
'@

function New-GuiWindow {
    $Window = [System.Windows.Markup.XamlReader]::Parse($XamlText)
    foreach ($Match in [regex]::Matches($XamlText, 'x:Name="(\w+)"')) {
        $Name = $Match.Groups[1].Value
        $Script:Controls[$Name] = $Window.FindName($Name)
    }
    $Script:Controls.SummaryList.ItemsSource = $Script:SummaryRows
    $Script:Controls.StepList.ItemsSource = $Script:StepRows
    return $Window
}

# ---- colours and mode -----------------------------------------------------------------------------------------------
function ConvertTo-GuiBrush {
    param([string]$Hex)
    $Brush = New-Object System.Windows.Media.SolidColorBrush ([System.Windows.Media.ColorConverter]::ConvertFromString($Hex))
    $Brush.Freeze()
    return $Brush
}

function Get-GuiBrush {
    # a console colour name of the engine (DarkGreen, Green, Yellow, Red, else gray) in the colour of the current mode
    param([string]$ColorName)
    $Table = $StatusColors[$Script:ThemeName]
    $Hex = if ($Table.ContainsKey($ColorName)) { $Table[$ColorName] } else { $Table['Gray'] }
    return (ConvertTo-GuiBrush $Hex)
}

function Get-GuiSystemTheme {
    # Windows "app mode" (Settings - Colours), read only: AppsUseLightTheme 0 = dark
    try {
        $Value = Get-ItemPropertyValue -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize' -Name 'AppsUseLightTheme' -ErrorAction Stop
        Write-GuiLog ('Windows app mode: AppsUseLightTheme = {0}' -f $Value) -Level VERBOSE
        if ($Value -eq 0) { return 'dark' }
    }
    catch { Write-GuiLog ('Windows app mode not readable ({0}) - light' -f $_.Exception.Message) -Level VERBOSE }
    return 'light'
}

function Resolve-GuiTheme {
    if ($Theme -ne 'system') { return $Theme }
    return (Get-GuiSystemTheme)
}

function Set-GuiTheme {
    # light or dark for the whole window; nothing is saved
    param([string]$Name)
    $Script:ThemeName = $Name
    $Resources = $Script:Window.Resources
    $Palette = $Palettes[$Name]
    # the cast unwraps the PowerShell object: a ResourceDictionary would keep the wrapper, not the brush
    foreach ($Key in $Palette.Keys) { $Resources[$Key] = [System.Windows.Media.Brush](ConvertTo-GuiBrush $Palette[$Key]) }
    # the corner between two scroll bars uses the system colour
    $Resources[[System.Windows.SystemColors]::ControlBrushKey] = [System.Windows.Media.Brush](ConvertTo-GuiBrush $Palette['ScrollBg'])
    Update-GuiStatusBrushes
    Update-GuiFlags
    Update-GuiThemeButton
    Write-GuiLog ('mode {0}' -f $Name) -Level VERBOSE
}

function Switch-GuiTheme {
    if ($Script:ThemeName -eq 'dark') {
        Set-GuiTheme 'light'
        return
    }
    Set-GuiTheme 'dark'
}

function Update-GuiStatusBrushes {
    # status colours are set per row in code, so a mode switch paints them again
    foreach ($Key in $ToolKeys) {
        $ColorName = if ($Script:ToolColors.ContainsKey($Key)) { $Script:ToolColors[$Key] } else { 'Gray' }
        $Brush = Get-GuiBrush $ColorName
        $Script:Controls['ToolDot' + $Key].Fill = $Brush
        $Script:Controls['ToolState' + $Key].Foreground = $Brush
    }
    foreach ($Row in $Script:SummaryRows) { $Row.Brush = (Get-GuiBrush $Row.Color).PSObject.BaseObject }
    $Script:Controls.SummaryList.Items.Refresh()
    foreach ($Row in $Script:StepRows) { $Row.Brush = (Get-GuiBrush $ChainStates[$Row.State]).PSObject.BaseObject }
    $Script:Controls.StepList.Items.Refresh()
    foreach ($Id in @($Script:ExtraRows.Keys)) { Update-GuiExtraRow -Id $Id }
    $Verdict = $Script:BoundTexts['VerdictText']
    if ($Verdict -and $Verdict.Color) { $Script:Controls.VerdictText.Foreground = Get-GuiBrush $Verdict.Color }
}

function Update-GuiThemeButton {
    # the button shows the mode it switches to: moon in light mode, sun in dark mode
    $Controls = $Script:Controls
    if ($Script:ThemeName -eq 'dark') {
        $Controls.SunIcon.Visibility = 'Visible'
        $Controls.MoonIcon.Visibility = 'Collapsed'
        $Controls.ThemeButton.ToolTip = Get-GuiText 'ThemeToLight'
        return
    }
    $Controls.SunIcon.Visibility = 'Collapsed'
    $Controls.MoonIcon.Visibility = 'Visible'
    $Controls.ThemeButton.ToolTip = Get-GuiText 'ThemeToDark'
}

# ---- language of the window -----------------------------------------------------------------------------------------
function New-GuiFlagContent {
    # the flag of a language file; a flag that cannot be drawn: the language code as text
    param([pscustomobject]$LanguageData)
    $Flag = $LanguageData.Flag
    try {
        if ($Flag -and $Flag.GetAttribute('pattern') -eq 'union-jack') { return [System.Windows.Markup.XamlReader]::Parse($UnionJackXaml) }
        if ($Flag -and $Flag.GetAttribute('stripes')) { return (New-GuiStripeFlag -Direction $Flag.GetAttribute('stripes') -Colors $Flag.GetAttribute('colors')) }
    }
    catch { Write-GuiLog ('flag of {0} not drawn ({1}) - code shown' -f $LanguageData.FileCode, $_.Exception.Message) -Level WARN }
    $Label = New-Object System.Windows.Controls.TextBlock
    $Label.Text = $LanguageData.FileCode.ToUpperInvariant()
    $Label.FontSize = 10
    $Label.FontWeight = 'Bold'
    $Label.Width = 22
    $Label.TextAlignment = 'Center'
    return $Label
}

function New-GuiStripeFlag {
    # <flag stripes="horizontal|vertical" colors="#RRGGBB #RRGGBB ..."/>: equal stripes, 22 x 14
    param([string]$Direction, [string]$Colors)
    if ($Direction -ne 'horizontal' -and $Direction -ne 'vertical') { throw ('stripes="{0}" (horizontal or vertical)' -f $Direction) }
    $ColorList = @($Colors -split '\s+' | Where-Object { $_ })
    if (!$ColorList.Count) { throw 'no colors' }
    $Grid = New-Object System.Windows.Controls.Grid
    $Grid.Width = 22
    $Grid.Height = 14
    for ($Position = 0; $Position -lt $ColorList.Count; $Position++) {
        $Stripe = New-Object System.Windows.Shapes.Rectangle
        $Stripe.Fill = ConvertTo-GuiBrush $ColorList[$Position]
        Add-GuiStripe -Grid $Grid -Stripe $Stripe -Position $Position -Vertical ($Direction -eq 'vertical')
    }
    return $Grid
}

function Add-GuiStripe {
    param([System.Windows.Controls.Grid]$Grid, [System.Windows.Shapes.Rectangle]$Stripe, [int]$Position, [bool]$Vertical)
    if ($Vertical) {
        $Grid.ColumnDefinitions.Add((New-Object System.Windows.Controls.ColumnDefinition))
        [System.Windows.Controls.Grid]::SetColumn($Stripe, $Position)
    }
    else {
        $Grid.RowDefinitions.Add((New-Object System.Windows.Controls.RowDefinition))
        [System.Windows.Controls.Grid]::SetRow($Stripe, $Position)
    }
    [void]$Grid.Children.Add($Stripe)
}

function Initialize-GuiFlagButtons {
    # one flag per language file found, sorted by code
    $Panel = $Script:Controls.FlagPanel
    $FlagStyle = $Script:Window.FindResource('Flag')
    foreach ($Code in @($Script:Languages.Keys | Sort-Object)) {
        $LanguageData = $Script:Languages[$Code]
        $Button = New-Object System.Windows.Controls.Button
        $Button.Style = $FlagStyle
        $Button.Content = (New-GuiFlagContent -LanguageData $LanguageData).PSObject.BaseObject
        $Button.ToolTip = if ($LanguageData.Name) { $LanguageData.Name } else { $Code }
        $Button.Tag = $Code
        $Button.Add_Click({ param($Control, $ClickData) Invoke-GuiSafe { Set-GuiLanguage ([string]$Control.Tag) } })
        [void]$Panel.Children.Add($Button)
        $Script:FlagButtons[$Code] = $Button
    }
    Write-GuiLog ('flags: {0}' -f (@($Script:FlagButtons.Keys | Sort-Object) -join ', ')) -Level VERBOSE
}

function Set-GuiLanguage {
    # all window texts in the chosen language; nothing is saved
    param([string]$Code)
    $Script:Lang = $Code
    $Controls = $Script:Controls
    $Script:Window.Title = Get-GuiText 'Title'
    $Controls.TitleText.Text = '{0} {1}' -f (Get-GuiText 'Title'), (Get-GuiEngineVersion)
    $Controls.SubtitleText.Text = Get-GuiText 'Subtitle'
    $Controls.GameLabel.Text = Get-GuiText 'GameLabel'
    $Controls.DlcLabel.Text = Get-GuiText 'DlcLabel'
    $Controls.WorkLabel.Text = Get-GuiText 'WorkLabel'
    $Controls.GameConfirm.Content = Get-GuiText 'GameConfirm'
    foreach ($Name in 'GameBrowse', 'DlcBrowse', 'WorkBrowse') { $Controls[$Name].Content = Get-GuiText 'Browse' }
    $Controls.ToolsGroup.Header = Get-GuiText 'ToolsHeader'
    $Controls.LogGroup.Header = Get-GuiText 'LogHeader'
    $Controls.SummaryGroup.Header = Get-GuiText 'SummaryHeader'
    $Columns = $Controls.SummaryList.View.Columns
    $Columns[0].Header = Get-GuiText 'ColItem'
    $Columns[1].Header = Get-GuiText 'ColState'
    $Columns[2].Header = Get-GuiText 'ColDetail'
    $Controls.StepsGroup.Header = Get-GuiText 'StepsHeader'
    $StepColumns = $Controls.StepList.View.Columns
    $StepColumns[0].Header = Get-GuiText 'ColStep'
    $StepColumns[1].Header = Get-GuiText 'ColState'
    $StepColumns[2].Header = Get-GuiText 'ColDetail'
    $Controls.CheckButton.Content = Get-GuiText 'Check'
    $Controls.VerifyButton.Content = Get-GuiText 'Verify'
    $Controls.RestoreButton.Content = Get-GuiText 'Restore'
    $Controls.ApplyButton.Content = Get-GuiText 'Apply'
    $Controls.CloseButton.Content = Get-GuiText 'Close'
    $Controls.DiagnoseButton.Content = Get-GuiText 'Diagnose'
    $Controls.DiagnoseButton.ToolTip = Get-GuiText 'DiagnoseTip'
    $Controls.DiagnoseOpenButton.Content = Get-GuiText 'DiagnoseOpen'
    $Controls.ExtrasGroup.Header = Get-GuiText 'ExtrasHeader'
    $Controls.ExtrasCheckButton.Content = Get-GuiText 'ExtrasCheck'
    $Controls.ExtrasInstallButton.Content = Get-GuiText 'ExtrasInstall'
    $Controls.ExtrasVerifyButton.Content = Get-GuiText 'ExtrasVerify'
    $Controls.ExtrasRemoveButton.Content = Get-GuiText 'ExtrasRemove'
    foreach ($Id in @($Script:ExtraRows.Keys)) { Update-GuiExtraRow -Id $Id }
    if ($Script:CheatHeader) { $Script:CheatHeader.Text = Get-GuiText 'ExtrasCheatHeader' }
    foreach ($Key in $ToolKeys) { Update-GuiToolLabels -Key $Key }
    foreach ($Row in $Script:SummaryRows) { $Row.StateText = Get-GuiText ('State.' + $Row.State) }
    $Controls.SummaryList.Items.Refresh()
    Update-GuiStepTexts
    Update-GuiBoundTexts
    Update-GuiFlags
    Update-GuiThemeButton
    Write-GuiLog ('language {0}' -f $Code) -Level VERBOSE
}

function Update-GuiFlags {
    $Active = ConvertTo-GuiBrush $Palettes[$Script:ThemeName].Accent
    $Inactive = [System.Windows.Media.Brushes]::Transparent
    foreach ($Code in @($Script:FlagButtons.Keys)) {
        $Script:FlagButtons[$Code].BorderBrush = if ($Code -eq $Script:Lang) { $Active } else { $Inactive }
    }
}

function Get-GuiNextLanguage {
    # the language of the next flag (tests: -TestToggle)
    $Codes = @($Script:Languages.Keys | Sort-Object)
    $Index = [array]::IndexOf($Codes, $Script:Lang)
    return $Codes[($Index + 1) % $Codes.Count]
}

function Set-GuiBoundText {
    # a text of a key with values that is written again when the language changes; Color = status colour name or ''
    param([string]$Control, [string]$Key, [object[]]$Values = @(), [string]$SuffixKey = '', [string]$Color = '')
    $Script:BoundTexts[$Control] = [pscustomobject]@{ Key = $Key; Values = $Values; SuffixKey = $SuffixKey; Color = $Color }
    Write-GuiBoundText -Control $Control
}

function Write-GuiBoundText {
    param([string]$Control)
    $Bound = $Script:BoundTexts[$Control]
    $Text = Format-GuiText $Bound.Key $Bound.Values
    if ($Bound.SuffixKey) { $Text += Get-GuiText $Bound.SuffixKey }
    $Script:Controls[$Control].Text = $Text
    if ($Bound.Color) { $Script:Controls[$Control].Foreground = Get-GuiBrush $Bound.Color }
}

function Clear-GuiBoundText {
    # the control shows a text of the engine (English) or nothing from now on
    param([string]$Control, [string]$Text = '')
    $Script:BoundTexts.Remove($Control)
    $Script:Controls[$Control].Text = $Text
}

function Update-GuiBoundTexts {
    foreach ($Control in @($Script:BoundTexts.Keys)) { Write-GuiBoundText -Control $Control }
}

function Get-GuiEngineVersion {
    # the converter version, read from the engine file (no second copy of the number here)
    $Match = Select-String -LiteralPath $EnginePath -Pattern "^\`$ConverterVersion = '([^']+)'" | Select-Object -First 1
    if (!$Match) { return '' }
    return $Match.Matches[0].Groups[1].Value
}

# ---- tool rows ----------------------------------------------------------------------------------------------------
function Get-GuiToolKey {
    # the engine's summary row item -> tool key of the window, '' for other rows
    param([string]$Item)
    switch -Regex ($Item) {
        '^Python$' { return 'Python' }
        '^Python packages$' { return 'Packages' }
        '^ffmpeg$' { return 'Ffmpeg' }
        '^Steamless( \(for .+\))?$' { return 'Steamless' }
        '^RAD Video Tools' { return 'RadVideo' }
        '^ModLoader$' { return 'ModLoader' }
    }
    return ''
}

function Update-GuiToolLabels {
    param([string]$Key)
    $Controls = $Script:Controls
    $Controls['ToolName' + $Key].Text = Get-GuiText ('Tool.' + $Key)
    $Controls['ToolButton' + $Key].Content = Get-GuiText 'ToolButton'
    $State = if ($Script:ToolStates.ContainsKey($Key)) { $Script:ToolStates[$Key] } else { 'none' }
    $Controls['ToolState' + $Key].Text = Get-GuiText ('State.' + $State)
    $Controls['ToolChoice' + $Key].Text = Get-GuiChoiceText -Key $Key
}

function Get-GuiChoiceText {
    param([string]$Key)
    if (!$Script:ToolChoices.ContainsKey($Key)) { return (Get-GuiText 'ChoiceAsk') }
    $Choice = [string]$Script:ToolChoices[$Key]
    if ($Choice -eq 'install') { return (Get-GuiText 'ChoiceInstall') }
    if ($Choice -eq 'skip') { return (Get-GuiText 'ChoiceSkip') }
    return ('{0}: {1}' -f (Get-GuiText 'ChoicePath'), (Split-Path -Leaf ($Choice -replace '^path:', '')))
}

function Set-GuiToolRow {
    param([string]$Key, [pscustomobject]$Row)
    $Controls = $Script:Controls
    $Script:ToolStates[$Key] = $Row.State
    $Script:ToolColors[$Key] = $Row.Color
    $Brush = Get-GuiBrush $Row.Color
    $Controls['ToolDot' + $Key].Fill = $Brush
    $Controls['ToolState' + $Key].Text = Get-GuiText ('State.' + $Row.State)
    $Controls['ToolState' + $Key].Foreground = $Brush
    $Controls['ToolDetail' + $Key].Text = $Row.Detail
    $Controls['ToolDetail' + $Key].ToolTip = $Row.Detail
}

function Reset-GuiToolRows {
    $Script:ToolStates = @{}
    $Script:ToolColors = @{}
    foreach ($Key in $ToolKeys) {
        $Script:Controls['ToolDot' + $Key].Fill = Get-GuiBrush 'Gray'
        $Script:Controls['ToolDetail' + $Key].Text = ''
        $Script:Controls['ToolState' + $Key].Foreground = Get-GuiBrush 'Gray'
        Update-GuiToolLabels -Key $Key
    }
}

function Show-GuiToolMenu {
    # the "Install / Path" button of a row: what Apply does for this tool; the menu takes the colours of the mode
    param([string]$Key)
    $Button = $Script:Controls['ToolButton' + $Key]
    $Resources = $Script:Window.Resources
    $Menu = New-Object System.Windows.Controls.ContextMenu
    $Menu.Background = $Resources['CardBg']
    $Menu.Foreground = $Resources['Text']
    $Menu.BorderBrush = $Resources['InputBorder']
    Add-GuiMenuEntry -Menu $Menu -Text (Get-GuiText 'MenuInstall') -Tag ('{0}|install' -f $Key)
    Add-GuiMenuEntry -Menu $Menu -Text (Get-GuiText 'MenuPath') -Tag ('{0}|path' -f $Key)
    Add-GuiMenuEntry -Menu $Menu -Text (Get-GuiText 'MenuSkip') -Tag ('{0}|skip' -f $Key)
    Add-GuiMenuEntry -Menu $Menu -Text (Get-GuiText 'MenuAsk') -Tag ('{0}|ask' -f $Key)
    $Menu.PlacementTarget = $Button
    $Menu.IsOpen = $true
}

function Add-GuiMenuEntry {
    param([System.Windows.Controls.ContextMenu]$Menu, [string]$Text, [string]$Tag)
    $MenuItem = New-Object System.Windows.Controls.MenuItem
    $MenuItem.Header = $Text
    $MenuItem.Tag = $Tag
    $MenuItem.Foreground = $Menu.Foreground
    $MenuItem.Add_Click({ param($Control, $ClickData) Invoke-GuiSafe { Set-GuiToolChoice -Tag ([string]$Control.Tag) } })
    [void]$Menu.Items.Add($MenuItem)
}

function Set-GuiToolChoice {
    param([string]$Tag)
    $Key, $Action = $Tag.Split('|')
    switch ($Action) {
        'ask' { $Script:ToolChoices.Remove($Key) }
        'path' {
            $Path = Select-GuiFile -ExeName $ToolExeNames[$Key]
            if (!$Path) { return }
            $Script:ToolChoices[$Key] = 'path:' + $Path
        }
        default { $Script:ToolChoices[$Key] = $Action }
    }
    Write-GuiLog ('tool {0}: on Apply = {1}' -f $Key, $(if ($Script:ToolChoices.ContainsKey($Key)) { $Script:ToolChoices[$Key] } else { 'ask' }))
    Update-GuiToolLabels -Key $Key
}

# ---- build step list ------------------------------------------------------------------------------------------------
function Initialize-GuiSteps {
    # at start: the steps of the step file (the same reader as the engine), not run yet
    $Chain = Read-TruChainFile -Path $StepsPath
    foreach ($Problem in $Chain.Problems) { Write-GuiLog ('step file: ' + $Problem) -Level WARN }
    Set-GuiStepList -Steps @($Chain.Steps | ForEach-Object { [pscustomobject]@{ Id = $_.Id; Title = $_.Title; Todo = $_.Todo } })
    Write-GuiLog ('step file {0}: {1} steps, {2} problem(s)' -f $Chain.Path, $Chain.Steps.Count, $Chain.Problems.Count)
}

function Set-GuiStepList {
    # rebuilds the list (at start and when the engine announces the chain it runs); a placeholder shows "todo" at once
    param([object[]]$Steps)
    $Script:StepRows.Clear()
    $Script:StepTitles = @{}
    foreach ($Step in $Steps) {
        $Script:StepTitles[$Step.Id] = $Step.Title
        $State = if ($Step.Todo) { 'todo' } else { 'pending' }
        $Script:StepRows.Add((New-GuiStepRow -Id $Step.Id -State $State -Detail ([string]$Step.Todo)))
    }
}

function New-GuiStepRow {
    param([string]$Id, [string]$State, [string]$Detail)
    $Color = if ($ChainStates.ContainsKey($State)) { $ChainStates[$State] } else { 'Gray' }
    return [pscustomobject]@{ Id = $Id; Name = (Get-GuiStepName -Id $Id); State = $State; StateText = (Get-GuiText ('Chain.' + $State)); Detail = $Detail; Brush = (Get-GuiBrush $Color).PSObject.BaseObject }
}

function Get-GuiStepName {
    # window text Step.<id> of the current language, else of the reference language, else the English title of the
    # step file (a new step without window text still shows, with one log line)
    param([string]$Id)
    $Key = 'Step.' + $Id
    $Current = $Script:Languages[$Script:Lang]
    if ($Current -and $Current.Texts.Contains($Key)) { return $Current.Texts[$Key] }
    $Reference = $Script:Languages[$Script:RefLang]
    if ($Reference -and $Reference.Texts.Contains($Key)) { return (Get-GuiText -Key $Key) }
    Write-GuiStepTitleUsed -Id $Id
    return [string]$Script:StepTitles[$Id]
}

function Write-GuiStepTitleUsed {
    # once per step: no window text in any language file
    param([string]$Id)
    $SeenKey = 'title|' + $Id
    if ($Script:MissingSeen.ContainsKey($SeenKey)) { return }
    $Script:MissingSeen[$SeenKey] = $true
    Write-GuiLog ('step {0}: no text Step.{0} in the reference language {1} - the title of the step file is shown (add it to the language files, -CheckLanguages lists it)' -f $Id, $Script:RefLang) -Level WARN
}

function Set-GuiStepState {
    # event "chain" of the engine: the state and detail of one step
    param([pscustomobject]$Data)
    for ($Position = 0; $Position -lt $Script:StepRows.Count; $Position++) {
        if ($Script:StepRows[$Position].Id -ne $Data.Id) { continue }
        $Script:StepRows[$Position] = New-GuiStepRow -Id $Data.Id -State $Data.Status -Detail $Data.Detail
        $Script:Controls.StepList.ScrollIntoView($Script:StepRows[$Position])
        return
    }
}

function Update-GuiStepTexts {
    foreach ($Row in $Script:StepRows) {
        $Row.Name = Get-GuiStepName -Id $Row.Id
        $Row.StateText = Get-GuiText ('Chain.' + $Row.State)
    }
    $Script:Controls.StepList.Items.Refresh()
}

function Reset-GuiSteps {
    # before a run: every step back to "pending", placeholders stay "todo"
    for ($Position = 0; $Position -lt $Script:StepRows.Count; $Position++) {
        $Row = $Script:StepRows[$Position]
        if ($Row.State -eq 'todo') { continue }
        $Script:StepRows[$Position] = New-GuiStepRow -Id $Row.Id -State 'pending' -Detail ''
    }
}

# ---- extras list ----------------------------------------------------------------------------------------------------
function Initialize-GuiExtras {
    # at start: the manifests of the extras folder (the same reader as the engine), one row each, nothing checked yet
    $Read = Read-TruExtras -Folder $ExtrasPath
    $Script:ExtrasRead = $Read
    $Script:Controls.ExtrasPanel.Children.Clear()
    $Script:ExtraRows = [ordered]@{}
    $Script:CheatHeader = $null
    foreach ($Extra in @($Read.Extras | Where-Object { !$_.IsCheat })) { Add-GuiExtraRow -Extra $Extra }
    Add-GuiCheatRows -Cheats @($Read.Extras | Where-Object { $_.IsCheat })
    $Problems = if ($Read.Problems.Count) { ' - ' + ($Read.Problems -join '; ') } else { '' }
    Write-GuiLog ('extras folder {0}: {1} manifest(s){2}' -f $ExtrasPath, $Read.Extras.Count, $Problems)
    foreach ($Extra in @($Read.Extras | Where-Object { !$_.Usable })) { Write-GuiLog ('extra {0}: {1}' -f $Extra.Id, ($Extra.Problems -join '; ')) -Level WARN }
    if (!$Read.Extras.Count) {
        Set-GuiBoundText -Control 'ExtrasHint' -Key 'ExtrasNone' -Values @($ExtrasPath)
        return
    }
    Set-GuiBoundText -Control 'ExtrasHint' -Key 'ExtrasFound' -Values @($Read.Extras.Count)
    $Script:Controls.ExtrasHint.ToolTip = $ExtrasPath
}

function Add-GuiCheatRows {
    # cheats in a group of their own below the other extras, never ticked at start (extras/README.md a266bfc3)
    param([object[]]$Cheats)
    if (!$Cheats.Count) { return }
    $Header = New-Object System.Windows.Controls.TextBlock
    $Header.FontWeight = 'SemiBold'
    $Header.Margin = New-Object System.Windows.Thickness(0, 8, 0, 2)
    [void]$Script:Controls.ExtrasPanel.Children.Add($Header)
    $Script:CheatHeader = $Header
    $Header.Text = Get-GuiText 'ExtrasCheatHeader'
    foreach ($Extra in $Cheats) { Add-GuiExtraRow -Extra $Extra }
}

function New-GuiGridColumn {
    param([double]$Value, [System.Windows.GridUnitType]$Unit)
    $Column = New-Object System.Windows.Controls.ColumnDefinition
    $Column.Width = New-Object System.Windows.GridLength($Value, $Unit)
    return $Column
}

function New-GuiExtraCell {
    # a text cell of an extra row in the given column
    param([System.Windows.Controls.Grid]$Grid, [int]$Column)
    $Cell = New-Object System.Windows.Controls.TextBlock
    $Cell.Style = $Script:Window.FindResource('Cell')
    [System.Windows.Controls.Grid]::SetColumn($Cell, $Column)
    [void]$Grid.Children.Add($Cell)
    return $Cell
}

function New-GuiExtraCredits {
    # second line of an extra row: authors and licence (the installer shows them next to each switch, a266bfc3)
    param([System.Windows.Controls.Grid]$Grid)
    foreach ($Count in 1, 2) { $Grid.RowDefinitions.Add((New-Object System.Windows.Controls.RowDefinition)) }
    $Credits = New-Object System.Windows.Controls.TextBlock
    $Credits.FontSize = 11
    $Credits.Margin = New-Object System.Windows.Thickness(20, 0, 0, 0)
    $Credits.TextTrimming = 'CharacterEllipsis'
    $Credits.SetResourceReference([System.Windows.Controls.TextBlock]::ForegroundProperty, 'SubText')
    [System.Windows.Controls.Grid]::SetRow($Credits, 1)
    [System.Windows.Controls.Grid]::SetColumnSpan($Credits, 4)
    [void]$Grid.Children.Add($Credits)
    return $Credits
}

function Add-GuiExtraRow {
    # one row: switch (name + version, ticked = default on of the manifest), dot, category, default, state
    param([pscustomobject]$Extra)
    $Grid = New-Object System.Windows.Controls.Grid
    $Grid.Margin = New-Object System.Windows.Thickness(0, 2, 0, 2)
    $Grid.ColumnDefinitions.Add((New-GuiGridColumn 1 'Star'))
    $Grid.ColumnDefinitions.Add((New-GuiGridColumn 18 'Pixel'))
    foreach ($Width in 85, 105) { $Grid.ColumnDefinitions.Add((New-GuiGridColumn $Width 'Pixel')) }
    $Box = New-Object System.Windows.Controls.CheckBox
    $Box.Content = '{0} {1}' -f $Extra.Name, $Extra.VersionShort
    $Box.IsChecked = [bool]($Extra.Default -and $Extra.Usable)
    $Box.IsEnabled = [bool]$Extra.Usable
    $Box.VerticalAlignment = 'Center'
    $Box.Margin = New-Object System.Windows.Thickness(0, 0, 8, 0)
    [void]$Grid.Children.Add($Box)
    $Dot = New-Object System.Windows.Shapes.Ellipse
    $Dot.Width = 11
    $Dot.Height = 11
    [System.Windows.Controls.Grid]::SetColumn($Dot, 1)
    [void]$Grid.Children.Add($Dot)
    $State = if ($Extra.Usable) { 'none' } else { 'broken' }
    $Row = [pscustomobject]@{ Extra = $Extra; Grid = $Grid; Box = $Box; Dot = $Dot; CategoryBlock = (New-GuiExtraCell $Grid 2); StateBlock = (New-GuiExtraCell $Grid 3); CreditsBlock = (New-GuiExtraCredits $Grid); State = $State; Color = $(if ($Extra.Usable) { 'Gray' } else { 'Red' }); Detail = '' }
    $Script:ExtraRows[$Extra.Id] = $Row
    [void]$Script:Controls.ExtrasPanel.Children.Add($Grid)
    Update-GuiExtraRow -Id $Extra.Id
}

function Update-GuiExtraRow {
    # texts (language), colours (mode) and tooltip of one extra row
    param([string]$Id)
    $Row = $Script:ExtraRows[$Id]
    $Extra = $Row.Extra
    $Brush = Get-GuiBrush $Row.Color
    $Row.Dot.Fill = $Brush
    $Row.StateBlock.Foreground = $Brush
    $Row.StateBlock.Text = Get-GuiText ('ExtraState.' + $Row.State)
    $Row.CategoryBlock.Text = if ($ExtraCategories -contains $Extra.Category) { Get-GuiText ('ExtraCategory.' + $Extra.Category) } else { $Extra.Category }
    $DefaultText = if ($Extra.Default) { Get-GuiText 'ExtrasDefaultOn' } else { Get-GuiText 'ExtrasDefaultOff' }
    $Row.CreditsBlock.Text = Format-GuiText 'ExtrasBy' @($(if ($Extra.AuthorsText) { $Extra.AuthorsText } else { '?' }), $(if ($Extra.License) { $Extra.License } else { '?' }), $DefaultText)
    $Row.CreditsBlock.ToolTip = $Row.CreditsBlock.Text
    $Row.Grid.ToolTip = Get-GuiExtraTooltip -Row $Row
}

function Get-GuiExtraTooltip {
    # what the manifest says (tested, source, files; English, from the manifest) + the last result of the engine
    param([pscustomobject]$Row)
    $Extra = $Row.Extra
    $Lines = New-Object System.Collections.Generic.List[string]
    $Lines.Add(('{0} {1} ({2})' -f $Extra.Name, $Extra.Version, $Extra.Id))
    foreach ($Author in $Extra.Authors) { $Lines.Add(('{0} {1} ({2}){3}' -f (Get-GuiText 'ExtrasTipAuthor'), $Author.Name, $Author.Role, $(if ($Author.GitHub) { ', github.com/' + $Author.GitHub } else { '' }))) }
    $Lines.Add((Get-GuiText 'ExtrasTipTested'))
    $Lines.Add((Get-TruExtraTestedText -Extra $Extra))
    if ($Extra.SourceText) { $Lines.Add(('{0} {1}' -f (Get-GuiText 'ExtrasTipSource'), $Extra.SourceText)) }
    $Lines.Add(('{0} {1}' -f (Get-GuiText 'ExtrasTipFiles'), ($Extra.Files -join ', ')))
    $Lines.Add((Get-GuiText 'ExtrasTipPayload'))
    foreach ($Problem in $Extra.Problems) { $Lines.Add('! ' + $Problem) }
    if ($Row.Detail) { $Lines.Add(''); $Lines.Add($Row.Detail) }
    return ($Lines -join "`n")
}

function Set-GuiExtraState {
    # event "extra" of the engine: state, colour and detail of one extra
    param([pscustomobject]$Data)
    $Id = [string]$Data.Id
    if (!$Script:ExtraRows.Contains($Id)) {
        Write-GuiLog ('extra {0}: result of the engine, but no row (manifest not in {1}): {2} {3}' -f $Id, $ExtrasPath, $Data.State, $Data.Detail) -Level WARN
        return
    }
    $Row = $Script:ExtraRows[$Id]
    $Row.State = if ($ExtraStates -contains [string]$Data.State) { [string]$Data.State } else { 'none' }
    $Row.Color = [string]$Data.Color
    $Row.Detail = [string]$Data.Detail
    Update-GuiExtraRow -Id $Id
}

function Get-GuiChosenExtras {
    return @($Script:ExtraRows.Values | Where-Object { $_.Box.IsChecked -eq $true } | ForEach-Object { $_.Extra.Id })
}

function Start-GuiExtrasRun {
    # extras-check (none ticked = all) / extras-install / extras-verify / extras-remove (these need a tick)
    param([string]$Mode)
    if ($Mode -ne 'extras-check' -and !@(Get-GuiChosenExtras).Count) {
        Add-GuiLogLine (Get-GuiText 'ExtrasNoneSelected')
        return
    }
    Start-GuiRun -Mode $Mode
}

# ---- troubleshooting (engine -Diagnose = Get-TruDiagnosis.ps1) ------------------------------------------------------
function Set-GuiHint {
    # event "hint" of the engine: a line for the person in front of the window (move the camera while the
    # troubleshooting report records the game window; the game runs from the game folder / is being closed)
    param([pscustomobject]$Data)
    $Key = [string]$Data.Key
    if (@('DiagnoseCamera', 'GameRunning', 'GameClosing') -notcontains $Key) { return }
    Set-GuiBoundText -Control 'ProgressText' -Key $Key
    Add-GuiLogLine (Get-GuiText $Key)
}

function Set-GuiDiagnosis {
    # event "diagnosis": the report is written; the button "Open folder" shows its folder
    param([pscustomobject]$Data)
    $Script:DiagnosisReport = [string]$Data.Report
    $Script:DiagnosisFolder = [string]$Data.Folder
    $Button = $Script:Controls.DiagnoseOpenButton
    $Button.ToolTip = $Script:DiagnosisFolder
    $Button.Visibility = 'Visible'
    Write-GuiLog ('troubleshooting report {0}, zip "{1}"' -f $Data.Report, $Data.Zip)
}

function Open-GuiDiagnosisFolder {
    # only on a click: opens the report folder in Explorer
    if (!$Script:DiagnosisFolder -or !(Test-Path -LiteralPath $Script:DiagnosisFolder -PathType Container)) { return }
    Write-GuiLog ('open folder {0}' -f $Script:DiagnosisFolder)
    [void][System.Diagnostics.Process]::Start('explorer.exe', ('"{0}"' -f $Script:DiagnosisFolder))
}

# ---- folder and file dialogs ----------------------------------------------------------------------------------------
function Select-GuiFolder {
    param([string]$Start)
    $Dialog = New-Object System.Windows.Forms.FolderBrowserDialog
    if ($Start -and (Test-Path -LiteralPath $Start -PathType Container)) { $Dialog.SelectedPath = $Start }
    if ($Dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) { return '' }
    return $Dialog.SelectedPath
}

function Select-GuiFile {
    param([string]$ExeName)
    $Dialog = New-Object Microsoft.Win32.OpenFileDialog
    $Dialog.Filter = '{0}|{0}' -f $ExeName
    $Dialog.CheckFileExists = $true
    if (!$Dialog.ShowDialog()) { return '' }
    return $Dialog.FileName
}

# ---- background runs ------------------------------------------------------------------------------------------------
# runs inside its own runspace (handed over as the text of this script block, like YtDlp-Gui.ps1 does): loads the
# engine with -NoRun, sets the options as the engine's parameters, routes questions to the window through $Sync, then
# runs the same main function as the terminal
$RunnerScript = {
    param($EnginePath, $Mode, $Options, $Sync)
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    try {
        . $EnginePath -NoRun
        $Script:UiQueue = $Sync.Queue
        if ($Mode -eq 'discover') {
            $Found = @(Get-TruGameCandidates | ForEach-Object { [pscustomobject]@{ Source = $_.Source; Path = $_.Path; Detail = $_.Detail } })
            $Sync.Queue.Enqueue([pscustomobject]@{ Kind = 'games'; Data = $Found })
            return
        }
        # -WhatIf:$false: WhatIfPreference may be one of the values and must not stop setting the others
        foreach ($Name in @($Options.Parameters.Keys)) { Set-Variable -Name $Name -Value $Options.Parameters[$Name] -WhatIf:$false }
        $Script:Interactive = $false
        $Script:PresetAnswers = $Options.Answers
        if ($Options.UseWindowQuestions) {
            $Script:AskHandler = {
                param([string]$Kind, [string]$Text, [bool]$DefaultYes)
                $Sync.Answer = $null
                $Sync.Question = [pscustomobject]@{ Kind = $Kind; Text = $Text; DefaultYes = $DefaultYes }
                while ($null -eq $Sync.Answer) { Start-Sleep -Milliseconds 200 }
                $Answer = $Sync.Answer
                $Sync.Question = $null
                $Sync.Answer = $null
                return $Answer
            }
        }
        $Code = Invoke-TruConverterMain
        $Sync.Queue.Enqueue([pscustomobject]@{ Kind = 'done'; Data = [pscustomobject]@{ ExitCode = [int]@($Code)[-1] } })
    }
    catch {
        $Sync.Queue.Enqueue([pscustomobject]@{ Kind = 'failed'; Data = [pscustomobject]@{ Message = $_.Exception.Message; Where = $_.ScriptStackTrace } })
    }
    finally {
        $Sync.Busy = $false
    }
}

function Start-GuiJob {
    # one background runspace per run; the window stays responsive
    param([string]$Mode, [hashtable]$Options)
    $Sync = [hashtable]::Synchronized(@{ Queue = (New-Object 'System.Collections.Concurrent.ConcurrentQueue[object]'); Busy = $true; Question = $null; Answer = $null })
    $Runspace = [runspacefactory]::CreateRunspace()
    $Runspace.ApartmentState = 'STA'
    $Runspace.ThreadOptions = 'ReuseThread'
    $Runspace.Open()
    $PowerShell = [powershell]::Create()
    $PowerShell.Runspace = $Runspace
    [void]$PowerShell.AddScript($RunnerScript.ToString()).AddArgument($EnginePath).AddArgument($Mode).AddArgument($Options).AddArgument($Sync)
    $Handle = $PowerShell.BeginInvoke()
    $Script:Sync = $Sync
    $Script:Job = [pscustomobject]@{ Mode = $Mode; PowerShell = $PowerShell; Runspace = $Runspace; Handle = $Handle; Sync = $Sync; Started = Get-Date }
    Write-GuiLog ('background {0} started' -f $Mode)
}

function Get-GuiRunOptions {
    # Mode: check (changes nothing), apply (tools, build steps, game folder after a question), verify, restore;
    # extras-check / extras-install / extras-verify / extras-remove = the engine's -CheckExtras / -Extras <ticked>
    # with -Install / -Verify / -Restore
    param([string]$Mode)
    $Controls = $Script:Controls
    $Game = [string]$Controls.GameBox.Text
    $Confirmed = [bool]$Controls.GameConfirm.IsChecked -and $Game.Trim()
    $Chosen = if ($Mode -like 'extras-*') { @(Get-GuiChosenExtras) -join ',' } else { '' }
    $Parameters = @{ GameDir = $(if ($Confirmed) { $Game.Trim() } else { '' }); DlcDir = ([string]$Controls.DlcBox.Text).Trim(); WorkDir = ([string]$Controls.WorkBox.Text).Trim(); Apply = ($Mode -eq 'apply'); Verify = ($Mode -eq 'verify' -or $Mode -eq 'extras-verify'); Restore = ($Mode -eq 'restore' -or $Mode -eq 'extras-remove'); StepsFile = $StepsPath; Yes = $false; GameSource = 'Any'; TestMock = $TestMock; Trace = [bool]$Trace }
    $Parameters += @{ Install = ($Mode -eq 'extras-install'); CheckExtras = ($Mode -eq 'extras-check'); Extras = $Chosen; ExtrasDir = $ExtrasPath; Diagnose = ($Mode -eq 'diagnose') }
    if ($VerbosePreference -eq 'Continue') { $Parameters['VerbosePreference'] = 'Continue' }
    if ($DebugPreference -eq 'Continue') { $Parameters['DebugPreference'] = 'Continue' }
    # -WhatIf of the window goes to every engine run: it plans and changes nothing (engine Confirm-TruShouldProcess)
    if ($WhatIfPreference) { $Parameters['WhatIfPreference'] = $true }
    $Answers = @{}
    foreach ($Key in $Script:ToolChoices.Keys) { $Answers[$Key] = $Script:ToolChoices[$Key] }
    return @{ Parameters = $Parameters; Answers = $Answers; UseWindowQuestions = !$TestSnapshot }
}

function Start-GuiRun {
    # Mode check / apply / verify / restore; Restore and the game folder part of Apply ask again in the engine
    param([string]$Mode)
    if ($Script:Job) { return }
    if ($Mode -ne 'check' -and $TestSnapshot) {
        Write-GuiLog ('test snapshot: {0} is refused (tests only check)' -f $Mode) -Level WARN
        return
    }
    if ($Mode -eq 'apply' -and !(Confirm-GuiApply)) { return }
    $Script:RunMode = $Mode
    $Options = Get-GuiRunOptions -Mode $Mode
    Write-GuiLog ('run: mode {0}, game "{1}", dlc "{2}", work "{3}", steps "{4}", answers {5}' -f $Mode, $Options.Parameters.GameDir, $Options.Parameters.DlcDir, $Options.Parameters.WorkDir, $Options.Parameters.StepsFile, (($Options.Answers.GetEnumerator() | ForEach-Object { '{0}={1}' -f $_.Key, $_.Value }) -join ', '))
    $Script:SummaryRows.Clear()
    Reset-GuiToolRows
    Reset-GuiSteps
    $Script:Controls.LogBox.Clear()
    if (!$Options.Parameters.GameDir) { Add-GuiLogLine (Get-GuiText 'GameUnconfirmed') }
    Clear-GuiBoundText -Control 'VerdictText'
    $Script:Controls.Progress.Value = 0
    Set-GuiBoundText -Control 'ProgressText' -Key 'Running'
    Set-GuiBusy $true
    Start-GuiJob -Mode 'run' -Options $Options
}

function Confirm-GuiApply {
    $Answer = [System.Windows.MessageBox]::Show((Get-GuiText 'ApplyConfirm'), (Get-GuiText 'Title'), 'YesNo', 'Question', 'No')
    Write-GuiLog ('Apply confirmation: {0}' -f $Answer)
    return ($Answer -eq 'Yes')
}

function Set-GuiBusy {
    param([bool]$Busy)
    foreach ($Name in 'CheckButton', 'VerifyButton', 'RestoreButton', 'ApplyButton', 'GameBrowse', 'DlcBrowse', 'WorkBrowse', 'GameBox', 'GameConfirm', 'DlcBox', 'WorkBox', 'DiagnoseButton', 'ExtrasCheckButton', 'ExtrasInstallButton', 'ExtrasVerifyButton', 'ExtrasRemoveButton') {
        $Script:Controls[$Name].IsEnabled = !$Busy
    }
    foreach ($Key in $ToolKeys) { $Script:Controls['ToolButton' + $Key].IsEnabled = !$Busy }
    foreach ($Row in @($Script:ExtraRows.Values)) { $Row.Box.IsEnabled = !$Busy -and $Row.Extra.Usable }
}

# ---- events from the engine -----------------------------------------------------------------------------------------
function Add-GuiLogLine {
    param([string]$Text)
    $Box = $Script:Controls.LogBox
    $Box.AppendText($Text + "`r`n")
    $Box.ScrollToEnd()
}

function Receive-GuiEvents {
    # timer: takes up to 400 events per tick from the queue of the running job
    if (!$Script:Sync) { return }
    $UiEvent = $null
    for ($Count = 0; $Count -lt 400; $Count++) {
        if (!$Script:Sync.Queue.TryDequeue([ref]$UiEvent)) { break }
        Invoke-GuiEvent -UiEvent $UiEvent
    }
    Invoke-GuiQuestion
    Complete-GuiJob
}

function Invoke-GuiEvent {
    param([pscustomobject]$UiEvent)
    switch ($UiEvent.Kind) {
        'log' { Add-GuiEngineLog -Data $UiEvent.Data }
        'row' { Add-GuiRow -Data $UiEvent.Data }
        'step' { Set-GuiStep -Data $UiEvent.Data }
        'progress' { Set-GuiSubProgress -Data $UiEvent.Data }
        'summary' { Set-GuiSummary -Data $UiEvent.Data }
        'chainlist' { Set-GuiStepList -Steps @($UiEvent.Data.Steps) }
        'chain' { Set-GuiStepState -Data $UiEvent.Data }
        'extra' { Set-GuiExtraState -Data $UiEvent.Data }
        'hint' { Set-GuiHint -Data $UiEvent.Data }
        'diagnosis' { Set-GuiDiagnosis -Data $UiEvent.Data }
        'games' { Set-GuiGames -Found @($UiEvent.Data) }
        'done' { $Script:LastExit = $UiEvent.Data.ExitCode }
        'failed' { Set-GuiFailed -Data $UiEvent.Data }
    }
}

function Add-GuiEngineLog {
    param([pscustomobject]$Data)
    if ($Data.Level -eq 'DEBUG' -and $DebugPreference -ne 'Continue') { return }
    if ($Data.Level -eq 'VERBOSE' -and $VerbosePreference -ne 'Continue') { return }
    $Prefix = if ($Data.Level -eq 'INFO') { '' } else { '[' + $Data.Level + '] ' }
    Add-GuiLogLine ($Prefix + $Data.Message)
}

function Add-GuiRow {
    param([pscustomobject]$Data)
    # BaseObject: a WPF binding needs the brush itself, not the PowerShell wrapper around a function result
    $Row = [pscustomobject]@{ Item = $Data.Item; State = $Data.State; StateText = (Get-GuiText ('State.' + $Data.State)); Detail = $Data.Detail; Color = $Data.Color; Brush = (Get-GuiBrush $Data.Color).PSObject.BaseObject }
    $Index = -1
    for ($Position = 0; $Position -lt $Script:SummaryRows.Count; $Position++) {
        if ($Script:SummaryRows[$Position].Item -eq $Data.Item) { $Index = $Position }
    }
    if ($Index -ge 0) { $Script:SummaryRows[$Index] = $Row } else { $Script:SummaryRows.Add($Row) }
    $Key = Get-GuiToolKey -Item $Data.Item
    if ($Key) { Set-GuiToolRow -Key $Key -Row $Data }
}

function Set-GuiStep {
    param([pscustomobject]$Data)
    $Script:StepPercent = [double]$Data.Percent
    $Script:StepSpan = 100.0 / [double]$Data.Total
    $Script:Controls.Progress.Value = $Script:StepPercent
    Clear-GuiBoundText -Control 'ProgressText' -Text ('[{0}/{1}] {2}' -f $Data.Number, $Data.Total, $Data.Title)
}

function Set-GuiSubProgress {
    param([pscustomobject]$Data)
    $Script:Controls.Progress.Value = [Math]::Min(100, $Script:StepPercent + $Script:StepSpan * [double]$Data.Percent / 100)
    Clear-GuiBoundText -Control 'ProgressText' -Text ('{0}: {1}' -f $Data.Activity, $Data.Status)
}

function Set-GuiSummary {
    param([pscustomobject]$Data)
    $Values = @($Data.Ready, $Data.Missing, $Data.Warnings)
    $SuffixKey = ''
    if ($Data.Stopped) { $SuffixKey = 'Stopped' }
    if ($Data.Missing) { Set-GuiBoundText -Control 'VerdictText' -Key 'VerdictMissing' -Values $Values -SuffixKey $SuffixKey -Color 'Red' }
    else { Set-GuiBoundText -Control 'VerdictText' -Key 'VerdictReady' -Values $Values -SuffixKey $SuffixKey -Color 'Green' }
    Write-GuiLog ('summary: exit {0}, ready {1}, missing {2}, warning {3}, engine log {4}' -f $Data.ExitCode, $Data.Ready, $Data.Missing, $Data.Warnings, $Data.LogFile)
}

function Set-GuiFailed {
    param([pscustomobject]$Data)
    Add-GuiLogLine ('[ERROR] ' + (Format-GuiText 'Failed' @($Data.Message)))
    Set-GuiBoundText -Control 'VerdictText' -Key 'Failed' -Values @($Data.Message) -Color 'Red'
    Write-GuiLog ('background run failed: {0} {1}' -f $Data.Message, $Data.Where) -Level ERROR
}

function Set-GuiGames {
    # result of the search at start: the found installs fill the list, the first one is offered (not confirmed)
    param([object[]]$Found)
    $Controls = $Script:Controls
    foreach ($Game in $Found) { [void]$Controls.GameBox.Items.Add($Game.Path) }
    Write-GuiLog ('game search: {0} found' -f $Found.Count)
    if (!$Found.Count) {
        Set-GuiBoundText -Control 'GameHint' -Key 'GameNone'
        return
    }
    Set-GuiBoundText -Control 'GameHint' -Key 'GameFound' -Values @((@($Found | ForEach-Object { '{0} ({1})' -f $_.Path, $_.Source }) -join '; '))
    if (!$GameDir) { $Controls.GameBox.Text = $Found[0].Path }
}

function Invoke-GuiQuestion {
    # a question of the engine (SHA-256, install choice, game folder) as a dialog; the background run waits for it
    $Sync = $Script:Sync
    if ($Script:Asking -or !$Sync.Question -or $null -ne $Sync.Answer) { return }
    $Script:Asking = $true
    try { $Sync.Answer = Get-GuiAnswer -Question $Sync.Question }
    finally { $Script:Asking = $false }
}

function Get-GuiAnswer {
    param([pscustomobject]$Question)
    $Title = Get-GuiText 'QuestionTitle'
    if ($Question.Kind -eq 'choice') {
        $Result = [System.Windows.MessageBox]::Show((Format-GuiText 'ChoiceQuestion' @($Question.Text)), $Title, 'YesNoCancel', 'Question', 'Cancel')
        $Answer = switch ([string]$Result) { 'Yes' { 'install' } 'No' { 'skip' } default { 'stop' } }
        Write-GuiLog ('question "{0}" -> {1}' -f $Question.Text, $Answer)
        return $Answer
    }
    $Default = if ($Question.DefaultYes) { 'Yes' } else { 'No' }
    $Result = [System.Windows.MessageBox]::Show($Question.Text, $Title, 'YesNo', 'Question', $Default)
    Write-GuiLog ('question "{0}" -> {1}' -f $Question.Text, $Result)
    return ([string]$Result -eq 'Yes')
}

function Complete-GuiJob {
    # the background run has ended: collect its errors, free the runspace, enable the window again
    $Job = $Script:Job
    if (!$Job -or !$Job.Handle.IsCompleted -or !$Job.Sync.Queue.IsEmpty) { return }
    try { [void]$Job.PowerShell.EndInvoke($Job.Handle) }
    catch { Write-GuiLog ('background {0}: {1}' -f $Job.Mode, $_.Exception.Message) -Level ERROR }
    foreach ($Record in $Job.PowerShell.Streams.Error) { Write-GuiLog ('background {0} error: {1}' -f $Job.Mode, $Record) -Level ERROR }
    $Job.PowerShell.Dispose()
    $Job.Runspace.Dispose()
    $Script:Job = $null
    Write-GuiLog ('background {0} ended after {1:N1} s' -f $Job.Mode, ((Get-Date) - $Job.Started).TotalSeconds)
    Set-GuiBusy $false
    Complete-GuiRunEnd -Mode $Job.Mode
}

function Complete-GuiRunEnd {
    param([string]$Mode)
    if ($Mode -eq 'discover') {
        Set-GuiBoundText -Control 'ProgressText' -Key 'Idle'
        if ($AutoCheck) { Start-GuiRun -Mode 'check' }
        return
    }
    $Script:Controls.Progress.Value = 100
    Set-GuiBoundText -Control 'ProgressText' -Key 'Finished' -Values @($Script:LastExit)
    if ($Script:RunMode -eq 'diagnose' -and $Script:DiagnosisReport) { Set-GuiBoundText -Control 'ProgressText' -Key 'DiagnoseDone' -Values @($Script:DiagnosisReport) }
    if ($TestSnapshot -and !$Script:SnapshotDone) { Save-GuiSnapshotAndClose }
}

# ---- test snapshot --------------------------------------------------------------------------------------------------
function Save-GuiSnapshot {
    # an image of the window content only, rendered by WPF (nothing else of the screen)
    param([string]$Path)
    $Root = $Script:Controls.RootBorder
    $Root.UpdateLayout()
    $Bitmap = New-Object System.Windows.Media.Imaging.RenderTargetBitmap ([int]$Root.ActualWidth), ([int]$Root.ActualHeight), 96, 96, ([System.Windows.Media.PixelFormats]::Pbgra32)
    $Bitmap.Render($Root)
    $Encoder = New-Object System.Windows.Media.Imaging.PngBitmapEncoder
    $Encoder.Frames.Add([System.Windows.Media.Imaging.BitmapFrame]::Create($Bitmap))
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) -WhatIf:$false | Out-Null
    $Stream = [IO.File]::Create($Path)
    try { $Encoder.Save($Stream) }
    finally { $Stream.Dispose() }
    Write-GuiLog ('snapshot {0} ({1} x {2}), mode {3}, language {4}' -f $Path, [int]$Root.ActualWidth, [int]$Root.ActualHeight, $Script:ThemeName, $Script:Lang)
}

function Save-GuiSnapshotAndClose {
    $Script:SnapshotDone = $true
    $Path = [IO.Path]::GetFullPath($TestSnapshot)
    try {
        Save-GuiSnapshot -Path $Path
        if ($TestToggle) { Save-GuiToggledSnapshot -Path $Path }
    }
    catch { Write-GuiLog ('snapshot failed: {0}' -f $_.Exception.Message) -Level ERROR }
    $Script:Window.Close()
}

function Save-GuiToggledSnapshot {
    # tests: the other mode and the next language, switched in code as the buttons do, then a second image
    param([string]$Path)
    Switch-GuiTheme
    Set-GuiLanguage (Get-GuiNextLanguage)
    $ToggledPath = Join-Path (Split-Path -Parent $Path) ('{0}_toggled.png' -f [IO.Path]::GetFileNameWithoutExtension($Path))
    Save-GuiSnapshot -Path $ToggledPath
}

# ---- window events --------------------------------------------------------------------------------------------------
function Invoke-GuiSafe {
    # every event handler runs through here: an error goes to the window log and the log box, the window stays open
    param([scriptblock]$Action)
    try { & $Action }
    catch {
        Write-GuiLog ('event error: {0} {1}' -f $_.Exception.Message, $_.ScriptStackTrace) -Level ERROR
        Add-GuiLogLine ('[ERROR] ' + $_.Exception.Message)
    }
}

function Confirm-GuiClose {
    # closing while a run is active: ask; the background pipeline is stopped, started programs are not ended
    param([System.ComponentModel.CancelEventArgs]$CloseData)
    if (!$Script:Job) { return }
    if (!$Script:SnapshotDone -and !(Confirm-GuiCloseBusy)) {
        $CloseData.Cancel = $true
        return
    }
    if ($Script:Sync.Question) { $Script:Sync.Answer = $false }
    Write-GuiLog ('background {0} still running: its pipeline is stopped (started programs keep running)' -f $Script:Job.Mode) -Level WARN
    [void]$Script:Job.PowerShell.BeginStop($null, $null)
}

function Confirm-GuiCloseBusy {
    $Answer = [System.Windows.MessageBox]::Show((Get-GuiText 'CloseBusy'), (Get-GuiText 'Title'), 'YesNo', 'Warning', 'No')
    Write-GuiLog ('close while running: {0}' -f $Answer)
    return ($Answer -eq 'Yes')
}

function Register-GuiEvents {
    $Controls = $Script:Controls
    $Controls.ThemeButton.Add_Click({ Invoke-GuiSafe { Switch-GuiTheme } })
    $Controls.CheckButton.Add_Click({ Invoke-GuiSafe { Start-GuiRun -Mode 'check' } })
    $Controls.VerifyButton.Add_Click({ Invoke-GuiSafe { Start-GuiRun -Mode 'verify' } })
    $Controls.RestoreButton.Add_Click({ Invoke-GuiSafe { Start-GuiRun -Mode 'restore' } })
    $Controls.ApplyButton.Add_Click({ Invoke-GuiSafe { Start-GuiRun -Mode 'apply' } })
    $Controls.DiagnoseButton.Add_Click({ Invoke-GuiSafe { Start-GuiRun -Mode 'diagnose' } })
    $Controls.DiagnoseOpenButton.Add_Click({ Invoke-GuiSafe { Open-GuiDiagnosisFolder } })
    $Controls.ExtrasCheckButton.Add_Click({ Invoke-GuiSafe { Start-GuiExtrasRun -Mode 'extras-check' } })
    $Controls.ExtrasInstallButton.Add_Click({ Invoke-GuiSafe { Start-GuiExtrasRun -Mode 'extras-install' } })
    $Controls.ExtrasVerifyButton.Add_Click({ Invoke-GuiSafe { Start-GuiExtrasRun -Mode 'extras-verify' } })
    $Controls.ExtrasRemoveButton.Add_Click({ Invoke-GuiSafe { Start-GuiExtrasRun -Mode 'extras-remove' } })
    $Controls.CloseButton.Add_Click({ Invoke-GuiSafe { $Script:Window.Close() } })
    $Controls.GameBrowse.Add_Click({ Invoke-GuiSafe { Set-GuiFolderField -Field 'GameBox' -Confirm $true } })
    $Controls.DlcBrowse.Add_Click({ Invoke-GuiSafe { Set-GuiFolderField -Field 'DlcBox' -Confirm $false } })
    $Controls.WorkBrowse.Add_Click({ Invoke-GuiSafe { Set-GuiFolderField -Field 'WorkBox' -Confirm $false } })
    foreach ($Key in $ToolKeys) {
        $Controls['ToolButton' + $Key].Tag = $Key
        $Controls['ToolButton' + $Key].Add_Click({ param($Control, $ClickData) Invoke-GuiSafe { Show-GuiToolMenu -Key ([string]$Control.Tag) } })
    }
    $Script:Window.Add_Closing({ param($Control, $CloseData) Invoke-GuiSafe { Confirm-GuiClose -CloseData $CloseData } })
}

function Set-GuiFolderField {
    # a folder chosen in the dialog; for the game folder choosing counts as confirming
    param([string]$Field, [bool]$Confirm)
    $Box = $Script:Controls[$Field]
    $Path = Select-GuiFolder -Start ([string]$Box.Text)
    if (!$Path) { return }
    $Box.Text = $Path
    if ($Confirm) { $Script:Controls.GameConfirm.IsChecked = $true }
    Write-GuiLog ('{0} = {1}' -f $Field, $Path)
}

function Initialize-GuiFields {
    $Controls = $Script:Controls
    $Controls.DlcBox.Text = $DlcDir
    $Controls.WorkBox.Text = $WorkDir
    if ($GameDir) {
        $Controls.GameBox.Text = $GameDir
        $Controls.GameConfirm.IsChecked = $true
    }
}

function Start-GuiTimers {
    $Timer = New-Object System.Windows.Threading.DispatcherTimer
    $Timer.Interval = [TimeSpan]::FromMilliseconds(150)
    $Timer.Add_Tick({ Invoke-GuiSafe { Receive-GuiEvents } })
    $Timer.Start()
    $Script:EventTimer = $Timer
    if (!$TestSnapshot) { return }
    # tests: the window closes itself after 300 s at the latest, so that it never stays open
    $Guard = New-Object System.Windows.Threading.DispatcherTimer
    $Guard.Interval = [TimeSpan]::FromSeconds(300)
    $Guard.Add_Tick({ Invoke-GuiSafe { Write-GuiLog 'test guard: 300 s reached, window closes' -Level WARN; $Script:SnapshotDone = $true; $Script:Window.Close() } })
    $Guard.Start()
    $Script:GuardTimer = $Guard
}

function Invoke-GuiTestRender {
    # -TestRender: the window content laid out and saved as an image without showing a window; returns the exit code
    Open-GuiLog
    if (!(Initialize-GuiLanguages)) { return 1 }
    $Script:Window = New-GuiWindow
    $Script:ThemeName = Resolve-GuiTheme
    Initialize-GuiFlagButtons
    Set-GuiTheme $Script:ThemeName
    Initialize-GuiSteps
    Initialize-GuiExtras
    Set-GuiLanguage $Script:Lang
    Initialize-GuiFields
    Reset-GuiToolRows
    if ($TestState) { Use-GuiTestState -Path $TestState }
    $Root = $Script:Controls.RootBorder
    $Root.Measure((New-Object System.Windows.Size 1084, 941))
    $Root.Arrange((New-Object System.Windows.Rect 0, 0, 1084, 941))
    Save-GuiSnapshot -Path ([IO.Path]::GetFullPath($TestRender))
    return 0
}

function Use-GuiTestState {
    # the build steps of a state.json as engine events (tests: the list with real states, without a run)
    param([string]$Path)
    $State = [IO.File]::ReadAllText([IO.Path]::GetFullPath($Path)) | ConvertFrom-Json
    foreach ($Property in $State.chain.steps.PSObject.Properties) { Set-GuiStepState -Data ([pscustomobject]@{ Id = $Property.Name; Status = [string]$Property.Value.status; Detail = [string]$Property.Value.result }) }
    Write-GuiLog ('test state {0}: {1} steps' -f $Path, @($State.chain.steps.PSObject.Properties).Count)
    if (!$State.PSObject.Properties['extras'] -or !$State.extras) { return }
    foreach ($Property in $State.extras.PSObject.Properties) { Set-GuiExtraState -Data ([pscustomobject]@{ Id = $Property.Name; State = [string]$Property.Value.state; Color = (Get-TruExtraColor -State ([string]$Property.Value.state)); Detail = [string]$Property.Value.detail }) }
    Write-GuiLog ('test state {0}: {1} extras' -f $Path, @($State.extras.PSObject.Properties).Count)
}

function Show-GuiStartError {
    # before the language files are read there is no text table: one fixed two-language message
    param([string]$Message)
    Write-GuiLog $Message -Level ERROR
    [void][System.Windows.MessageBox]::Show($Message, 'trudlcport converter')
}

# ---- main -----------------------------------------------------------------------------------------------------------
if ($CheckLanguages) {
    Open-GuiLog
    $CheckExit = Invoke-GuiLanguageCheck
    Write-Host ('Log: {0}' -f $Script:GuiLogFile)
    exit $CheckExit
}
if ($TestRender) {
    $RenderExit = Invoke-GuiTestRender
    Write-Host ('Log: {0}' -f $Script:GuiLogFile)
    exit $RenderExit
}
if ($NoWindow) { return }
if ($Trace) { Set-PSDebug -Trace 1 }
try {
    Open-GuiLog
    if (!(Initialize-GuiLanguages)) {
        Show-GuiStartError ('Sprachdateien fehlen / language files missing (TruConverter.*.xml with reference="true"): {0}' -f $LanguageFolder)
        return
    }
    if ([System.Threading.Thread]::CurrentThread.GetApartmentState() -ne 'STA') {
        Show-GuiStartError (Format-GuiText 'NeedSta' @($GuiScriptPath))
        return
    }
    if (!(Test-Path -LiteralPath $EnginePath -PathType Leaf)) {
        Show-GuiStartError (Format-GuiText 'EngineMissing' @($EnginePath))
        return
    }
    $Script:Window = New-GuiWindow
    $Script:ThemeName = Resolve-GuiTheme
    Initialize-GuiFlagButtons
    Set-GuiTheme $Script:ThemeName
    Initialize-GuiSteps
    Initialize-GuiExtras
    Set-GuiLanguage $Script:Lang
    Initialize-GuiFields
    Reset-GuiToolRows
    Register-GuiEvents
    Start-GuiTimers
    Set-GuiBoundText -Control 'ProgressText' -Key 'Searching'
    Set-GuiBusy $true
    Start-GuiJob -Mode 'discover' -Options @{}
    [void]$Script:Window.ShowDialog()
    Write-GuiLog 'window closed'
}
finally {
    if ($Script:EventTimer) { $Script:EventTimer.Stop() }
    if ($Script:GuardTimer) { $Script:GuardTimer.Stop() }
    if ($Trace) { Set-PSDebug -Off }
    if ($Script:GuiLogFile) { Write-Host ('Window log: {0}' -f $Script:GuiLogFile) }
}
