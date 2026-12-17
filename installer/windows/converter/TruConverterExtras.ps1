<#
.SYNOPSIS
    trudlcport converter: the optional extras (read the manifests extras/<id>/extra.json, list them, check them against
    the installed tru.exe with tools/extras_check.py, install / verify / remove each extra with a backup).

.DESCRIPTION
    Loaded with a dot by Invoke-TruConverter.ps1 (the engine) and by the window Show-TruConverter.ps1. The file only
    defines functions: no variables, nothing runs when it is loaded.

    The manifest format belongs to the upstream project (extras/README.md, issue / PR #115, still open) and may change;
    this reader follows extras-base a266bfc3 (2026-12-13): authors and license in every manifest, one pinned source
    {repo, commit, tag, path, sites_path, asset {name, sha256}}, categories parity / qol / cheat / enhancement (a cheat
    is never on by default and is shown apart), the site list inline or named by source.sites_path.
    Therefore only ConvertTo-TruExtra reads the JSON fields; every other part of the converter uses the object it
    returns (New-TruExtraObject). A new or renamed field = one change there. Reading needs nothing else (the window uses
    it for its list); the other parts use functions of the engine: Write-TruLog, Add-TruRow, Get-TruFileHash,
    Invoke-TruProcess, Confirm-TruChoice, Send-TruUiEvent, Save-TruState, Get-TruInstallRefusal, Select-TruGame,
    Select-TruPython, Get-TruPythonCandidates, Test-TruInstalledFiles, Read-TruInstallRecord.

    Rules (extras/README.md of #115, installer plan #113):
      - an extra is optional; it sits on top of the core and never changes a core file (tru.exe, its backups, mods\,
        binkw32.dll, the install records, a file of the core install record) - such a file name is refused;
      - before an extra is installed, tools/extras_check.py must pass for it on the installed tru.exe: every site
        "match", no "overlap" with a patched core site, no "clash" with another selected or installed extra ("near" is
        shown as info); otherwise the extra is refused with the line of the tool;
      - removing an extra puts back exactly what was there before (files it replaced come back from their backup,
        its own files get the suffix .removed_<time>, nothing is deleted) and checks that tru.exe is unchanged;
      - the record of the extras is trudlcport_extras.json in the game folder (separate from the core record
        trudlcport_install.json, so the core can be verified / restored on its own).
      - site lists named by source.sites_path are read by the gate from <work folder>\extras\cache; -FetchExtraSites
        lets it download them at the pinned commit (never in test mode); not there = "unresolved" = not released.
    Not built yet (marked "# TODO:"): downloading the plugin binary (source.asset, release file + SHA-256; until
    then only a local folder -ExtrasFilesDir), registry values of an extra.
#>

# ---- reading the manifests (no engine function needed) -------------------------------------------------------------
function Get-TruExtraSchema {
    # fields of extras/README.md (extras-base a266bfc3, 2026-12-13: authors, license, one pinned source, cheat
    # category) plus the fields the upstream manifests use (profile, build, category_note, default of an earlier qol
    # manifest); another field is an info "unknown field" (the format may grow), never a stop. Required / Lists /
    # Categories / source rules as tools/extras_check.py validate() checks them: a manifest it would reject stops the
    # whole gate, so the converter marks it "not usable" and never hands it over.
    return @{
        Known      = @('id', 'name', 'version', 'category', 'category_note', 'default', 'authors', 'license', 'source', 'exe', 'tested', 'files', 'registry', 'profile', 'build', 'sites', 'runtime', 'bss')
        Required   = @('name', 'version', 'exe', 'license')
        Lists      = @('runtime', 'bss', 'files', 'registry', 'tested', 'sites')
        Categories = @('parity', 'qol', 'cheat', 'enhancement')
        RepoUrl    = '^https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9._-]+$'
        Commit     = '^[0-9a-f]{40}$'
        Sha256     = '^[0-9a-f]{64}$'
    }
}

function Read-TruExtras {
    # every <Folder>\<id>\extra.json, sorted by id; a broken manifest is an object with Problems, never a throw
    param([string]$Folder)
    $Result = [pscustomobject]@{ Folder = $Folder; Extras = @(); Problems = @() }
    if (!$Folder -or !(Test-Path -LiteralPath $Folder -PathType Container)) {
        $Result.Problems = @('extras folder not found: ' + $Folder)
        return $Result
    }
    $List = New-Object System.Collections.Generic.List[object]
    foreach ($Directory in @(Get-ChildItem -LiteralPath $Folder -Directory | Sort-Object Name)) {
        $Manifest = Join-Path $Directory.FullName 'extra.json'
        if (!(Test-Path -LiteralPath $Manifest -PathType Leaf)) { continue }
        $List.Add((Read-TruExtraManifest -Path $Manifest))
    }
    $Result.Extras = $List.ToArray()
    return $Result
}

function Read-TruExtraManifest {
    param([string]$Path)
    $FolderName = Split-Path -Leaf (Split-Path -Parent $Path)
    try { $Json = [IO.File]::ReadAllText($Path) | ConvertFrom-Json }
    catch { return (New-TruExtraObject -Id $FolderName -Path $Path -Problems @('not readable as JSON: ' + $_.Exception.Message)) }
    return (ConvertTo-TruExtra -Json $Json -Path $Path -FolderName $FolderName)
}

function New-TruExtraObject {
    # the internal object of one extra: the only shape the rest of the converter knows
    param([string]$Id, [string]$Path, [string[]]$Problems = @())
    return [pscustomobject]@{
        Id = $Id; Name = $Id; Version = ''; VersionShort = ''; Category = ''; IsCheat = $false; Default = $false; DefaultText = 'off'
        Authors = @(); AuthorsText = ''; License = ''
        SourceRepo = ''; SourceCommit = ''; SourceTag = ''; SourcePath = ''; SourceSitesPath = ''; SourceAsset = ''; SourceSha256 = ''; SourceText = ''
        Exe = ''; Tested = @(); Files = @(); Registry = @(); Sites = @(); SitesInline = $false; WriteSiteCount = 0
        Unknown = @(); Problems = @($Problems); Path = $Path; Folder = (Split-Path -Parent $Path); Usable = !@($Problems).Count
    }
}

function Get-TruJsonValue {
    # a field of a JSON object or $null; names are case-sensitive like in Python
    param([object]$Json, [string]$Name)
    foreach ($Property in $Json.PSObject.Properties) { if ($Property.Name -ceq $Name) { return $Property.Value } }
    return $null
}

function ConvertTo-TruExtra {
    # the JSON of one manifest -> New-TruExtraObject; the checks of tools/extras_check.py validate() plus plain file names
    param([object]$Json, [string]$Path, [string]$FolderName)
    if ($Json -isnot [System.Management.Automation.PSCustomObject]) { return (New-TruExtraObject -Id $FolderName -Path $Path -Problems @('not a JSON object')) }
    $Schema = Get-TruExtraSchema
    $Problems = New-Object System.Collections.Generic.List[string]
    $Names = @($Json.PSObject.Properties | ForEach-Object { $_.Name })
    $Id = [string](Get-TruJsonValue $Json 'id')
    if ($Id -cne $FolderName) { $Problems.Add(('id "{0}" is not the folder name "{1}"' -f $Id, $FolderName)) }
    foreach ($Key in $Schema.Required) { if ($Names -cnotcontains $Key) { $Problems.Add('missing ' + $Key) } }
    $Extra = New-TruExtraObject -Id $FolderName -Path $Path
    Set-TruExtraTexts -Extra $Extra -Json $Json -Schema $Schema -Problems $Problems
    Set-TruExtraCredits -Extra $Extra -Json $Json -Problems $Problems
    Set-TruExtraLists -Extra $Extra -Json $Json -Schema $Schema -Problems $Problems
    Set-TruExtraSource -Extra $Extra -Json $Json -Schema $Schema -Problems $Problems
    $Extra.Unknown = @($Names | Where-Object { $Schema.Known -cnotcontains $_ })
    $Extra.Problems = $Problems.ToArray()
    $Extra.Usable = !$Problems.Count
    return $Extra
}

function Set-TruExtraTexts {
    param([pscustomobject]$Extra, [object]$Json, [hashtable]$Schema, [System.Collections.Generic.List[string]]$Problems)
    $Name = Get-TruJsonValue $Json 'name'
    if ($Name) { $Extra.Name = [string]$Name }
    $Extra.Version = [string](Get-TruJsonValue $Json 'version')
    $Extra.VersionShort = ($Extra.Version -split '\s+')[0]
    $Extra.Category = [string](Get-TruJsonValue $Json 'category')
    if ($Schema.Categories -cnotcontains $Extra.Category) { $Problems.Add(('category must be one of {0} (is "{1}")' -f ($Schema.Categories -join ', '), $Extra.Category)) }
    $Extra.Exe = [string](Get-TruJsonValue $Json 'exe')
    $Extra.IsCheat = $Extra.Category -ceq 'cheat'
    $Default = Get-TruJsonValue $Json 'default'
    $Extra.Default = !$Extra.IsCheat -and (($Default -eq $true) -or ([string]$Default -match '^(on|true|yes)$'))
    $Extra.DefaultText = Get-TruExtraDefaultText -Extra $Extra -Default $Default
}

function Get-TruExtraDefaultText {
    # a cheat is never on by default, whatever the manifest says (extras/README.md a266bfc3)
    param([pscustomobject]$Extra, [object]$Default)
    if ($Extra.IsCheat) { return 'off (cheat: never on by default)' }
    if ($null -eq $Default) { return 'off (no "default" field: off by default, extras/README.md)' }
    if ($Extra.Default) { return 'on' }
    return 'off'
}

function Set-TruExtraCredits {
    # authors (non-empty list of {name, github, role}) and license: shown next to every switch and in the credits
    param([pscustomobject]$Extra, [object]$Json, [System.Collections.Generic.List[string]]$Problems)
    $Extra.License = [string](Get-TruJsonValue $Json 'license')
    $Authors = @(Get-TruJsonValue $Json 'authors' | Where-Object { $null -ne $_ })
    $Valid = (Test-TruJsonList -Json $Json -Name 'authors') -and $Authors.Count -and !@($Authors | Where-Object { $_ -isnot [System.Management.Automation.PSCustomObject] -or !(Get-TruJsonValue $_ 'name') }).Count
    if (!$Valid) {
        $Problems.Add('authors must be a non-empty list of {name, github, role}')
        return
    }
    $Extra.Authors = @($Authors | ForEach-Object { [pscustomobject]@{ Name = [string](Get-TruJsonValue $_ 'name'); GitHub = [string](Get-TruJsonValue $_ 'github'); Role = [string](Get-TruJsonValue $_ 'role') } })
    $Extra.AuthorsText = (@($Extra.Authors | ForEach-Object { $_.Name }) -join ', ')
}

function Set-TruExtraLists {
    param([pscustomobject]$Extra, [object]$Json, [hashtable]$Schema, [System.Collections.Generic.List[string]]$Problems)
    foreach ($Key in $Schema.Lists) {
        if (!(Test-TruJsonList -Json $Json -Name $Key)) { $Problems.Add($Key + ' must be a list') }
    }
    $Extra.Files = @(Get-TruJsonValue $Json 'files' | Where-Object { $null -ne $_ } | ForEach-Object { [string]$_ })
    foreach ($File in $Extra.Files) {
        if (!(Test-TruPlainFileName $File)) { $Problems.Add(('files: "{0}" is not a plain file name next to tru.exe' -f $File)) }
    }
    $Extra.Registry = @(Get-TruJsonValue $Json 'registry' | Where-Object { $null -ne $_ })
    $Extra.Tested = @(Get-TruJsonValue $Json 'tested' | Where-Object { $null -ne $_ } | ForEach-Object { ConvertTo-TruExtraTested $_ })
    $Sites = @(Get-TruJsonValue $Json 'sites' | Where-Object { $null -ne $_ })
    for ($SiteIndex = 0; $SiteIndex -lt $Sites.Count; $SiteIndex++) {
        foreach ($Problem in (Get-TruExtraSiteProblems -Site $Sites[$SiteIndex])) { $Problems.Add(('site {0}: {1}' -f $SiteIndex, $Problem)) }
    }
    $Extra.Sites = $Sites
    $Extra.SitesInline = @($Json.PSObject.Properties | Where-Object { $_.Name -ceq 'sites' }).Count -gt 0
    $Extra.WriteSiteCount = @($Sites | Where-Object { $_.PSObject.Properties['writes'] -and $_.writes -eq $true }).Count
}

function Test-TruJsonList {
    # $true when the field is absent or a JSON list; checked here and not through Get-TruJsonValue, because a function
    # that returns a list of one element hands back the element itself (a one-file "files" looked like a text)
    param([object]$Json, [string]$Name)
    foreach ($Property in $Json.PSObject.Properties) {
        if ($Property.Name -ceq $Name) { return ($null -eq $Property.Value -or $Property.Value -is [array]) }
    }
    return $true
}

function Test-TruPlainFileName {
    param([string]$Name)
    if (!$Name -or $Name -match '[\\/:*?"<>|]' -or $Name -eq '.' -or $Name -eq '..') { return $false }
    return ($Name -eq $Name.Trim())
}

function ConvertTo-TruExtraTested {
    # one "tested" entry {build, core, level, note} -> object + one line of text (tooltip, list)
    param([object]$Entry)
    $Build = [string](Get-TruJsonValue $Entry 'build')
    $Core = [string](Get-TruJsonValue $Entry 'core')
    $Level = [string](Get-TruJsonValue $Entry 'level')
    $Note = [string](Get-TruJsonValue $Entry 'note')
    $Text = '{0}, {1}: {2}' -f $Build, $Core, $Level
    if ($Note) { $Text += ' - ' + $Note }
    return [pscustomobject]@{ Build = $Build; Core = $Core; Level = $Level; Note = $Note; Text = $Text }
}

function Get-TruExtraSiteProblems {
    # the site checks of tools/extras_check.py validate(): va / orig hex, len int >= orig bytes and >= 1, writes bool,
    # calls hex
    param([object]$Site)
    $Problems = New-Object System.Collections.Generic.List[string]
    $Va = [string](Get-TruJsonValue $Site 'va')
    $Orig = ([string](Get-TruJsonValue $Site 'orig')) -replace '\s', ''
    if ($Va -notmatch '^(0[xX])?[0-9a-fA-F]+$' -or $Orig -notmatch '^([0-9a-fA-F]{2})*$') {
        $Problems.Add('va / orig must be hex strings')
        return $Problems.ToArray()
    }
    $Length = Get-TruJsonValue $Site 'len'
    if (($Length -isnot [int] -and $Length -isnot [long]) -or $Length -lt ($Orig.Length / 2) -or $Length -lt 1) { $Problems.Add('len must be an int >= the orig length') }
    if ((Get-TruJsonValue $Site 'writes') -isnot [bool]) { $Problems.Add('writes must be true or false') }
    foreach ($Target in @(Get-TruJsonValue $Site 'calls' | Where-Object { $null -ne $_ })) {
        if ([string]$Target -notmatch '^(0[xX])?[0-9a-fA-F]+$') { $Problems.Add('calls must be hex strings') }
    }
    return $Problems.ToArray()
}

function Set-TruExtraSource {
    # "source" = the one pinned place of the code: {repo, commit (40 hex), tag, path, sites_path, asset {name, sha256}
    # or null}; the site list is inline ("sites") or named by source.sites_path (read by the gate from its cache)
    param([pscustomobject]$Extra, [object]$Json, [hashtable]$Schema, [System.Collections.Generic.List[string]]$Problems)
    $Source = Get-TruJsonValue $Json 'source'
    if ($Source -isnot [System.Management.Automation.PSCustomObject]) {
        $Problems.Add('source must be an object {repo, commit, path, ...}')
        return
    }
    $Extra.SourceRepo = [string](Get-TruJsonValue $Source 'repo')
    $Extra.SourceCommit = [string](Get-TruJsonValue $Source 'commit')
    $Extra.SourceTag = [string](Get-TruJsonValue $Source 'tag')
    $Extra.SourcePath = [string](Get-TruJsonValue $Source 'path')
    $Extra.SourceSitesPath = [string](Get-TruJsonValue $Source 'sites_path')
    if ($Extra.SourceRepo -cnotmatch $Schema.RepoUrl) { $Problems.Add('source.repo must be https://github.com/<owner>/<name>') }
    if ($Extra.SourceCommit -cnotmatch $Schema.Commit) { $Problems.Add('source.commit must be a full 40-character commit') }
    if ((Get-TruJsonValue $Source 'path') -isnot [string]) { $Problems.Add('missing source.path') }
    if (!$Extra.SitesInline -and (Get-TruJsonValue $Source 'sites_path') -isnot [string]) { $Problems.Add('missing sites (inline, or source.sites_path)') }
    Set-TruExtraAsset -Extra $Extra -Asset (Get-TruJsonValue $Source 'asset') -Schema $Schema -Problems $Problems
    $Extra.SourceText = Get-TruExtraSourceText -Extra $Extra
}

function Set-TruExtraAsset {
    # source.asset: optional until the author publishes a release; null or {name, sha256 (64 hex)}
    param([pscustomobject]$Extra, [object]$Asset, [hashtable]$Schema, [System.Collections.Generic.List[string]]$Problems)
    if ($null -eq $Asset) { return }
    $Name = Get-TruJsonValue $Asset 'name'
    $Sha256 = [string](Get-TruJsonValue $Asset 'sha256')
    if ($Asset -isnot [System.Management.Automation.PSCustomObject] -or $Name -isnot [string] -or $Sha256 -cnotmatch $Schema.Sha256) {
        $Problems.Add('source.asset must be {name, sha256 (64 hex)}')
        return
    }
    $Extra.SourceAsset = $Name
    $Extra.SourceSha256 = $Sha256
}

function Get-TruExtraSourceText {
    # one line: repository, pinned commit (short), tag, folder, where the sites come from, release asset
    param([pscustomobject]$Extra)
    $Commit = if ($Extra.SourceCommit.Length -ge 10) { $Extra.SourceCommit.Substring(0, 10) } else { $Extra.SourceCommit }
    $Parts = New-Object System.Collections.Generic.List[string]
    $Parts.Add(('{0} at {1}' -f $Extra.SourceRepo, $Commit))
    if ($Extra.SourceTag) { $Parts.Add('tag ' + $Extra.SourceTag) }
    if ($Extra.SourcePath) { $Parts.Add('path ' + $Extra.SourcePath) }
    if ($Extra.SourceSitesPath) { $Parts.Add('sites from ' + $Extra.SourceSitesPath) }
    $Parts.Add($(if ($Extra.SourceAsset) { 'release asset {0} (sha256 {1})' -f $Extra.SourceAsset, $Extra.SourceSha256.Substring(0, 12) } else { 'no release asset yet' }))
    return ($Parts -join ', ')
}

function Get-TruExtraTestedText {
    # the "tested" entries as lines (window tooltip, -ListExtras)
    param([pscustomobject]$Extra)
    if (!$Extra.Tested.Count) { return 'tested: (none listed)' }
    return ((@($Extra.Tested | ForEach-Object { '- ' + $_.Text })) -join "`n")
}

function Get-TruExtraRecordName { return 'trudlcport_extras.json' }

function Get-TruExtraPayloadTodo {
    # TODO: not built yet - fetching the plugin binary of an extra. Since extras-base a266bfc3 the manifest may name
    # it: source.asset {name, sha256} = the author's release file at the pinned commit (null until the author
    # publishes one; extras/README.md "the installer fetches exactly that pinned state"). To build: GitHub release of
    # source.repo at source.tag / source.commit, asset by name, download (Save-TruDownload) and SHA-256 against
    # source.asset.sha256 (SHA-256 rule case b, Test-TruSha256), then unpack the "files". Until then only a local
    # folder given with -ExtrasFilesDir (tests, own builds) can be installed.
    param([pscustomobject]$Extra)
    $Asset = if ($Extra -and $Extra.SourceAsset) { 'download of the release asset {0} (sha256 {1}...) and its check are not built yet' -f $Extra.SourceAsset, $Extra.SourceSha256.Substring(0, 12) } else { 'the author has published no release asset yet (source.asset is null)' }
    return ('not built yet: {0}; until then only -ExtrasFilesDir <folder>\<id>\<file> (own build, not checked against a source sum)' -f $Asset)
}

# ---- selection, folders, game ----------------------------------------------------------------------------------------
function Get-TruExtrasMode {
    # list / check / plan / install / verify / remove (engine parameters); '' = no extras run
    if (!$ListExtras -and !$CheckExtras -and !$Extras) { return '' }
    if ($ListExtras) { return 'list' }
    if ($Apply -or $Install) { return 'install' }
    if ($Restore) { return 'remove' }
    if ($Verify) { return 'verify' }
    if ($CheckExtras) { return 'check' }
    return 'plan'
}

function Resolve-TruExtrasDir {
    # -ExtrasDir, else extras\ in the repository the player has (two folders above installer\windows)
    if ($ExtrasDir) { return [IO.Path]::GetFullPath($ExtrasDir) }
    return (Join-Path $RepoRoot 'extras')
}

function Get-TruExtraIds {
    # -Extras "a,b c" -> @('a','b','c'); separated here, not by PowerShell (pwsh -File passes 'a','b' as one text)
    return @(([string]$Extras) -split '[,;\s]+' | Where-Object { $_ } | ForEach-Object { $_.Trim() })
}

function Resolve-TruExtraSelection {
    # the chosen extras: their manifest objects; ids from the record only (manifest gone) as stand-in objects (verify /
    # remove still work); "all" = every recorded extra (verify, remove), every manifest (check) or every manifest that
    # is not a cheat (install, plan: a cheat is installed only when its id is named)
    param([object[]]$Known, [object]$Record, [string]$Mode)
    $Ids = @(Get-TruExtraIds)
    $RecordIds = @(Get-TruExtraRecordIds -Record $Record)
    if (!$Ids.Count -or $Ids -contains 'all') { $Ids = Get-TruExtraAllIds -Known $Known -RecordIds $RecordIds -Mode $Mode }
    $Selected = New-Object System.Collections.Generic.List[object]
    foreach ($Id in ($Ids | Select-Object -Unique)) {
        $Match = @($Known | Where-Object { $_.Id -ceq $Id })
        if ($Match.Count) { $Selected.Add($Match[0]); continue }
        $Unknown = New-TruExtraObject -Id $Id -Path (Join-Path (Resolve-TruExtrasDir) ($Id + '\extra.json')) -Problems @(('no manifest {0}\extra.json' -f $Id))
        if ($RecordIds -ccontains $Id) { $Unknown.Problems = @(); $Unknown.Usable = $true; $Unknown.Name = [string]$Record.extras.$Id.name }
        $Selected.Add($Unknown)
    }
    return $Selected.ToArray()
}

function Get-TruExtraAllIds {
    param([object[]]$Known, [string[]]$RecordIds, [string]$Mode)
    if (@('verify', 'remove') -contains $Mode) { return $RecordIds }
    if ($Mode -eq 'check') { return @($Known | ForEach-Object { $_.Id }) }
    return @($Known | Where-Object { !$_.IsCheat } | ForEach-Object { $_.Id })
}

# ---- the extras record (trudlcport_extras.json in the game folder) ---------------------------------------------------
function Read-TruExtraRecord {
    param([string]$Game)
    $Path = Join-Path $Game (Get-TruExtraRecordName)
    if (!$Game -or !(Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    return ([IO.File]::ReadAllText($Path) | ConvertFrom-Json)
}

function Get-TruExtraRecordIds {
    param([object]$Record)
    if (!$Record -or !$Record.PSObject.Properties['extras'] -or !$Record.extras) { return @() }
    return @($Record.extras.PSObject.Properties | ForEach-Object { $_.Name })
}

function Get-TruExtraRecordEntry {
    param([object]$Record, [string]$Id)
    if (!$Record -or !$Record.PSObject.Properties['extras'] -or !$Record.extras) { return $null }
    $Property = $Record.extras.PSObject.Properties[$Id]
    if (!$Property) { return $null }
    return $Property.Value
}

function ConvertTo-TruExtraRecordTable {
    # the record as ordered tables (to change and write it again)
    param([object]$Record)
    $Table = [ordered]@{ format = 1; converter = $ConverterVersion; updated = ''; extras = [ordered]@{} }
    foreach ($Id in (Get-TruExtraRecordIds -Record $Record)) { $Table.extras[$Id] = $Record.extras.$Id }
    return $Table
}

function Save-TruExtraRecord {
    # the older record is kept as trudlcport_extras.json.before_<time>; an empty record is renamed, not written
    param([string]$Game, [System.Collections.IDictionary]$Table, [string]$Stamp)
    $Path = Join-Path $Game (Get-TruExtraRecordName)
    if (Test-Path -LiteralPath $Path -PathType Leaf) { Rename-Item -LiteralPath $Path -NewName ('{0}.before_{1}' -f (Get-TruExtraRecordName), $Stamp) }
    if (!$Table.extras.Count) {
        Write-TruLog ('    no extra installed any more: no {0} written (the old one is {0}.before_{1})' -f (Get-TruExtraRecordName), $Stamp)
        return
    }
    $Table.updated = $Stamp
    [IO.File]::WriteAllText($Path, ($Table | ConvertTo-Json -Depth 8), (New-Object System.Text.UTF8Encoding($false)))
    Write-TruLog ('    extras record {0}' -f $Path)
}

# ---- rows and events ------------------------------------------------------------------------------------------------
function Set-TruExtraResult {
    # one extra: summary row, window event (dot, state) and state.json; State = a key of the window texts ExtraState.<x>
    param([pscustomobject]$Extra, [ValidateSet('ready', 'missing', 'warning', 'info')][string]$RowState, [string]$State, [string]$Detail)
    $Color = Get-TruExtraColor -State $State
    Add-TruRow -Item ('Extra ' + $Extra.Id) -State $RowState -Detail ('{0} {1}: {2}' -f $Extra.Name, $Extra.VersionShort, $Detail) -Color $Color
    Send-TruUiEvent -Kind 'extra' -Data ([pscustomobject]@{ Id = $Extra.Id; State = $State; Color = $Color; Detail = $Detail })
    if (!$Script:State) { return }
    $Script:State.extras[$Extra.Id] = [ordered]@{ state = $State; detail = $Detail; time = (Get-Date).ToString('s') }
    Save-TruState
}

function Get-TruExtraColor {
    param([string]$State)
    switch ($State) {
        'released' { return 'Green' }
        'installed' { return 'Green' }
        'ok' { return 'Green' }
        'removed' { return 'Gray' }
        'notinstalled' { return 'Gray' }
        'planned' { return 'Gray' }
        'todo' { return 'Yellow' }
        'unchecked' { return 'Yellow' }
    }
    return 'Red'
}

# ---- -ListExtras ----------------------------------------------------------------------------------------------------
function Write-TruExtraList {
    # every manifest of the folder with its fields; with a game folder also "installed" from the record. A broken
    # manifest is "missing" for -ListExtras; for the other modes a warning (it stops only itself, when chosen)
    param([object]$Read, [object]$Record, [string]$Mode)
    Write-TruLog ('extras folder {0}: {1} manifest(s)' -f $Read.Folder, $Read.Extras.Count)
    foreach ($Extra in $Read.Extras) { Write-TruExtraBlock -Extra $Extra -Record $Record }
    $Broken = @($Read.Extras | Where-Object { !$_.Usable }).Count
    $BrokenState = if ($Mode -eq 'list') { 'missing' } else { 'warning' }
    $State = if ($Read.Problems.Count) { 'missing' } elseif ($Broken) { $BrokenState } elseif (!$Read.Extras.Count) { 'warning' } else { 'ready' }
    $Detail = if ($Read.Problems.Count) { $Read.Problems -join '; ' } else { '{0} manifest(s) in {1}, {2} not usable' -f $Read.Extras.Count, $Read.Folder, $Broken }
    Add-TruRow 'Extras' $State $Detail
}

function Write-TruExtraBlock {
    param([pscustomobject]$Extra, [object]$Record)
    $Installed = Get-TruExtraRecordEntry -Record $Record -Id $Extra.Id
    $InstalledText = if ($Installed) { ', installed {0} ({1})' -f $Installed.installed, $Installed.version } else { '' }
    $SitesText = if ($Extra.SitesInline) { '{0} sites ({1} write)' -f $Extra.Sites.Count, $Extra.WriteSiteCount } else { 'sites from source.sites_path {0}' -f $Extra.SourceSitesPath }
    $CheatText = if ($Extra.IsCheat) { ' [CHEAT]' } else { '' }
    Write-TruLog ('  {0,-12} {1} {2} ({3}){4}, default {5}, {6}, files {7}{8}' -f $Extra.Id, $Extra.Name, $Extra.VersionShort, $Extra.Category, $CheatText, $Extra.DefaultText, $SitesText, ($Extra.Files -join ', '), $InstalledText)
    if ($Extra.Version -ne $Extra.VersionShort) { Write-TruLog ('               version: {0}' -f $Extra.Version) }
    Write-TruLog ('               by: {0}; license: {1}' -f $(if ($Extra.Authors.Count) { (@($Extra.Authors | ForEach-Object { '{0} ({1})' -f $_.Name, $_.Role }) -join ', ') } else { '-' }), $(if ($Extra.License) { $Extra.License } else { '-' }))
    if ($Extra.SourceRepo) { Write-TruLog ('               source: {0}' -f $Extra.SourceText) }
    foreach ($Tested in $Extra.Tested) { Write-TruLog ('               tested: {0}' -f $Tested.Text) }
    if ($Extra.Unknown.Count) { Write-TruLog ('               info: unknown field(s) {0} (read, not used)' -f ($Extra.Unknown -join ', ')) }
    foreach ($Problem in $Extra.Problems) { Write-TruLog ('               PROBLEM: {0}' -f $Problem) -Color Red }
    Send-TruUiEvent -Kind 'extra' -Data ([pscustomobject]@{ Id = $Extra.Id; State = $(if (!$Extra.Usable) { 'broken' } elseif ($Installed) { 'installed' } else { 'notinstalled' }); Color = $(if (!$Extra.Usable) { 'Red' } elseif ($Installed) { 'Green' } else { 'Gray' }); Detail = ($Extra.Problems -join '; ') })
}

# ---- -CheckExtras (tools/extras_check.py) ----------------------------------------------------------------------------
function Resolve-TruExtrasTool {
    # tools/extras_check.py and docs/data/exe_patches.json of the same repository as the extras folder (extras\ and
    # tools\ are siblings upstream)
    param([string]$Folder)
    $Root = Split-Path -Parent $Folder
    $Catalog = Join-Path $Root 'docs\data\exe_patches.json'
    return [pscustomobject]@{ Tool = (Join-Path $Root 'tools\extras_check.py'); Catalog = $(if (Test-Path -LiteralPath $Catalog -PathType Leaf) { $Catalog } else { '' }) }
}

function Get-TruExtrasPython {
    # the Python the tool checks found (work folder venv, PATH, registry, ...); the gate needs only the standard library
    if ($Script:PythonPick) { return $Script:PythonPick.Path }
    $Pick = Select-TruPython -Candidates @(Get-TruPythonCandidates -ParamPath $PythonPath) -Requirements ''
    if (!$Pick -or [version]$Pick.Report.python -lt $MinPythonVersion) { return '' }
    $Script:PythonPick = $Pick
    return $Pick.Path
}

function Invoke-TruExtrasCheck {
    <#
    Runs tools/extras_check.py on the installed tru.exe for the chosen extras (their manifests copied into a folder of
    their own below the work folder, so that a broken manifest of another extra does not stop the tool and a clash is
    counted only between the chosen ones). Returns a table id -> Released ($true / $false / $null = not checked), Why,
    Lines (the tool's lines of that extra), ExeMd5.
    #>
    param([object[]]$Chosen, [string]$Folder, [string]$Game)
    $Results = @{}
    $Usable = @($Chosen | Where-Object { $_.Usable -and (Test-Path -LiteralPath $_.Path -PathType Leaf) })
    foreach ($Extra in $Chosen) { $Results[$Extra.Id] = [pscustomobject]@{ Released = $null; Why = 'not checked'; Lines = @(); ExeMd5 = '' } }
    if (!$Usable.Count) { return $Results }
    $Why = Get-TruExtrasCheckBlocker -Folder $Folder -Game $Game
    if ($Why) {
        foreach ($Extra in $Usable) { $Results[$Extra.Id].Why = $Why }
        return $Results
    }
    $Run = Invoke-TruExtrasTool -Usable $Usable -Folder $Folder -Game $Game
    if (!$Run.Report) {
        foreach ($Extra in $Usable) { $Results[$Extra.Id].Why = $Run.Why }
        return $Results
    }
    foreach ($Extra in $Usable) { $Results[$Extra.Id] = Get-TruExtraVerdict -Extra $Extra -Run $Run }
    return $Results
}

function Get-TruExtrasCheckBlocker {
    # why the gate cannot run at all ('' = it can)
    param([string]$Folder, [string]$Game)
    $Tool = Resolve-TruExtrasTool -Folder $Folder
    if (!(Test-Path -LiteralPath $Tool.Tool -PathType Leaf)) { return ('the gate tools/extras_check.py is missing next to the extras folder ({0}); it comes with the repository state that has the extras' -f $Tool.Tool) }
    if (!$Game -or !(Test-Path -LiteralPath (Join-Path $Game 'tru.exe') -PathType Leaf)) { return 'no tru.exe in the game folder to check against' }
    if (!(Get-TruExtrasPython)) { return ('no Python {0} or newer found (the gate is a Python tool); give it with -PythonPath' -f $MinPythonVersion) }
    return ''
}

function Invoke-TruExtrasTool {
    param([object[]]$Usable, [string]$Folder, [string]$Game)
    $Tool = Resolve-TruExtrasTool -Folder $Folder
    $Stamp = Get-Date -Format 'yyyyMMdd_HHmmss_fff'
    $CheckDir = Join-Path $Script:WorkDir ('extras\check_' + $Stamp)
    foreach ($Extra in $Usable) {
        # work folder only, read-only gate: runs also with -WhatIf
        New-Item -ItemType Directory -Force -Path (Join-Path $CheckDir ('extras\' + $Extra.Id)) -WhatIf:$false | Out-Null
        Copy-Item -LiteralPath $Extra.Path -Destination (Join-Path $CheckDir ('extras\' + $Extra.Id + '\extra.json')) -WhatIf:$false
    }
    $JsonPath = Join-Path $CheckDir 'extras_check.json'
    $Arguments = @('-I', '-X', 'utf8', $Tool.Tool, (Join-Path $Game 'tru.exe'), '--extras', (Join-Path $CheckDir 'extras'), '--json', $JsonPath)
    if ($Tool.Catalog) { $Arguments += @('--catalog', $Tool.Catalog) }
    $Arguments += @(Get-TruExtrasCacheArguments -Tool $Tool.Tool)
    Write-TruLog ('  gate: {0} {1}' -f (Get-TruExtrasPython), (ConvertTo-TruArgumentLine $Arguments)) -Level VERBOSE
    $Process = Invoke-TruProcess -FilePath (Get-TruExtrasPython) -ArgumentList $Arguments -TimeoutSeconds ($WatchdogSeconds * 4)
    foreach ($OutLine in $Process.Output) { Write-TruLog ('  | ' + $OutLine) }
    $Report = $null
    if (Test-Path -LiteralPath $JsonPath -PathType Leaf) { $Report = [IO.File]::ReadAllText($JsonPath) | ConvertFrom-Json }
    $Why = if ($Report) { '' } else { 'tools/extras_check.py gave no result (exit {0}): {1}' -f $Process.ExitCode, $Process.Why }
    return [pscustomobject]@{ Report = $Report; Output = @($Process.Output); ExitCode = $Process.ExitCode; Why = $Why; Catalog = $Tool.Catalog }
}

function Get-TruExtrasCacheArguments {
    # site lists named by source.sites_path (a266bfc3): the gate reads them from a cache - the work folder's
    # extras\cache, not the player's repository; -FetchExtraSites adds --fetch (download from raw.githubusercontent.com
    # at the pinned commit). Test mode: never --fetch (no network in tests, only a prepared cache). An older gate
    # without --cache gets neither.
    param([string]$Tool)
    if (!(Select-String -LiteralPath $Tool -Pattern "'--cache'" -SimpleMatch -Quiet)) { return @() }
    $Arguments = @('--cache', (Join-Path $Script:WorkDir 'extras\cache'))
    if (!$FetchExtraSites) { return $Arguments }
    if (Test-TruMockActive) {
        Write-TruLog 'TEST MOCK: -FetchExtraSites refused (no network in tests) - only the cache of the work folder is read' -Level WARN
        return $Arguments
    }
    return ($Arguments + '--fetch')
}

function Get-TruExtraVerdict {
    # released = every site "match", no "overlap", no "clash" with another chosen extra; else the tool's lines
    param([pscustomobject]$Extra, [pscustomobject]$Run)
    $Entries = @($Run.Report.extras)
    $Position = -1
    for ($Index = 0; $Index -lt $Entries.Count; $Index++) { if ($Entries[$Index].id -ceq $Extra.Id) { $Position = $Index } }
    $Md5 = [string]$Run.Report.exe_md5
    if ($Position -lt 0) { return [pscustomobject]@{ Released = $null; Why = 'not in the result of tools/extras_check.py'; Lines = @(); ExeMd5 = $Md5 } }
    $Entry = $Entries[$Position]
    # a266bfc3: a site list of source.sites_path that is neither cached nor fetched = the extra fails as "unresolved"
    if ($Entry.PSObject.Properties['unresolved'] -and $Entry.unresolved) { return [pscustomobject]@{ Released = $false; Why = ('{0} (the gate reads it from {1}; -FetchExtraSites downloads it at the pinned commit)' -f $Entry.unresolved, (Join-Path $Script:WorkDir 'extras\cache')); Lines = @([string]$Entry.unresolved); ExeMd5 = $Md5 } }
    $SiteLines = @(Get-TruExtraToolLines -Output $Run.Output -Position $Position)
    $Bad = New-Object System.Collections.Generic.List[string]
    $Near = 0
    $Sites = @($Entry.sites)
    for ($SiteIndex = 0; $SiteIndex -lt $Sites.Count; $SiteIndex++) {
        $Site = $Sites[$SiteIndex]
        # Where-Object: an empty JSON list may come back as $null, and @($null) counts 1
        if (@($Site.near | Where-Object { $_ }).Count) { $Near++ }
        if ($Site.state -eq 'match' -and !@($Site.overlap | Where-Object { $_ }).Count) { continue }
        $Line = if ($SiteIndex -lt $SiteLines.Count) { $SiteLines[$SiteIndex].Trim() } else { '{0} {1}' -f $Site.va, $Site.state }
        $Bad.Add($Line)
    }
    foreach ($Clash in @($Run.Report.clashes | Where-Object { $_ -and ($_.a -ceq $Extra.Id -or $_.b -ceq $Extra.Id) })) { $Bad.Add(('clash: {0} {1} [{2}] <-> {3} {4} [{5}]' -f $Clash.a, $Clash.a_va, $Clash.a_when, $Clash.b, $Clash.b_va, $Clash.b_when)) }
    $NearText = if ($Near) { '; info: {0} site(s) "near" a patched core site' -f $Near } else { '' }
    $CatalogText = if ($Run.Catalog) { '' } else { '; info: no docs\data\exe_patches.json next to the tool, overlap / near not checked' }
    if ($Bad.Count) { return [pscustomobject]@{ Released = $false; Why = ('{0} of {1} site(s) not free: {2}' -f $Bad.Count, $Sites.Count, ($Bad -join ' | ')); Lines = $Bad.ToArray(); ExeMd5 = $Md5 } }
    return [pscustomobject]@{ Released = $true; Why = ('all {0} sites match on tru.exe {1}, no overlap, no clash{2}{3}' -f $Sites.Count, $Md5, $NearText, $CatalogText); Lines = @(); ExeMd5 = $Md5 }
}

function Get-TruExtraToolLines {
    # the site lines the tool printed for its Position-th extra (header "<name> <version> (<category>): OK|NOT OK")
    param([string[]]$Output, [int]$Position)
    $Block = -1
    $Lines = New-Object System.Collections.Generic.List[string]
    foreach ($OutLine in $Output) {
        # header "<name> <version> (<category>[, by <authors>]): OK|NOT OK" (a266bfc3 adds the authors)
        if ($OutLine -match '^\S.*\((parity|qol|cheat|enhancement)(, by [^)]*)?\): (OK|NOT OK)$') { $Block++; continue }
        if ($OutLine -match '^clashes between extras') { $Block = -2 }
        if ($Block -eq $Position -and $OutLine -match '^\s+0[xX]?[0-9a-fA-F]+\s') { $Lines.Add($OutLine) }
    }
    return $Lines.ToArray()
}

# ---- install, verify, remove ----------------------------------------------------------------------------------------
function Get-TruExtraPayload {
    # the files to copy: from -ExtrasFilesDir <folder>\<id>\<file> (local build); everything else is not built yet
    param([pscustomobject]$Extra)
    if (!$Extra.Files.Count) { return [pscustomobject]@{ Files = @(); Why = 'the manifest lists no files' } }
    if (!$ExtrasFilesDir) { return [pscustomobject]@{ Files = @(); Why = (Get-TruExtraPayloadTodo -Extra $Extra) } }
    $Files = New-Object System.Collections.Generic.List[object]
    foreach ($Name in $Extra.Files) {
        $From = Join-Path ([IO.Path]::GetFullPath($ExtrasFilesDir)) ($Extra.Id + '\' + $Name)
        if (!(Test-Path -LiteralPath $From -PathType Leaf)) { return [pscustomobject]@{ Files = @(); Why = ('{0} not found ({1})' -f $Name, (Get-TruExtraPayloadTodo -Extra $Extra)) } }
        $Files.Add([pscustomobject]@{ Name = $Name; From = $From })
    }
    return [pscustomobject]@{ Files = $Files.ToArray(); Why = '' }
}

function Get-TruCoreFileNames {
    # names an extra may never write: the exe and its backups, the ASI loader, the records, every file of the core record
    param([string]$Game)
    $Names = @('tru.exe', 'binkw32.dll', (Get-TruInstallRecordName), (Get-TruExtraRecordName)) + $ExeFileNames
    $Core = Read-TruInstallRecord -Game $Game
    if ($Core) { $Names += @(Get-TruRecordPairs $Core.extra | ForEach-Object { $_.Name }) }
    return @($Names | ForEach-Object { $_.ToLowerInvariant() })
}

function Get-TruExtraRefusal {
    # why this extra may not be installed ('' = it may)
    param([pscustomobject]$Extra, [string]$Game, [object]$Record, [object]$Check, [object]$Payload)
    if (!$Extra.Usable) { return ('manifest not usable: ' + ($Extra.Problems -join '; ')) }
    $Entry = Get-TruExtraRecordEntry -Record $Record -Id $Extra.Id
    if ($Entry) { return ('already installed ({0}, {1}); to install it again remove it first: -Extras {2} -Restore' -f $Entry.installed, $Entry.version, $Extra.Id) }
    # TODO: registry values of an extra (key, name, type, value; record the old value, put it back on removal) - not
    # built yet: no manifest uses them so far
    if ($Extra.Registry.Count) { return 'not built yet: the extra sets registry values (record the old value, put it back on removal)' }
    $CoreNames = @(Get-TruCoreFileNames -Game $Game)
    foreach ($Name in $Extra.Files) {
        if ($CoreNames -contains $Name.ToLowerInvariant() -or $Name -like 'tru.exe*') { return ('{0} is a core file: an extra never changes a core file (#113)' -f $Name) }
        $Owner = Get-TruExtraFileOwner -Record $Record -Name $Name -Except $Extra.Id
        if ($Owner) { return ('{0} belongs to the installed extra {1}' -f $Name, $Owner) }
    }
    if ($Check.Released -ne $true) { return ('the gate did not release it: {0}' -f $Check.Why) }
    if ($Payload.Why) { return $Payload.Why }
    return ''
}

function Get-TruExtraFileOwner {
    param([object]$Record, [string]$Name, [string]$Except)
    foreach ($Id in (Get-TruExtraRecordIds -Record $Record)) {
        if ($Id -ceq $Except) { continue }
        $Owned = @(Get-TruRecordPairs $Record.extras.$Id.files | ForEach-Object { $_.Name.ToLowerInvariant() })
        if ($Owned -contains $Name.ToLowerInvariant()) { return $Id }
    }
    return ''
}

function Install-TruExtras {
    <#
    Installs the chosen extras that passed: one question for all, then per extra every file next to tru.exe; a file
    already there is kept as <file>.before_trudlcport_<time>. tru.exe is hashed before and after (an extra never
    changes it). Record: trudlcport_extras.json. Returns the number of installed extras.
    #>
    param([object[]]$Ready, [string]$Game, [object]$Record)
    if (!$Ready.Count) { return 0 }
    $Refusal = Get-TruInstallRefusal -Game $Game
    if ($Refusal) {
        foreach ($Item in $Ready) { Set-TruExtraResult -Extra $Item.Extra -RowState 'missing' -State 'refused' -Detail $Refusal }
        return 0
    }
    $Question = 'Install the extra(s) {0} into the game folder {1} ({2})? A file already there is kept with a time suffix; -Extras <id> -Restore removes an extra again.' -f (@($Ready | ForEach-Object { $_.Extra.Id }) -join ', '), $Game, (@($Ready | ForEach-Object { $_.Payload.Files | ForEach-Object { $_.Name } }) -join ', ')
    if (!(Confirm-TruChoice -Question $Question -DefaultYes $false -AllowAutoYes $true -MockKey 'extras')) {
        foreach ($Item in $Ready) { Set-TruExtraResult -Extra $Item.Extra -RowState 'missing' -State 'refused' -Detail 'not confirmed: the game folder was not changed' }
        return 0
    }
    if (!(Confirm-TruShouldProcess -Target $Game -Action ('install the extra(s) ' + (@($Ready | ForEach-Object { $_.Extra.Id }) -join ', ')))) {
        foreach ($Item in $Ready) { Set-TruExtraResult -Extra $Item.Extra -RowState 'info' -State 'planned' -Detail '-WhatIf: would be installed, the game folder was not changed' }
        return 0
    }
    $Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $Table = ConvertTo-TruExtraRecordTable -Record $Record
    $ExeBefore = Get-TruFileHash -Path (Join-Path $Game 'tru.exe') -Algorithm MD5
    foreach ($Item in $Ready) { $Table.extras[$Item.Extra.Id] = Install-TruExtraFiles -Item $Item -Game $Game -Stamp $Stamp -ExeMd5 $ExeBefore }
    Save-TruExtraRecord -Game $Game -Table $Table -Stamp $Stamp
    $ExeAfter = Get-TruFileHash -Path (Join-Path $Game 'tru.exe') -Algorithm MD5
    foreach ($Item in $Ready) { Complete-TruExtraInstall -Item $Item -Game $Game -Entry $Table.extras[$Item.Extra.Id] -ExeChanged ($ExeAfter -ne $ExeBefore) }
    return $Ready.Count
}

function Install-TruExtraFiles {
    # the files of one extra; returns its record entry
    param([pscustomobject]$Item, [string]$Game, [string]$Stamp, [string]$ExeMd5)
    $Extra = $Item.Extra
    $Files = [ordered]@{}
    $Replaced = [ordered]@{}
    foreach ($File in $Item.Payload.Files) {
        $Target = Join-Path $Game $File.Name
        if (Test-Path -LiteralPath $Target -PathType Leaf) {
            $Backup = '{0}.before_trudlcport_{1}' -f $File.Name, $Stamp
            Copy-Item -LiteralPath $Target -Destination (Join-Path $Game $Backup)
            $Replaced[$File.Name] = $Backup
            Write-TruLog ('    {0} already there: kept as {1}' -f $File.Name, $Backup)
        }
        Copy-Item -LiteralPath $File.From -Destination $Target -Force
        $Files[$File.Name] = Get-TruFileHash -Path $Target -Algorithm MD5
        Write-TruLog ('    {0} written (md5 {1}) for the extra {2}' -f $File.Name, $Files[$File.Name], $Extra.Id)
    }
    $Script:Changes.Add(('game folder: extra {0} installed ({1})' -f $Extra.Id, (@($Files.Keys) -join ', ')))
    return [ordered]@{
        name = $Extra.Name; version = $Extra.Version; category = $Extra.Category; installed = $Stamp
        manifest = $Extra.Path; source = ('local folder ' + (Split-Path -Parent $Item.Payload.Files[0].From) + ' (not checked against a source SHA-256: not built yet)')
        files = $Files; replaced = $Replaced; registry = @(); core_exe_md5 = $ExeMd5; gate = $Item.Check.Why
    }
}

function Complete-TruExtraInstall {
    # the check after writing: every file of the extra against its md5, tru.exe unchanged
    param([pscustomobject]$Item, [string]$Game, [System.Collections.IDictionary]$Entry, [bool]$ExeChanged)
    $Problems = @(Get-TruExtraFileProblems -Game $Game -Entry ([pscustomobject]$Entry))
    if ($ExeChanged) { $Problems += 'tru.exe changed during the install (an extra must never change it)' }
    if ($Problems.Count) {
        Set-TruExtraResult -Extra $Item.Extra -RowState 'missing' -State 'changed' -Detail ('installed, but the check after writing found: ' + ($Problems -join '; '))
        return
    }
    Set-TruExtraResult -Extra $Item.Extra -RowState 'ready' -State 'installed' -Detail ('installed {0} ({1}); tru.exe unchanged ({2}); -Extras {3} -Restore removes it' -f (@($Entry.files.Keys) -join ', '), $Entry.installed, $Entry.core_exe_md5, $Item.Extra.Id)
}

function Get-TruExtraFileProblems {
    # the files of a record entry against their md5
    param([string]$Game, [object]$Entry)
    $Problems = New-Object System.Collections.Generic.List[string]
    foreach ($Pair in (Get-TruRecordPairs $Entry.files)) { Add-TruInstallProblem -Problems $Problems -Path (Join-Path $Game $Pair.Name) -Md5 $Pair.Value -Label $Pair.Name }
    return $Problems.ToArray()
}

function Test-TruExtrasInstalled {
    # -Extras <ids> -Verify: the files of each chosen extra against the record
    param([object[]]$Chosen, [string]$Game, [object]$Record)
    foreach ($Extra in $Chosen) {
        $Entry = Get-TruExtraRecordEntry -Record $Record -Id $Extra.Id
        if (!$Entry) {
            Set-TruExtraResult -Extra $Extra -RowState 'missing' -State 'notinstalled' -Detail ('not installed by the converter (no entry in {0})' -f (Get-TruExtraRecordName))
            continue
        }
        $Problems = @(Get-TruExtraFileProblems -Game $Game -Entry $Entry)
        $Count = @(Get-TruRecordPairs $Entry.files).Count
        if ($Problems.Count) {
            Set-TruExtraResult -Extra $Extra -RowState 'missing' -State 'changed' -Detail ('{0} of {1} file(s): {2}' -f $Problems.Count, $Count, ($Problems -join '; '))
            continue
        }
        Set-TruExtraResult -Extra $Extra -RowState 'ready' -State 'ok' -Detail ('{0} file(s) OK (installed {1})' -f $Count, $Entry.installed)
    }
}

function Remove-TruExtras {
    <#
    -Extras <ids> -Restore: takes the chosen extras out again, after one question. Their files get the suffix
    .removed_<time>, a file they replaced comes back from its backup, the record entry goes; nothing is deleted. Then
    tru.exe is compared with the md5 recorded at the install, and the core record (if any) is verified: removing an
    extra restores the core (#113).
    #>
    param([object[]]$Chosen, [string]$Game, [object]$Record)
    $Installed = @($Chosen | Where-Object { Get-TruExtraRecordEntry -Record $Record -Id $_.Id })
    foreach ($Extra in @($Chosen | Where-Object { $Installed -notcontains $_ })) { Set-TruExtraResult -Extra $Extra -RowState 'info' -State 'notinstalled' -Detail 'not installed by the converter: nothing to remove' }
    if (!$Installed.Count) { return }
    $Refusal = Get-TruInstallRefusal -Game $Game
    if ($Refusal) {
        foreach ($Extra in $Installed) { Set-TruExtraResult -Extra $Extra -RowState 'missing' -State 'refused' -Detail $Refusal }
        return
    }
    if (!(Confirm-TruChoice -Question ('Remove the extra(s) {0} from the game folder {1}? Their files get a time suffix, replaced files come back.' -f (@($Installed | ForEach-Object { $_.Id }) -join ', '), $Game) -DefaultYes $false -AllowAutoYes $true -MockKey 'extras-remove')) {
        foreach ($Extra in $Installed) { Set-TruExtraResult -Extra $Extra -RowState 'missing' -State 'refused' -Detail 'not confirmed: nothing was changed' }
        return
    }
    if (!(Confirm-TruShouldProcess -Target $Game -Action ('remove the extra(s) ' + (@($Installed | ForEach-Object { $_.Id }) -join ', ')))) {
        foreach ($Extra in $Installed) { Set-TruExtraResult -Extra $Extra -RowState 'info' -State 'installed' -Detail '-WhatIf: would be removed, nothing was changed' }
        return
    }
    $Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $Table = ConvertTo-TruExtraRecordTable -Record $Record
    $Entries = @{}
    foreach ($Extra in $Installed) {
        $Entries[$Extra.Id] = Get-TruExtraRecordEntry -Record $Record -Id $Extra.Id
        Remove-TruExtraFiles -Game $Game -Entry $Entries[$Extra.Id] -Stamp $Stamp
        $Table.extras.Remove($Extra.Id)
    }
    Save-TruExtraRecord -Game $Game -Table $Table -Stamp $Stamp
    $ExeNow = Get-TruFileHash -Path (Join-Path $Game 'tru.exe') -Algorithm MD5
    foreach ($Extra in $Installed) { Complete-TruExtraRemoval -Extra $Extra -Entry $Entries[$Extra.Id] -ExeNow $ExeNow -Stamp $Stamp }
    Add-TruCoreAfterRemovalRow -Game $Game
}

function Remove-TruExtraFiles {
    param([string]$Game, [object]$Entry, [string]$Stamp)
    $Replaced = @{}
    foreach ($Pair in (Get-TruRecordPairs $Entry.replaced)) { $Replaced[$Pair.Name] = $Pair.Value }
    foreach ($Pair in (Get-TruRecordPairs $Entry.files)) {
        $Path = Join-Path $Game $Pair.Name
        if (Test-Path -LiteralPath $Path -PathType Leaf) {
            Rename-Item -LiteralPath $Path -NewName ('{0}.removed_{1}' -f $Pair.Name, $Stamp)
            Write-TruLog ('    {0} renamed to {0}.removed_{1}' -f $Pair.Name, $Stamp)
        }
        if (!$Replaced.ContainsKey($Pair.Name)) { continue }
        $Backup = Join-Path $Game $Replaced[$Pair.Name]
        if (!(Test-Path -LiteralPath $Backup -PathType Leaf)) {
            Write-TruLog ('    backup {0} not found: {1} not put back' -f $Replaced[$Pair.Name], $Pair.Name) -Level WARN
            continue
        }
        Rename-Item -LiteralPath $Backup -NewName $Pair.Name
        Write-TruLog ('    {0} put back from {1}' -f $Pair.Name, $Replaced[$Pair.Name])
    }
    $Script:Changes.Add(('game folder: extra removed ({0}); its files carry the suffix .removed_{1}' -f (@(Get-TruRecordPairs $Entry.files | ForEach-Object { $_.Name }) -join ', '), $Stamp))
}

function Complete-TruExtraRemoval {
    param([pscustomobject]$Extra, [object]$Entry, [string]$ExeNow, [string]$Stamp)
    if ($Entry.core_exe_md5 -and $Entry.core_exe_md5 -ne $ExeNow) {
        Set-TruExtraResult -Extra $Extra -RowState 'warning' -State 'removed' -Detail ('removed (suffix .removed_{0}); tru.exe is {1}, at the install it was {2} - changed by something else (a core install or restore?)' -f $Stamp, $ExeNow, $Entry.core_exe_md5)
        return
    }
    Set-TruExtraResult -Extra $Extra -RowState 'ready' -State 'removed' -Detail ('removed (suffix .removed_{0}, replaced files back); tru.exe unchanged ({1})' -f $Stamp, $ExeNow)
}

function Add-TruCoreAfterRemovalRow {
    # the core after the removal: its record verified when there is one
    param([string]$Game)
    if (!(Read-TruInstallRecord -Game $Game)) {
        Add-TruRow 'Core after removal' 'info' ('no core install record ({0}) in the game folder: the core files were never written by the converter' -f (Get-TruInstallRecordName))
        return
    }
    $Outcome = Test-TruInstalledFiles -GameFolder $Game
    Add-TruRow 'Core after removal' $(if ($Outcome.ExitCode -eq 0) { 'ready' } else { 'missing' }) $Outcome.Why
}

# ---- the extras run (engine step 7) ---------------------------------------------------------------------------------
function Invoke-TruExtrasMode {
    # -ListExtras / -CheckExtras / -Extras <ids> [-Install | -Verify | -Restore]; returns the exit code
    $Mode = Get-TruExtrasMode
    $Read = Read-TruExtras -Folder (Resolve-TruExtrasDir)
    $Game = Select-TruExtrasGame -Mode $Mode
    $Record = if ($Game) { Read-TruExtraRecord -Game $Game } else { $null }
    Show-TruStep -Number 7 -Title ('Extras ({0})' -f $Mode)
    Write-TruExtraList -Read $Read -Record $Record -Mode $Mode
    if ($Mode -eq 'list' -or ($Read.Problems.Count -and @('install', 'check', 'plan') -contains $Mode)) { return (Complete-TruRecordMode) }
    if (!$Game) { return (Complete-TruRecordMode) }
    $Chosen = @(Resolve-TruExtraSelection -Known $Read.Extras -Record $Record -Mode $Mode)
    Write-TruLog ('chosen: {0}' -f $(if ($Chosen.Count) { (@($Chosen | ForEach-Object { $_.Id }) -join ', ') } else { '(none)' }))
    switch ($Mode) {
        'verify' { Test-TruExtrasInstalled -Chosen $Chosen -Game $Game -Record $Record }
        'remove' { Remove-TruExtras -Chosen $Chosen -Game $Game -Record $Record }
        default { Invoke-TruExtrasGate -Chosen $Chosen -Game $Game -Record $Record -Mode $Mode -Folder $Read.Folder }
    }
    return (Complete-TruRecordMode)
}

function Select-TruExtrasGame {
    # -ListExtras needs no game (with -GameDir it shows what is installed); every other extras mode needs one
    param([string]$Mode)
    if ($Mode -eq 'list' -and !$GameDir) { return '' }
    Show-TruStep -Number 3 -Title 'Game'
    $Game = Select-TruGame
    if (!$Game.Path) {
        Add-TruRow 'Game' 'missing' $Game.Why
        Set-TruStepState -Step 'game' -Status 'failed' -Result $Game.Why
        return ''
    }
    $Md5 = Get-TruFileHash -Path (Join-Path $Game.Path 'tru.exe') -Algorithm MD5
    Add-TruRow 'Game' 'ready' ('{0} ({1}), tru.exe md5 {2}' -f $Game.Path, $Game.Source, $Md5)
    Set-TruStepState -Step 'game' -Status 'done' -Result $Game.Path
    Set-TruGameState -Path $Game.Path
    return $Game.Path
}

function Invoke-TruExtrasGate {
    # check / plan / install: the gate for the chosen extras, then the install of the ones that may go in
    param([object[]]$Chosen, [string]$Game, [object]$Record, [string]$Mode, [string]$Folder)
    $Installed = @(Get-TruExtraRecordIds -Record $Record)
    $GateSet = @($Chosen) + @($Installed | Where-Object { @($Chosen | ForEach-Object { $_.Id }) -cnotcontains $_ } | ForEach-Object { Get-TruKnownExtra -Id $_ -Folder $Folder } | Where-Object { $_ })
    $Checks = Invoke-TruExtrasCheck -Chosen $GateSet -Folder $Folder -Game $Game
    $Ready = New-Object System.Collections.Generic.List[object]
    foreach ($Extra in $Chosen) {
        $Check = $Checks[$Extra.Id]
        $Payload = Get-TruExtraPayload -Extra $Extra
        if ($Mode -eq 'check') {
            Set-TruExtraCheckRow -Extra $Extra -Check $Check
            continue
        }
        $Why = Get-TruExtraRefusal -Extra $Extra -Game $Game -Record $Record -Check $Check -Payload $Payload
        if ($Why) {
            $State = Get-TruExtraRefusalState -Why $Why -Check $Check
            $RowState = switch ($State) { 'todo' { 'warning' } 'installed' { 'info' } default { 'missing' } }
            Set-TruExtraResult -Extra $Extra -RowState $RowState -State $State -Detail $Why
            continue
        }
        if ($Mode -eq 'plan') {
            Set-TruExtraResult -Extra $Extra -RowState 'ready' -State 'planned' -Detail ('would install {0} from {1}; gate: {2} (-Install installs it)' -f ($Extra.Files -join ', '), (Split-Path -Parent $Payload.Files[0].From), $Check.Why)
            continue
        }
        $Ready.Add([pscustomobject]@{ Extra = $Extra; Check = $Check; Payload = $Payload })
    }
    [void](Install-TruExtras -Ready $Ready.ToArray() -Game $Game -Record $Record)
}

function Get-TruExtraRefusalState {
    # the window state of a refusal: installed already / not built yet / the gate said no / anything else
    param([string]$Why, [object]$Check)
    if ($Why -like 'already installed*') { return 'installed' }
    if ($Why -like '*not built yet*') { return 'todo' }
    if ($Why -like 'manifest not usable*') { return 'broken' }
    if ($Check.Released -eq $false) { return 'blocked' }
    return 'refused'
}

function Get-TruKnownExtra {
    # an installed extra that is not chosen still takes part in the clash check (its manifest, if there is one)
    param([string]$Id, [string]$Folder)
    $Path = Join-Path $Folder ($Id + '\extra.json')
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    return (Read-TruExtraManifest -Path $Path)
}

function Set-TruExtraCheckRow {
    # -CheckExtras: released (green) / blocked (red, with the tool's lines) / not checked (yellow)
    param([pscustomobject]$Extra, [object]$Check)
    if (!$Extra.Usable) {
        Set-TruExtraResult -Extra $Extra -RowState 'missing' -State 'broken' -Detail ('manifest not usable: ' + ($Extra.Problems -join '; '))
        return
    }
    if ($Check.Released -eq $true) {
        Set-TruExtraResult -Extra $Extra -RowState 'ready' -State 'released' -Detail ('released: ' + $Check.Why)
        return
    }
    if ($Check.Released -eq $false) {
        Set-TruExtraResult -Extra $Extra -RowState 'missing' -State 'blocked' -Detail ('not released: ' + $Check.Why)
        return
    }
    Set-TruExtraResult -Extra $Extra -RowState 'warning' -State 'unchecked' -Detail ('not checked: ' + $Check.Why)
}
