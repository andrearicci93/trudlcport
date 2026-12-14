<#
.SYNOPSIS
    trudlcport converter: the chain of build steps (read, check, run, install, verify, restore).

.DESCRIPTION
    Loaded with a dot by Invoke-TruConverter.ps1 (the engine) and by the window Show-TruConverter.ps1. The file only
    defines functions: no variables, nothing runs when it is loaded.

    The steps are data, not code: converter\steps.psd1 lists them in their order (see docs/CONVERTER_STEPS.md "How
    to add your own step"). Reading and checking a step file (Read-TruChainFile and what it calls) needs nothing else;
    the window uses it for its step list. Running the chain (Invoke-TruChain and below) uses functions of the engine:
    Write-TruLog, Get-TruFileHash, Invoke-TruStreamProcess, Save-TruState, Send-TruUiEvent, Confirm-TruChoice,
    Get-TruMockValue, Get-TruFileStamp.

    Rules of the machine:
      - steps run in file order; DependsOn may only name earlier steps;
      - a step is "done" only when every command gave an allowed exit code, every output was written in this run and
        every md5 and gate check passed; the result goes into state.json at once;
      - a later run skips a done step when its definition, its inputs (paths, sizes, times) and its outputs (sizes,
        times) are unchanged and no step it depends on ran again; everything else runs again;
      - a step with Todo is a placeholder: it never runs and says "not built yet (<Todo>)";
      - the game folder is written only by the builtin Install, at the end, after a confirmation; every replaced file
        is kept with a time suffix; Restore puts the old state back, VerifyInstall compares the installed files with
        the install record (same record file and names as scripts/install_dlc.py, so either tool can verify / undo).
#>

# ---- schema of a step file ------------------------------------------------------------------------------------------
function Get-TruChainSchema {
    # the fields a step file may use; any other field is a problem (protects against typing errors)
    return @{
        FileKeys     = @('Name', 'Version', 'Steps')
        StepKeys     = @('Id', 'Title', 'Phase', 'Optional', 'DependsOn', 'When', 'Run', 'Check', 'Outputs', 'Provides', 'Deliver', 'TimeoutSeconds', 'Todo', 'Note')
        CommandKeys  = @('Python', 'Tool', 'Builtin', 'Arguments')
        CheckKeys    = @('ExitCodes', 'Md5', 'Gate')
        WhenKeys     = @('ExeSourceKind', 'Given')
        Phases       = @('build', 'install')
        Tools        = @('Steamless', 'Ffmpeg', 'Ffprobe', 'RadVideo')
        Builtins     = @('CopyFile', 'Install', 'VerifyInstall')
        Placeholders = @('Repo', 'Work', 'Game', 'Dlc', 'Kit', 'Step', 'Tmp', 'Python', 'Ffmpeg', 'Ffprobe', 'Steamless', 'Rad', 'ExeSource', 'Pack10', 'Pack11', 'CreditsWmv1', 'CreditsWmv2')
        ExeKinds     = @('steam', 'steamless', 'gog')
    }
}

function Get-TruChainToolValue {
    # the placeholder that holds the path of a tool key
    param([string]$Tool)
    if ($Tool -eq 'RadVideo') { return 'Rad' }
    return $Tool
}

# ---- reading a step file --------------------------------------------------------------------------------------------
function Read-TruChainFile {
    # reads and checks a step file; Problems empty = the chain can run
    param([string]$Path)
    $Result = [pscustomobject]@{ Path = $Path; Name = ''; Version = ''; Steps = @(); Problems = @() }
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) {
        $Result.Problems = @('step file not found: ' + $Path)
        return $Result
    }
    try { $Data = Import-PowerShellDataFile -LiteralPath $Path }
    catch {
        $Result.Problems = @('step file not readable: ' + $_.Exception.Message)
        return $Result
    }
    $Problems = New-Object System.Collections.Generic.List[string]
    $Schema = Get-TruChainSchema
    foreach ($Key in $Data.Keys) {
        if ($Schema.FileKeys -notcontains $Key) { $Problems.Add(('unknown field {0} at the top of the file' -f $Key)) }
    }
    $Result.Name = [string]$Data.Name
    $Result.Version = [string]$Data.Version
    $Steps = @(ConvertTo-TruChainSteps -RawSteps $Data.Steps -Schema $Schema -Problems $Problems)
    if (!$Steps.Count) { $Problems.Add('no steps: Steps = @( @{ Id = ...; Title = ...; ... } )') }
    Test-TruChainReferences -Steps $Steps -Schema $Schema -Problems $Problems
    $Result.Steps = $Steps
    $Result.Problems = $Problems.ToArray()
    return $Result
}

function ConvertTo-TruChainSteps {
    param([object]$RawSteps, [hashtable]$Schema, [System.Collections.Generic.List[string]]$Problems)
    $Steps = New-Object System.Collections.Generic.List[object]
    if ($null -eq $RawSteps) { return @() }
    $Seen = @{}
    $Number = 0
    foreach ($Raw in @($RawSteps)) {
        $Number++
        $Step = ConvertTo-TruChainStep -Raw $Raw -Number $Number -Seen $Seen -Schema $Schema -Problems $Problems
        if (!$Step) { continue }
        $Seen[$Step.Id] = $true
        $Steps.Add($Step)
    }
    return $Steps.ToArray()
}

function ConvertTo-TruChainStep {
    # one step table -> a checked step object; $null when the step cannot be used at all
    param([object]$Raw, [int]$Number, [hashtable]$Seen, [hashtable]$Schema, [System.Collections.Generic.List[string]]$Problems)
    if ($Raw -isnot [hashtable]) {
        $Problems.Add(('step {0}: not a table @{{ ... }}' -f $Number))
        return $null
    }
    $Id = [string]$Raw.Id
    $Where = 'step {0} ({1})' -f $Number, $Id
    if ($Id -notmatch '^[a-z0-9][a-z0-9-]*$') {
        $Problems.Add(('{0}: Id must be lower-case letters, digits and "-"' -f $Where))
        return $null
    }
    if ($Seen.ContainsKey($Id)) {
        $Problems.Add(('{0}: Id used twice' -f $Where))
        return $null
    }
    Test-TruChainKeys -Table $Raw -Allowed $Schema.StepKeys -Where $Where -Problems $Problems
    if (!$Raw.Title) { $Problems.Add(('{0}: Title missing (English text for the terminal and the log)' -f $Where)) }
    $Step = New-TruChainStepObject -Raw $Raw -Id $Id
    Test-TruChainStepFields -Step $Step -Raw $Raw -Where $Where -Seen $Seen -Schema $Schema -Problems $Problems
    $Step.Run = @(ConvertTo-TruChainCommands -RawList $Raw.Run -Where $Where -Schema $Schema -Problems $Problems)
    $Step.Check = ConvertTo-TruChainCheck -Raw $Raw.Check -Where $Where -Schema $Schema -Problems $Problems
    Test-TruChainShape -Step $Step -Where $Where -Problems $Problems
    $Step.Hash = Get-TruChainStepHash -Step $Step
    return $Step
}

function New-TruChainStepObject {
    param([hashtable]$Raw, [string]$Id)
    $Phase = if ($Raw.Phase) { ([string]$Raw.Phase).ToLowerInvariant() } else { 'build' }
    $Timeout = if ($Raw.TimeoutSeconds) { [int]$Raw.TimeoutSeconds } else { 1800 }
    return [pscustomobject]@{
        Id             = $Id
        Title          = [string]$Raw.Title
        Phase          = $Phase
        Optional       = ($Raw.Optional -eq $true)
        DependsOn      = @(ConvertTo-TruChainList $Raw.DependsOn)
        When           = $(if ($Raw.When -is [hashtable]) { $Raw.When } else { @{} })
        Run            = @()
        Check          = $null
        Outputs        = @(ConvertTo-TruChainList $Raw.Outputs)
        Provides       = $(if ($Raw.Provides -is [hashtable]) { $Raw.Provides } else { @{} })
        Deliver        = $(if ($Raw.Deliver -is [hashtable]) { $Raw.Deliver } else { @{} })
        TimeoutSeconds = $Timeout
        Todo           = [string]$Raw.Todo
        Note           = [string]$Raw.Note
        Hash           = ''
    }
}

function ConvertTo-TruChainList {
    # $null -> @(), one value -> @(value), a list stays a list; always strings
    param([object]$Value)
    if ($null -eq $Value) { return @() }
    return @(@($Value) | ForEach-Object { [string]$_ })
}

function Test-TruChainKeys {
    param([hashtable]$Table, [string[]]$Allowed, [string]$Where, [System.Collections.Generic.List[string]]$Problems)
    foreach ($Key in $Table.Keys) {
        if ($Allowed -contains $Key) { continue }
        $Problems.Add(('{0}: unknown field {1} (allowed: {2})' -f $Where, $Key, ($Allowed -join ', ')))
    }
}

function Test-TruChainStepFields {
    param([pscustomobject]$Step, [hashtable]$Raw, [string]$Where, [hashtable]$Seen, [hashtable]$Schema, [System.Collections.Generic.List[string]]$Problems)
    if ($Schema.Phases -notcontains $Step.Phase) { $Problems.Add(('{0}: Phase must be {1}' -f $Where, ($Schema.Phases -join ' or '))) }
    if ($null -ne $Raw.Optional -and $Raw.Optional -isnot [bool]) { $Problems.Add(('{0}: Optional must be $true or $false' -f $Where)) }
    if ($Step.TimeoutSeconds -lt 5) { $Problems.Add(('{0}: TimeoutSeconds must be 5 or more' -f $Where)) }
    foreach ($Dependency in $Step.DependsOn) {
        if (!$Seen.ContainsKey($Dependency)) { $Problems.Add(('{0}: DependsOn {1} is not an earlier step' -f $Where, $Dependency)) }
    }
    if ($null -ne $Raw.When -and $Raw.When -isnot [hashtable]) { $Problems.Add(('{0}: When must be a table @{{ ... }}' -f $Where)) }
    Test-TruChainKeys -Table $Step.When -Allowed $Schema.WhenKeys -Where ($Where + ' When') -Problems $Problems
    foreach ($Kind in (ConvertTo-TruChainList $Step.When.ExeSourceKind)) {
        if ($Schema.ExeKinds -notcontains $Kind) { $Problems.Add(('{0}: When.ExeSourceKind {1} (allowed: {2})' -f $Where, $Kind, ($Schema.ExeKinds -join ', '))) }
    }
    foreach ($Name in (ConvertTo-TruChainList $Step.When.Given)) {
        if ($Schema.Placeholders -notcontains $Name) { $Problems.Add(('{0}: When.Given {1} is not a placeholder name' -f $Where, $Name)) }
    }
    foreach ($Path in @($Step.Outputs) + @($Step.Provides.Values) + @($Step.Deliver.Keys)) { Test-TruChainRelative -Path ([string]$Path) -Where $Where -Problems $Problems }
    foreach ($Target in $Step.Deliver.Values) { Test-TruChainRelative -Path ([string]$Target) -Where ($Where + ' Deliver target') -Problems $Problems }
    foreach ($Path in @($Step.Provides.Values) + @($Step.Deliver.Keys)) {
        if ($Step.Outputs -notcontains [string]$Path) { $Problems.Add(('{0}: "{1}" (Provides / Deliver) must also be listed in Outputs' -f $Where, $Path)) }
    }
}

function Test-TruChainRelative {
    # outputs and deliveries stay inside their folder: relative, no "..", no drive
    param([string]$Path, [string]$Where, [System.Collections.Generic.List[string]]$Problems)
    if (!$Path) {
        $Problems.Add(('{0}: empty path' -f $Where))
        return
    }
    if ([IO.Path]::IsPathRooted($Path) -or $Path -match '(^|[\\/])\.\.([\\/]|$)' -or $Path -match '[{}]') {
        $Problems.Add(('{0}: "{1}" must be a plain relative path (no drive, no "..", no placeholder)' -f $Where, $Path))
    }
}

function ConvertTo-TruChainCommands {
    param([object]$RawList, [string]$Where, [hashtable]$Schema, [System.Collections.Generic.List[string]]$Problems)
    $Commands = New-Object System.Collections.Generic.List[object]
    if ($null -eq $RawList) { return @() }
    $Number = 0
    foreach ($Raw in @($RawList)) {
        $Number++
        $Command = ConvertTo-TruChainCommand -Raw $Raw -Where ('{0} Run {1}' -f $Where, $Number) -Schema $Schema -Problems $Problems
        if ($Command) { $Commands.Add($Command) }
    }
    return $Commands.ToArray()
}

function ConvertTo-TruChainCommand {
    # @{ Python = 'tools/x.py' } / @{ Tool = 'Steamless' } / @{ Builtin = 'CopyFile' }, each with Arguments = @(...)
    param([object]$Raw, [string]$Where, [hashtable]$Schema, [System.Collections.Generic.List[string]]$Problems)
    if ($Raw -isnot [hashtable]) {
        $Problems.Add(('{0}: not a table @{{ Python / Tool / Builtin = ...; Arguments = @(...) }}' -f $Where))
        return $null
    }
    Test-TruChainKeys -Table $Raw -Allowed $Schema.CommandKeys -Where $Where -Problems $Problems
    $Kinds = @('Python', 'Tool', 'Builtin' | Where-Object { $Raw.ContainsKey($_) })
    if ($Kinds.Count -ne 1) {
        $Problems.Add(('{0}: exactly one of Python, Tool, Builtin' -f $Where))
        return $null
    }
    $Command = [pscustomobject]@{ Kind = $Kinds[0].ToLowerInvariant(); Target = [string]$Raw[$Kinds[0]]; Arguments = @(ConvertTo-TruChainList $Raw.Arguments) }
    Test-TruChainCommandTarget -Command $Command -Where $Where -Schema $Schema -Problems $Problems
    return $Command
}

function Test-TruChainCommandTarget {
    param([pscustomobject]$Command, [string]$Where, [hashtable]$Schema, [System.Collections.Generic.List[string]]$Problems)
    switch ($Command.Kind) {
        'python' {
            if ($Command.Target -notmatch '^(\./)?[A-Za-z0-9_][A-Za-z0-9_./-]*\.py$' -or $Command.Target -match '\.\.') { $Problems.Add(('{0}: Python = a .py file of the repository, relative to its root with "/" (e.g. tools/x.py), or "./x.py" next to the step file' -f $Where)) }
        }
        'tool' {
            if ($Schema.Tools -notcontains $Command.Target) { $Problems.Add(('{0}: Tool {1} (allowed: {2})' -f $Where, $Command.Target, ($Schema.Tools -join ', '))) }
        }
        'builtin' {
            if ($Schema.Builtins -notcontains $Command.Target) { $Problems.Add(('{0}: Builtin {1} (allowed: {2})' -f $Where, $Command.Target, ($Schema.Builtins -join ', '))) }
        }
    }
}

function ConvertTo-TruChainCheck {
    # Check = @{ ExitCodes = @(0); Md5 = @{ 'file' = 'md5' or @('md5', 'md5') }; Gate = @{ Python = ...; Arguments = ... } }
    param([object]$Raw, [string]$Where, [hashtable]$Schema, [System.Collections.Generic.List[string]]$Problems)
    $Check = [pscustomobject]@{ ExitCodes = @(0); Md5 = @{}; Gate = $null }
    if ($null -eq $Raw) { return $Check }
    if ($Raw -isnot [hashtable]) {
        $Problems.Add(('{0}: Check must be a table @{{ ... }}' -f $Where))
        return $Check
    }
    Test-TruChainKeys -Table $Raw -Allowed $Schema.CheckKeys -Where ($Where + ' Check') -Problems $Problems
    if ($null -ne $Raw.ExitCodes) { $Check.ExitCodes = @(@($Raw.ExitCodes) | ForEach-Object { [int]$_ }) }
    if ($Raw.Md5 -is [hashtable]) { $Check.Md5 = ConvertTo-TruChainMd5Table -Raw $Raw.Md5 -Where $Where -Problems $Problems }
    if ($null -ne $Raw.Gate) { $Check.Gate = ConvertTo-TruChainCommand -Raw $Raw.Gate -Where ($Where + ' Gate') -Schema $Schema -Problems $Problems }
    return $Check
}

function ConvertTo-TruChainMd5Table {
    param([hashtable]$Raw, [string]$Where, [System.Collections.Generic.List[string]]$Problems)
    $Table = @{}
    foreach ($Key in $Raw.Keys) {
        $Values = @(ConvertTo-TruChainList $Raw[$Key] | ForEach-Object { $_.ToLowerInvariant() })
        foreach ($Value in $Values) {
            if ($Value -notmatch '^[0-9a-f]{32}$') { $Problems.Add(('{0}: Md5 of {1}: "{2}" is not 32 hex digits' -f $Where, $Key, $Value)) }
        }
        $Table[[string]$Key] = $Values
    }
    return $Table
}

function Test-TruChainShape {
    # a placeholder step has no commands; a real step has some (or at least an md5 check of existing files)
    param([pscustomobject]$Step, [string]$Where, [System.Collections.Generic.List[string]]$Problems)
    if ($Step.Todo -and $Step.Run.Count) { $Problems.Add(('{0}: a Todo step has no Run (it is a placeholder)' -f $Where)) }
    if (!$Step.Todo -and !$Step.Run.Count -and !$Step.Check.Md5.Count) { $Problems.Add(('{0}: no Run and no Check.Md5 - add commands or mark it with Todo = ''...''' -f $Where)) }
    if ($Step.Phase -eq 'build' -and @($Step.Run | Where-Object { $_.Kind -eq 'builtin' -and @('Install', 'VerifyInstall') -contains $_.Target }).Count) { $Problems.Add(('{0}: Install / VerifyInstall belong to Phase = ''install''' -f $Where)) }
}

function Test-TruChainReferences {
    # every {Name} is a known placeholder, every {File:Name} is provided by an earlier step
    param([object[]]$Steps, [hashtable]$Schema, [System.Collections.Generic.List[string]]$Problems)
    $Provided = @{}
    foreach ($Step in $Steps) {
        foreach ($Text in (Get-TruChainStepTexts -Step $Step)) { Test-TruChainText -Text $Text -Step $Step -Provided $Provided -Schema $Schema -Problems $Problems }
        foreach ($Name in $Step.Provides.Keys) { $Provided[[string]$Name] = $Step.Id }
    }
}

function Get-TruChainStepTexts {
    # every text of a step that may hold placeholders
    param([pscustomobject]$Step)
    $Texts = New-Object System.Collections.Generic.List[string]
    $Commands = @($Step.Run)
    if ($Step.Check.Gate) { $Commands += $Step.Check.Gate }
    foreach ($Command in $Commands) { foreach ($Argument in $Command.Arguments) { $Texts.Add($Argument) } }
    foreach ($Key in $Step.Check.Md5.Keys) { $Texts.Add([string]$Key) }
    return $Texts.ToArray()
}

function Test-TruChainText {
    param([string]$Text, [pscustomobject]$Step, [hashtable]$Provided, [hashtable]$Schema, [System.Collections.Generic.List[string]]$Problems)
    foreach ($Match in [regex]::Matches($Text, '\{([^{}]*)\}')) {
        $Name = $Match.Groups[1].Value
        if ($Name -match '^File:(.+)$') {
            if (!$Provided.ContainsKey($Matches[1])) { $Problems.Add(('step {0}: {{{1}}} - no earlier step provides {2} (Provides = @{{ {2} = ''file'' }})' -f $Step.Id, $Name, $Matches[1])) }
            continue
        }
        if ($Schema.Placeholders -notcontains $Name) { $Problems.Add(('step {0}: unknown placeholder {{{1}}} (known: {2}, File:<name>)' -f $Step.Id, $Name, ($Schema.Placeholders -join ', '))) }
    }
}

function Get-TruChainStepHash {
    # md5 of what the step does (not of its title or note): a changed definition makes a done step run again
    param([pscustomobject]$Step)
    $Shape = [ordered]@{ Phase = $Step.Phase; When = $Step.When; Run = @($Step.Run | ForEach-Object { @{ Kind = $_.Kind; Target = $_.Target; Arguments = $_.Arguments } }); Outputs = $Step.Outputs; Provides = $Step.Provides; Md5 = $Step.Check.Md5; ExitCodes = $Step.Check.ExitCodes; Gate = $(if ($Step.Check.Gate) { @{ Kind = $Step.Check.Gate.Kind; Target = $Step.Check.Gate.Target; Arguments = $Step.Check.Gate.Arguments } } else { '' }) }
    $Text = ConvertTo-TruChainCanonical -Value $Shape
    $Hasher = [System.Security.Cryptography.MD5]::Create()
    try { return ([BitConverter]::ToString($Hasher.ComputeHash([Text.Encoding]::UTF8.GetBytes($Text))) -replace '-', '').ToLowerInvariant() }
    finally { $Hasher.Dispose() }
}

function ConvertTo-TruChainCanonical {
    # the same text for the same content in every PowerShell (hashtable keys sorted)
    param([object]$Value)
    if ($null -eq $Value) { return 'null' }
    if ($Value -is [System.Collections.IDictionary]) {
        $Parts = @($Value.Keys | Sort-Object { [string]$_ } | ForEach-Object { '{0}={1}' -f $_, (ConvertTo-TruChainCanonical -Value $Value[$_]) })
        return ('{' + ($Parts -join ';') + '}')
    }
    if ($Value -is [System.Management.Automation.PSCustomObject]) {
        $Parts = @($Value.PSObject.Properties | Sort-Object Name | ForEach-Object { '{0}={1}' -f $_.Name, (ConvertTo-TruChainCanonical -Value $_.Value) })
        return ('{' + ($Parts -join ';') + '}')
    }
    if ($Value -is [string]) { return ('"' + $Value + '"') }
    if ($Value -is [System.Collections.IEnumerable]) { return ('[' + (@($Value | ForEach-Object { ConvertTo-TruChainCanonical -Value $_ }) -join ',') + ']') }
    return [string]$Value
}

function Get-TruChainCommandText {
    # a command as one line for the plan and the log (placeholders as written or resolved)
    param([pscustomobject]$Command, [string[]]$Arguments)
    $Head = switch ($Command.Kind) { 'python' { 'python ' + $Command.Target } 'tool' { $Command.Target } default { 'builtin ' + $Command.Target } }
    if (!$Arguments.Count) { return $Head }
    return ('{0} {1}' -f $Head, ($Arguments -join ' '))
}

# ---- running the chain (uses the engine's functions) ----------------------------------------------------------------
function Invoke-TruChain {
    <#
    Context: Mode (plan | build | install), Values (placeholder -> text), ExeSourceKind, SkipSteps (ids), Previous
    (state.json chain.steps of an earlier run or $null), KnownMd5 (path|size|stamp -> md5, e.g. the DLC files the
    checks verified). Returns the run: Results per step id, Counts per status, Deliveries, ChainFailed.
    #>
    param([pscustomobject]$Chain, [hashtable]$Context)
    $Run = [pscustomobject]@{ Results = @{}; Provided = @{}; Ran = @{}; Deliveries = (New-Object System.Collections.Generic.List[object]); Counts = @{}; ChainFailed = $false; Installed = $null }
    $Context.StepFileDir = Split-Path -Parent $Chain.Path
    $Script:ChainMd5Cache = @{}
    foreach ($Key in $Context.KnownMd5.Keys) { $Script:ChainMd5Cache[$Key] = $Context.KnownMd5[$Key] }
    Send-TruUiEvent -Kind 'chainlist' -Data ([pscustomobject]@{ File = $Chain.Path; Steps = @($Chain.Steps | ForEach-Object { [pscustomobject]@{ Id = $_.Id; Title = $_.Title; Optional = $_.Optional; Todo = $_.Todo } }) })
    Write-TruLog ('step file {0} ({1} {2}): {3} steps, mode {4}' -f $Chain.Path, $Chain.Name, $Chain.Version, $Chain.Steps.Count, $Context.Mode)
    $Number = 0
    foreach ($Step in $Chain.Steps) {
        $Number++
        Show-TruChainProgress -Number $Number -Total $Chain.Steps.Count -Step $Step
        Invoke-TruChainStep -Step $Step -Context $Context -Run $Run
    }
    return $Run
}

function Show-TruChainProgress {
    param([int]$Number, [int]$Total, [pscustomobject]$Step)
    $Percent = [int](($Number - 1) * 100 / [Math]::Max(1, $Total))
    $Status = '{0} of {1}: {2}' -f $Number, $Total, $Step.Title
    Write-Progress -Id 2 -ParentId 1 -Activity 'build steps' -Status $Status -PercentComplete $Percent
    Send-TruUiEvent -Kind 'progress' -Data ([pscustomobject]@{ Activity = 'build steps'; Status = $Status; Percent = $Percent })
}

function Invoke-TruChainStep {
    param([pscustomobject]$Step, [hashtable]$Context, [pscustomobject]$Run)
    $Before = Get-TruChainPreState -Step $Step -Context $Context -Run $Run
    if ($Before) {
        Set-TruChainResult -Step $Step -Run $Run -Status $Before.Status -Detail $Before.Detail -Satisfied $Before.Satisfied
        return
    }
    if (Use-TruChainEarlier -Step $Step -Context $Context -Run $Run) { return }
    $Later = Get-TruChainModeState -Step $Step -Context $Context
    if ($Later) {
        Set-TruChainResult -Step $Step -Run $Run -Status 'planned' -Detail $Later -Satisfied $false
        return
    }
    Invoke-TruChainWork -Step $Step -Context $Context -Run $Run
}

function Get-TruChainPreState {
    # why a step does not run at all (todo, skipped, condition, blocked); $null = it may run
    param([pscustomobject]$Step, [hashtable]$Context, [pscustomobject]$Run)
    if ($Step.Todo) { return [pscustomobject]@{ Status = 'todo'; Detail = ('not built yet ({0})' -f $Step.Todo); Satisfied = $false } }
    if ($Context.SkipSteps -contains $Step.Id) { return [pscustomobject]@{ Status = 'skipped'; Detail = 'skipped with -SkipSteps'; Satisfied = $false } }
    $Unmet = Get-TruChainUnmetCondition -Step $Step -Context $Context
    if ($Unmet) { return [pscustomobject]@{ Status = 'skipped'; Detail = $Unmet; Satisfied = $true } }
    $Blocked = Get-TruChainBlocker -Step $Step -Run $Run
    if ($Blocked) { return [pscustomobject]@{ Status = $(if ($Blocked.Planned) { 'planned' } else { 'blocked' }); Detail = $Blocked.Text; Satisfied = $false } }
    return $null
}

function Get-TruChainModeState {
    # a step this mode does not run (plan: nothing runs; build: no install step); '' = it runs now
    param([pscustomobject]$Step, [hashtable]$Context)
    if ($Context.Mode -eq 'plan') { return (Get-TruChainPlanText -Step $Step -Context $Context -Why 'runs with -Build, -Install or -Apply') }
    if ($Step.Phase -eq 'install' -and $Context.Mode -ne 'install') { return (Get-TruChainPlanText -Step $Step -Context $Context -Why 'game folder: runs with -Install or -Apply') }
    return ''
}

function Get-TruChainUnmetCondition {
    # When = @{ ExeSourceKind = 'steam'; Given = @('Kit') }: '' when the step applies to this game / these inputs
    param([pscustomobject]$Step, [hashtable]$Context)
    $Kinds = @(ConvertTo-TruChainList $Step.When.ExeSourceKind)
    if ($Kinds.Count -and $Kinds -notcontains $Context.ExeSourceKind) { return ('not for this exe (source exe: {0}; step is for {1})' -f $(if ($Context.ExeSourceKind) { $Context.ExeSourceKind } else { 'none' }), ($Kinds -join ' / ')) }
    $Missing = @(ConvertTo-TruChainList $Step.When.Given | Where-Object { !$Context.Values[$_] })
    if ($Missing.Count) { return ('not given: {0}' -f ($Missing -join ', ')) }
    return ''
}

function Get-TruChainBlocker {
    # the first dependency that is not satisfied
    param([pscustomobject]$Step, [pscustomobject]$Run)
    foreach ($Dependency in $Step.DependsOn) {
        $Result = $Run.Results[$Dependency]
        if ($Result -and $Result.Satisfied) { continue }
        $Status = if ($Result) { $Result.Status } else { 'unknown' }
        return [pscustomobject]@{ Planned = ($Status -eq 'planned'); Text = ('waits for {0} ({1})' -f $Dependency, $Status) }
    }
    return $null
}

function Get-TruChainPlanText {
    param([pscustomobject]$Step, [hashtable]$Context, [string]$Why)
    $StepValues = Get-TruChainStepValues -Step $Step -Context $Context
    $Lines = @($Step.Run | ForEach-Object { Get-TruChainCommandText -Command $_ -Arguments @($_.Arguments | ForEach-Object { Resolve-TruChainText -Text $_ -Context $Context -StepValues $StepValues -Soft }) })
    if (!$Lines.Count) { $Lines = @('md5 check of ' + (@($Step.Check.Md5.Keys | ForEach-Object { Resolve-TruChainText -Text ([string]$_) -Context $Context -StepValues $StepValues -Soft }) -join ', ')) }
    return ('{0}: {1}' -f $Why, ($Lines -join ' && '))
}

function Set-TruChainResult {
    # one result: state.json (chain.steps.<id>), the window list, the log
    param([pscustomobject]$Step, [pscustomobject]$Run, [string]$Status, [string]$Detail, [bool]$Satisfied, [hashtable]$Extra = @{})
    $Run.Results[$Step.Id] = [pscustomobject]@{ Status = $Status; Detail = $Detail; Satisfied = $Satisfied }
    if (!$Run.Counts.ContainsKey($Status)) { $Run.Counts[$Status] = 0 }
    $Run.Counts[$Status]++
    if (($Status -eq 'failed' -or $Status -eq 'blocked') -and !$Step.Optional) { $Run.ChainFailed = $true }
    $Entry = [ordered]@{ status = $Status; time = (Get-Date).ToString('s'); result = $Detail; hash = $Step.Hash }
    foreach ($Key in $Extra.Keys) { $Entry[$Key] = $Extra[$Key] }
    $Script:State.chain.steps[$Step.Id] = $Entry
    Save-TruState
    Send-TruUiEvent -Kind 'chain' -Data ([pscustomobject]@{ Id = $Step.Id; Title = $Step.Title; Status = $Status; Detail = $Detail; Optional = $Step.Optional })
    $Level = if ($Status -eq 'failed' -or $Status -eq 'blocked') { 'WARN' } else { 'INFO' }
    $Mark = if ($Step.Optional) { ' (optional)' } else { '' }
    Write-TruLog ('  {0,-8} {1}{2}: {3}' -f $Status, $Step.Id, $Mark, $Detail) -Level $Level -Color (Get-TruChainColor $Status)
}

function Get-TruChainColor {
    param([string]$Status)
    switch ($Status) {
        'done' { return 'Green' }
        'failed' { return 'Red' }
        'blocked' { return 'Red' }
        'todo' { return 'Yellow' }
        'running' { return 'Cyan' }
    }
    return 'Gray'
}

# ---- placeholders ---------------------------------------------------------------------------------------------------
function Resolve-TruChainText {
    # {Name} and {File:Name} -> text; a placeholder without a value throws (the step fails and names it); -Soft (plan
    # lines) leaves such a placeholder as written
    param([string]$Text, [hashtable]$Context, [hashtable]$StepValues = @{}, [hashtable]$Provided = @{}, [switch]$Soft)
    $Builder = New-Object System.Text.StringBuilder
    $Last = 0
    foreach ($Match in [regex]::Matches($Text, '\{([^{}]+)\}')) {
        [void]$Builder.Append($Text.Substring($Last, $Match.Index - $Last))
        $Last = $Match.Index + $Match.Length
        $Value = Get-TruChainValue -Name $Match.Groups[1].Value -Context $Context -StepValues $StepValues -Provided $Provided
        if ($Value) {
            [void]$Builder.Append($Value)
            continue
        }
        if (!$Soft) { throw ('placeholder {0} has no value (missing input, tool or earlier step)' -f $Match.Value) }
        [void]$Builder.Append($Match.Value)
    }
    [void]$Builder.Append($Text.Substring($Last))
    return $Builder.ToString()
}

function Get-TruChainValue {
    param([string]$Name, [hashtable]$Context, [hashtable]$StepValues, [hashtable]$Provided)
    if ($Name -match '^File:(.+)$') { return [string]$Provided[$Matches[1]] }
    if ($StepValues.ContainsKey($Name)) { return [string]$StepValues[$Name] }
    return [string]$Context.Values[$Name]
}

function Get-TruChainStepValues {
    # {Step} = the step's own folder in the work folder, {Tmp} = a scratch folder inside it
    param([pscustomobject]$Step, [hashtable]$Context)
    $Folder = Join-Path (Join-Path $Context.Values.Work 'chain') $Step.Id
    return @{ Step = $Folder; Tmp = (Join-Path $Folder 'tmp') }
}

function Resolve-TruChainCommands {
    # every command with its arguments resolved; throws for a placeholder without value
    param([pscustomobject]$Step, [hashtable]$Context, [hashtable]$StepValues, [pscustomobject]$Run)
    $Commands = @($Step.Run)
    $Resolved = New-Object System.Collections.Generic.List[object]
    foreach ($Command in $Commands) {
        $Arguments = @($Command.Arguments | ForEach-Object { Resolve-TruChainText -Text $_ -Context $Context -StepValues $StepValues -Provided $Run.Provided })
        $Resolved.Add([pscustomobject]@{ Command = $Command; Arguments = $Arguments; File = (Get-TruChainCommandFile -Command $Command -Context $Context) })
    }
    return $Resolved.ToArray()
}

function Get-TruChainCommandFile {
    # the program a command starts: the Python script (run by {Python}), the tool, '' for a builtin
    param([pscustomobject]$Command, [hashtable]$Context)
    if ($Command.Kind -eq 'python' -and $Command.Target.StartsWith('./')) { return (Join-Path $Context.StepFileDir ($Command.Target.Substring(2) -replace '/', '\')) }
    if ($Command.Kind -eq 'python') { return (Join-Path $Context.Values.Repo ($Command.Target -replace '/', '\')) }
    if ($Command.Kind -eq 'tool') { return [string]$Context.Values[(Get-TruChainToolValue $Command.Target)] }
    return ''
}

function Resolve-TruChainPath {
    # a path of the step file: relative = inside the step folder
    param([string]$Path, [hashtable]$StepValues)
    if ([IO.Path]::IsPathRooted($Path)) { return $Path }
    return (Join-Path $StepValues.Step ($Path -replace '/', '\'))
}

# ---- resume ---------------------------------------------------------------------------------------------------------
function Get-TruChainFingerprint {
    # what the step reads: the command lines and every existing file among the programs and arguments (path, size,
    # time); md5 over all of it
    param([object[]]$Resolved, [string[]]$CheckPaths)
    $Lines = New-Object System.Collections.Generic.List[string]
    foreach ($Item in $Resolved) {
        $Lines.Add((Get-TruChainCommandText -Command $Item.Command -Arguments $Item.Arguments))
        foreach ($Path in @($Item.File) + @($Item.Arguments)) { Add-TruChainFileLine -Lines $Lines -Path $Path }
    }
    foreach ($Path in $CheckPaths) { Add-TruChainFileLine -Lines $Lines -Path $Path }
    $Hasher = [System.Security.Cryptography.MD5]::Create()
    try { return ([BitConverter]::ToString($Hasher.ComputeHash([Text.Encoding]::UTF8.GetBytes(($Lines -join "`n")))) -replace '-', '').ToLowerInvariant() }
    finally { $Hasher.Dispose() }
}

function Add-TruChainFileLine {
    param([System.Collections.Generic.List[string]]$Lines, [string]$Path)
    if (!$Path -or ![IO.Path]::IsPathRooted($Path)) { return }
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { return }
    $File = Get-Item -LiteralPath $Path
    $Lines.Add(('{0}|{1}|{2}' -f $File.FullName, $File.Length, (Get-TruFileStamp $File)))
}

function Get-TruChainCheckPaths {
    # md5 checks of files outside the step folder (e.g. {Pack10}) are inputs too
    param([pscustomobject]$Step, [hashtable]$Context, [hashtable]$StepValues, [pscustomobject]$Run)
    $Paths = New-Object System.Collections.Generic.List[string]
    foreach ($Key in $Step.Check.Md5.Keys) {
        if ([string]$Key -notmatch '\{') { continue }
        $Paths.Add((Resolve-TruChainText -Text ([string]$Key) -Context $Context -StepValues $StepValues -Provided $Run.Provided))
    }
    return $Paths.ToArray()
}

function Use-TruChainEarlier {
    # a step done in an earlier run whose definition, inputs and outputs are unchanged: not run again
    param([pscustomobject]$Step, [hashtable]$Context, [pscustomobject]$Run)
    if ($Step.Phase -eq 'install') { return $false }
    $Old = Get-TruChainPrevious -Context $Context -Id $Step.Id
    if (!$Old -or $Old.status -ne 'done' -or $Old.hash -ne $Step.Hash) { return $false }
    if (@($Step.DependsOn | Where-Object { $Run.Ran.ContainsKey($_) }).Count) { return $false }
    $StepValues = Get-TruChainStepValues -Step $Step -Context $Context
    try { $Print = Get-TruChainFingerprint -Resolved (Resolve-TruChainCommands -Step $Step -Context $Context -StepValues $StepValues -Run $Run) -CheckPaths (Get-TruChainCheckPaths -Step $Step -Context $Context -StepValues $StepValues -Run $Run) }
    catch { return $false }
    if ($Print -ne [string]$Old.fingerprint) {
        Write-TruLog ('  {0}: inputs changed since the earlier run - runs again' -f $Step.Id) -Level VERBOSE
        return $false
    }
    $Outputs = Test-TruChainOldOutputs -Old $Old -StepValues $StepValues
    if (!$Outputs) {
        Write-TruLog ('  {0}: an output of the earlier run is gone or changed - runs again' -f $Step.Id) -Level VERBOSE
        return $false
    }
    Register-TruChainProducts -Step $Step -StepValues $StepValues -Run $Run -OutputTable $Outputs
    Set-TruChainResult -Step $Step -Run $Run -Status 'done' -Detail ('done in an earlier run ({0}), inputs and outputs unchanged - not run again' -f (Get-TruChainTimeText $Old.time)) -Satisfied $true -Extra @{ fingerprint = $Print; outputs = $Outputs; earlier = $true }
    return $true
}

function Get-TruChainTimeText {
    # a local time of state.json ("s" format); PowerShell 7 reads it back as [datetime]
    param([object]$Value)
    if ($Value -is [datetime]) { return $Value.ToString('s') }
    return [string]$Value
}

function Get-TruChainPrevious {
    param([hashtable]$Context, [string]$Id)
    if (!$Context.Previous) { return $null }
    $Entry = $Context.Previous.PSObject.Properties[$Id]
    if (!$Entry) { return $null }
    return $Entry.Value
}

function Test-TruChainOldOutputs {
    # the outputs recorded in the earlier run: same size and time = unchanged (no second md5); returns the table or $null
    param([object]$Old, [hashtable]$StepValues)
    $Table = [ordered]@{}
    if (!$Old.PSObject.Properties['outputs'] -or !$Old.outputs) { return $Table }
    foreach ($Property in $Old.outputs.PSObject.Properties) {
        $Path = Resolve-TruChainPath -Path $Property.Name -StepValues $StepValues
        if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
        $File = Get-Item -LiteralPath $Path
        if ([long]$Property.Value.size -ne $File.Length -or (ConvertTo-TruStampText $Property.Value.stamp) -ne (Get-TruFileStamp $File)) { return $null }
        $Table[$Property.Name] = [ordered]@{ md5 = [string]$Property.Value.md5; size = $File.Length; stamp = (Get-TruFileStamp $File) }
    }
    return $Table
}

# ---- one step's work ------------------------------------------------------------------------------------------------
function Invoke-TruChainWork {
    param([pscustomobject]$Step, [hashtable]$Context, [pscustomobject]$Run)
    $StepValues = Get-TruChainStepValues -Step $Step -Context $Context
    try {
        $Resolved = Resolve-TruChainCommands -Step $Step -Context $Context -StepValues $StepValues -Run $Run
        $CheckPaths = Get-TruChainCheckPaths -Step $Step -Context $Context -StepValues $StepValues -Run $Run
    }
    catch {
        Set-TruChainResult -Step $Step -Run $Run -Status 'failed' -Detail $_.Exception.Message -Satisfied $false
        return
    }
    New-Item -ItemType Directory -Force -Path $StepValues.Tmp | Out-Null
    Set-TruChainRunning -Step $Step
    $Run.Ran[$Step.Id] = $true
    $Started = (Get-Date).AddSeconds(-2)
    $Failure = Invoke-TruChainCommands -Step $Step -Resolved $Resolved -StepValues $StepValues -Run $Run -Context $Context
    if (!$Failure) { $Failure = Test-TruChainOutputs -Step $Step -StepValues $StepValues -Started $Started }
    $Md5 = if ($Failure) { $null } else { Test-TruChainMd5 -Step $Step -Context $Context -StepValues $StepValues -Run $Run }
    if ($Md5 -and $Md5.Failure) { $Failure = $Md5.Failure }
    if (!$Failure) { $Failure = Invoke-TruChainGate -Step $Step -Context $Context -StepValues $StepValues -Run $Run }
    $Print = Get-TruChainFingerprint -Resolved $Resolved -CheckPaths $CheckPaths
    if ($Failure) {
        Set-TruChainResult -Step $Step -Run $Run -Status 'failed' -Detail $Failure -Satisfied $false -Extra @{ fingerprint = $Print }
        return
    }
    $Outputs = Get-TruChainOutputTable -Step $Step -StepValues $StepValues
    Register-TruChainProducts -Step $Step -StepValues $StepValues -Run $Run -OutputTable $Outputs
    Set-TruChainResult -Step $Step -Run $Run -Status 'done' -Detail (Get-TruChainDoneText -Step $Step -Md5 $Md5) -Satisfied $true -Extra @{ fingerprint = $Print; outputs = $Outputs }
}

function Set-TruChainRunning {
    # state "running" is saved before anything starts: an interrupted run leaves it, the next run does the step again
    param([pscustomobject]$Step)
    $Script:State.chain.steps[$Step.Id] = [ordered]@{ status = 'running'; time = (Get-Date).ToString('s'); result = ''; hash = $Step.Hash }
    Save-TruState
    Send-TruUiEvent -Kind 'chain' -Data ([pscustomobject]@{ Id = $Step.Id; Title = $Step.Title; Status = 'running'; Detail = ''; Optional = $Step.Optional })
    Write-TruLog ('  running  {0}: {1}' -f $Step.Id, $Step.Title) -Color Cyan
    if ((Get-TruMockValue 'abortAfterChainStep') -eq $Step.Id) { throw ('Simulated abort (test mock) after chain step {0} was set to running' -f $Step.Id) }
}

function Invoke-TruChainCommands {
    # runs the commands in order; returns '' or the reason of the first failure
    param([pscustomobject]$Step, [object[]]$Resolved, [hashtable]$StepValues, [pscustomobject]$Run, [hashtable]$Context)
    $Number = 0
    foreach ($Item in $Resolved) {
        $Number++
        $Outcome = Invoke-TruChainCommand -Step $Step -Item $Item -StepValues $StepValues -Run $Run -Context $Context
        if ($Step.Check.ExitCodes -contains $Outcome.ExitCode) { continue }
        $Code = if ($null -eq $Outcome.ExitCode) { 'no exit code' } else { 'exit ' + $Outcome.ExitCode }
        return ('command {0} of {1} ({2}): {3}; {4}' -f $Number, $Resolved.Count, (Get-TruChainCommandText -Command $Item.Command -Arguments @()), $Code, $Outcome.Why)
    }
    return ''
}

function Invoke-TruChainCommand {
    # one command: a Python script of the repository, a tool, or a builtin; returns ExitCode / Why
    param([pscustomobject]$Step, [pscustomobject]$Item, [hashtable]$StepValues, [pscustomobject]$Run, [hashtable]$Context)
    $Command = $Item.Command
    if ($Command.Kind -eq 'builtin') { return (Invoke-TruChainBuiltin -Name $Command.Target -Arguments $Item.Arguments -Run $Run -Context $Context) }
    if (!$Item.File -or !(Test-Path -LiteralPath $Item.File -PathType Leaf)) { return [pscustomobject]@{ ExitCode = $null; Why = ('not found: {0} {1}' -f $Command.Target, $Item.File) } }
    $What = 'step {0}' -f $Step.Id
    if ($Command.Kind -eq 'tool') { return (Invoke-TruStreamProcess -FilePath $Item.File -ArgumentList $Item.Arguments -What $What -TimeoutSeconds $Step.TimeoutSeconds -WorkingDirectory $StepValues.Step) }
    $Python = [string]$Context.Values.Python
    if (!$Python -or !(Test-Path -LiteralPath $Python -PathType Leaf)) { return [pscustomobject]@{ ExitCode = $null; Why = 'no Python (see the Python row)' } }
    $ArgumentList = @('-u', '-X', 'utf8', $Item.File) + @($Item.Arguments)
    return (Invoke-TruStreamProcess -FilePath $Python -ArgumentList $ArgumentList -What $What -TimeoutSeconds $Step.TimeoutSeconds -WorkingDirectory $StepValues.Step)
}

function Invoke-TruChainBuiltin {
    param([string]$Name, [string[]]$Arguments, [pscustomobject]$Run, [hashtable]$Context)
    switch ($Name) {
        'CopyFile' { return (Copy-TruChainFile -Arguments $Arguments) }
        'Install' { return (Install-TruDeliveries -Run $Run -Context $Context) }
        'VerifyInstall' { return (Test-TruInstalledFiles -GameFolder $Context.Values.Game) }
    }
    return [pscustomobject]@{ ExitCode = $null; Why = ('unknown builtin ' + $Name) }
}

function Copy-TruChainFile {
    # CopyFile <source> <target>: a copy inside the work folder (never into the game folder)
    param([string[]]$Arguments)
    if ($Arguments.Count -ne 2) { return [pscustomobject]@{ ExitCode = 1; Why = 'CopyFile needs two arguments: source, target' } }
    if (!(Test-Path -LiteralPath $Arguments[0] -PathType Leaf)) { return [pscustomobject]@{ ExitCode = 1; Why = ('not found: ' + $Arguments[0]) } }
    # the rule above, enforced: only Install writes into the game folder
    $WorkRoot = [IO.Path]::GetFullPath($Script:WorkDir).TrimEnd('\') + '\'
    if (!([IO.Path]::GetFullPath($Arguments[1]).StartsWith($WorkRoot, [StringComparison]::OrdinalIgnoreCase))) { return [pscustomobject]@{ ExitCode = 1; Why = ('CopyFile writes only below the work folder {0}, not {1}' -f $WorkRoot, $Arguments[1]) } }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Arguments[1]) | Out-Null
    Copy-Item -LiteralPath $Arguments[0] -Destination $Arguments[1] -Force
    (Get-Item -LiteralPath $Arguments[1]).LastWriteTime = Get-Date
    Write-TruLog ('    copied {0} -> {1}' -f $Arguments[0], $Arguments[1])
    return [pscustomobject]@{ ExitCode = 0; Why = '' }
}

function Test-TruChainOutputs {
    # every declared output exists and was written in this run
    param([pscustomobject]$Step, [hashtable]$StepValues, [datetime]$Started)
    foreach ($Output in $Step.Outputs) {
        $Path = Resolve-TruChainPath -Path $Output -StepValues $StepValues
        if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { return ('output missing: {0}' -f $Path) }
        if ((Get-Item -LiteralPath $Path).LastWriteTime -lt $Started) { return ('output not written in this run (older file): {0}' -f $Path) }
    }
    return ''
}

function Test-TruChainMd5 {
    # Check.Md5: every listed file has one of the listed md5 values; returns the values found and a failure text
    param([pscustomobject]$Step, [hashtable]$Context, [hashtable]$StepValues, [pscustomobject]$Run)
    $Found = [ordered]@{}
    foreach ($Key in @($Step.Check.Md5.Keys | Sort-Object)) {
        $Path = Resolve-TruChainPath -Path (Resolve-TruChainText -Text ([string]$Key) -Context $Context -StepValues $StepValues -Provided $Run.Provided) -StepValues $StepValues
        if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { return [pscustomobject]@{ Found = $Found; Failure = ('md5 check: not found: {0}' -f $Path) } }
        $Md5 = Get-TruChainMd5 -Path $Path
        $Found[[string]$Key] = $Md5
        if ($Step.Check.Md5[$Key] -contains $Md5) { continue }
        return [pscustomobject]@{ Found = $Found; Failure = ('md5 check: {0} is {1}, expected {2}' -f $Path, $Md5, ($Step.Check.Md5[$Key] -join ' or ')) }
    }
    return [pscustomobject]@{ Found = $Found; Failure = '' }
}

function Get-TruChainMd5 {
    # md5 with a cache per path, size and time (files verified earlier in this run are not read twice)
    param([string]$Path)
    $File = Get-Item -LiteralPath $Path
    $Key = '{0}|{1}|{2}' -f $File.FullName, $File.Length, (Get-TruFileStamp $File)
    if ($Script:ChainMd5Cache.ContainsKey($Key)) { return $Script:ChainMd5Cache[$Key] }
    $Md5 = Get-TruFileHash -Path $File.FullName -Algorithm MD5
    $Script:ChainMd5Cache[$Key] = $Md5
    return $Md5
}

function Invoke-TruChainGate {
    # Check.Gate: one more command after the step; exit 0 = the step passes
    param([pscustomobject]$Step, [hashtable]$Context, [hashtable]$StepValues, [pscustomobject]$Run)
    $Gate = $Step.Check.Gate
    if (!$Gate) { return '' }
    try { $Arguments = @($Gate.Arguments | ForEach-Object { Resolve-TruChainText -Text $_ -Context $Context -StepValues $StepValues -Provided $Run.Provided }) }
    catch { return ('gate: ' + $_.Exception.Message) }
    $Item = [pscustomobject]@{ Command = $Gate; Arguments = $Arguments; File = (Get-TruChainCommandFile -Command $Gate -Context $Context) }
    $Outcome = Invoke-TruChainCommand -Step $Step -Item $Item -StepValues $StepValues -Run $Run -Context $Context
    if ($Outcome.ExitCode -eq 0) { return '' }
    return ('gate {0}: exit {1}; {2}' -f (Get-TruChainCommandText -Command $Gate -Arguments @()), $Outcome.ExitCode, $Outcome.Why)
}

function Get-TruChainOutputTable {
    param([pscustomobject]$Step, [hashtable]$StepValues)
    $Table = [ordered]@{}
    foreach ($Output in $Step.Outputs) {
        $Path = Resolve-TruChainPath -Path $Output -StepValues $StepValues
        $File = Get-Item -LiteralPath $Path
        $Table[$Output] = [ordered]@{ md5 = (Get-TruChainMd5 -Path $Path); size = $File.Length; stamp = (Get-TruFileStamp $File) }
    }
    return $Table
}

function Register-TruChainProducts {
    # Provides (named files for later steps) and Deliver (files for the game folder) of a done step
    param([pscustomobject]$Step, [hashtable]$StepValues, [pscustomobject]$Run, [System.Collections.IDictionary]$OutputTable)
    foreach ($Name in $Step.Provides.Keys) { $Run.Provided[[string]$Name] = Resolve-TruChainPath -Path ([string]$Step.Provides[$Name]) -StepValues $StepValues }
    foreach ($From in $Step.Deliver.Keys) {
        $Md5 = if ($OutputTable.Contains([string]$From)) { $OutputTable[[string]$From].md5 } else { '' }
        $Run.Deliveries.Add([pscustomobject]@{ Step = $Step.Id; From = (Resolve-TruChainPath -Path ([string]$From) -StepValues $StepValues); To = ([string]$Step.Deliver[$From] -replace '/', '\'); Md5 = $Md5 })
    }
}

function Get-TruChainDoneText {
    param([pscustomobject]$Step, [pscustomobject]$Md5)
    $Parts = New-Object System.Collections.Generic.List[string]
    if ($Step.Run.Count) { $Parts.Add(('{0} command(s) ok' -f $Step.Run.Count)) }
    if ($Md5 -and $Md5.Found.Count) { $Parts.Add(('md5 ok: {0}' -f (@($Md5.Found.Keys | ForEach-Object { '{0} {1}' -f $_, $Md5.Found[$_].Substring(0, 8) }) -join ', '))) }
    if ($Step.Outputs.Count) { $Parts.Add(('outputs: {0}' -f ($Step.Outputs -join ', '))) }
    if ($Step.Deliver.Count) { $Parts.Add(('for the game folder: {0}' -f (@($Step.Deliver.Values) -join ', '))) }
    return ($Parts -join '; ')
}

# ---- install into the game folder, verify, restore ------------------------------------------------------------------
function Get-TruInstallRecordName { return 'trudlcport_install.json' }

function Install-TruDeliveries {
    <#
    Builtin Install: copies every delivery of the done steps into the game folder, after one confirmation.
    mods\ is replaced as a whole like scripts/install_dlc.py does (old folder -> mods_backup_<time>, new one built in
    mods.new_<time> first); every other replaced file is kept: tru.exe -> tru.exe.before_trudlcport_<time> (and
    tru.exe.steam_original when the replaced exe is the Steam original and that backup is missing), other files ->
    <file>.before_trudlcport_<time>. The record trudlcport_install.json has the format of install_dlc.py.
    #>
    param([pscustomobject]$Run, [hashtable]$Context)
    $Game = [string]$Context.Values.Game
    $Deliveries = $Run.Deliveries.ToArray()
    if ($Run.ChainFailed) { return [pscustomobject]@{ ExitCode = 1; Why = 'a required build step failed or is blocked (see above): nothing installed' } }
    if (!$Deliveries.Count) { return [pscustomobject]@{ ExitCode = 1; Why = 'nothing to install: no done step delivers a file' } }
    $Refusal = Get-TruInstallRefusal -Game $Game
    if ($Refusal) { return [pscustomobject]@{ ExitCode = 1; Why = $Refusal } }
    $Question = 'Install {0} file(s) into the game folder {1} ({2})? Every replaced file is kept with a time suffix; -Restore undoes it.' -f $Deliveries.Count, $Game, (@($Deliveries | ForEach-Object { $_.To }) -join ', ')
    if (!(Confirm-TruChoice -Question $Question -DefaultYes $false -AllowAutoYes $true -MockKey 'install')) { return [pscustomobject]@{ ExitCode = 1; Why = 'not confirmed: the game folder was not changed' } }
    if (!(Confirm-TruShouldProcess -Target $Game -Action ('install {0} file(s)' -f $Deliveries.Count))) { return [pscustomobject]@{ ExitCode = 1; Why = '-WhatIf: the game folder was not changed' } }
    $Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $Record = New-TruInstallRecord -Stamp $Stamp
    Install-TruModsDeliveries -Game $Game -Deliveries @($Deliveries | Where-Object { $_.To -like 'mods\*' }) -Record $Record -Stamp $Stamp
    foreach ($Delivery in @($Deliveries | Where-Object { $_.To -notlike 'mods\*' })) { Install-TruFileDelivery -Game $Game -Delivery $Delivery -Record $Record -Stamp $Stamp }
    Save-TruInstallRecord -Game $Game -Record $Record -Stamp $Stamp
    Update-TruExeRecord -Game $Game -Record $Record
    $Problems = @(Get-TruInstallProblems -Game $Game -Record $Record)
    $Run.Installed = [pscustomobject]@{ Game = $Game; Stamp = $Stamp; Count = $Deliveries.Count; Problems = $Problems }
    if ($Problems.Count) { return [pscustomobject]@{ ExitCode = 1; Why = ('installed, but the check after writing found {0} problem(s): {1}' -f $Problems.Count, ($Problems -join '; ')) } }
    return [pscustomobject]@{ ExitCode = 0; Why = '' }
}

function Get-TruInstallRefusal {
    # reasons not to touch the game folder at all
    param([string]$Game)
    if (!$Game -or !(Test-Path -LiteralPath (Join-Path $Game 'tru.exe') -PathType Leaf)) { return ('not a game folder (no tru.exe): {0}' -f $Game) }
    # test mode (-TestMock): only test game folders (engine, Get-TruTestWriteRefusal)
    $TestRefusal = Get-TruTestWriteRefusal -Path $Game
    if ($TestRefusal) { return $TestRefusal }
    return (Close-TruRunningGame -Game $Game)
}

# ---- the running game (tru.exe of the chosen game folder) ----------------------------------------------------------
# Before the game folder is written (install, restore, extras install / remove), a tru.exe that runs FROM THAT FOLDER
# is closed after a question: CloseMainWindow, then up to $GameCloseSeconds of waiting; only if it still runs, a second
# question, then Stop-Process of exactly that PID. No other process is ever touched: a tru.exe of another folder is
# only reported, one whose path cannot be read is reported and stops the change. The installer's own tool processes
# (winget, pip, Python) keep their rule: reported, never ended. Test mode (-TestMock): the process part is simulated by
# the mock ("gameProcess"); a real process is never closed or ended there (safety catch in Close-TruGameWindow /
# Stop-TruGameProcess).
function Get-TruGameCloseSeconds { return 15 }

function Close-TruRunningGame {
    # '' = nothing runs from the game folder (any more); else the reason not to write
    param([string]$Game)
    foreach ($Process in @(Get-TruGameProcesses)) {
        $Why = Close-TruGameProcess -Process $Process -Game $Game
        if ($Why) { return $Why }
    }
    return ''
}

function Get-TruGameProcesses {
    # every running tru.exe as Id / Path ('' = not readable) / Real / Process; in test mode also the simulated one of
    # the mock (section "gameProcess": pid, path relative to the mock or '' for "not readable", closes, forceWorks)
    $List = New-Object System.Collections.Generic.List[object]
    foreach ($Process in @(Get-Process -Name 'tru' -ErrorAction SilentlyContinue)) {
        $List.Add([pscustomobject]@{ Id = $Process.Id; Path = (Get-TruProcessPath -Process $Process); Real = $true; Process = $Process; Mock = $null })
    }
    $Simulated = Get-TruMockGameProcess
    if ($Simulated) { $List.Add($Simulated) }
    return $List.ToArray()
}

function Get-TruProcessPath {
    param([System.Diagnostics.Process]$Process)
    try {
        if ($Process.Path) { return [string]$Process.Path }
        return [string]$Process.MainModule.FileName
    }
    catch { return '' }
}

function Get-TruMockGameProcess {
    # the simulated tru.exe of the mock, unless it was closed in this run already
    if (!(Test-TruMockActive)) { return $null }
    $Mock = Get-TruMockValue 'gameProcess'
    if (!$Mock) { return $null }
    if (!(Test-Path variable:Script:MockGameClosed)) { $Script:MockGameClosed = @{} }
    $ProcessId = [int]$Mock.pid
    if ($Script:MockGameClosed.ContainsKey($ProcessId)) { return $null }
    $Path = if ([string]$Mock.path) { Resolve-TruMockPath ([string]$Mock.path) } else { '' }
    return [pscustomobject]@{ Id = $ProcessId; Path = $Path; Real = $false; Process = $null; Mock = $Mock }
}

function Test-TruSameGameFolder {
    param([string]$ExePath, [string]$Game)
    $ExeFolder = [IO.Path]::GetFullPath((Split-Path -Parent $ExePath)).TrimEnd('\')
    return ($ExeFolder -ieq [IO.Path]::GetFullPath($Game).TrimEnd('\'))
}

function Close-TruGameProcess {
    # one tru.exe: another folder = report only; not readable = stop; from the game folder = question, close, maybe force
    param([pscustomobject]$Process, [string]$Game)
    $Name = 'tru.exe (PID {0})' -f $Process.Id
    if (!$Process.Path) { return ('{0} is running and its path cannot be read, so the installer does not touch it: close the game yourself, then start again; nothing was changed' -f $Name) }
    if (!(Test-TruSameGameFolder -ExePath $Process.Path -Game $Game)) {
        Write-TruLog ('  {0} runs from another folder ({1}): not touched' -f $Name, $Process.Path)
        return ''
    }
    if ($WhatIfPreference) { return ('-WhatIf: {0} runs from the game folder; it would be closed after a question; nothing was changed' -f $Name) }
    if ($Process.Real -and (Test-TruMockActive)) { return ('TEST MOCK safety catch: a real {0} runs from the game folder - the test mode never closes or ends a real process; nothing written' -f $Name) }
    Send-TruUiEvent -Kind 'hint' -Data ([pscustomobject]@{ Key = 'GameRunning' })
    $Question = 'The game is running from this game folder ({0}). Close it now? Progress that is not saved is lost.' -f $Name
    if (!(Confirm-TruChoice -Question $Question -DefaultYes $false -AllowAutoYes $false -MockKey 'closegame')) { return ('the game is running ({0}) and was not closed: close it, then start again; nothing was changed' -f $Name) }
    if (!(Confirm-TruShouldProcess -Target $Name -Action 'close the game')) { return ('not confirmed: {0} was not closed; nothing was changed' -f $Name) }
    if (Close-TruGameWindow -Process $Process) { return '' }
    $Force = '{0} did not close within {1} s. End it by force (Stop-Process of this PID)? Progress that is not saved is lost.' -f $Name, (Get-TruGameCloseSeconds)
    if (!(Confirm-TruChoice -Question $Force -DefaultYes $false -AllowAutoYes $false -MockKey 'forcegame')) { return ('{0} is still running (not ended): close it, then start again; nothing was changed' -f $Name) }
    if (Stop-TruGameProcess -Process $Process) { return '' }
    return ('{0} could not be ended: close it yourself, then start again; nothing was changed' -f $Name)
}

function Close-TruGameWindow {
    # CloseMainWindow (the game saves its settings and ends as if closed by its window), then wait with a line every
    # 3 s; $true = ended. Never called for a real process in test mode.
    param([pscustomobject]$Process)
    Send-TruUiEvent -Kind 'hint' -Data ([pscustomobject]@{ Key = 'GameClosing' })
    if (!$Process.Real) { return (Close-TruMockGame -Process $Process) }
    if (Test-TruMockActive) { throw ('TEST MOCK safety catch: CloseMainWindow on the real tru.exe (PID {0}) refused' -f $Process.Id) }
    $Limit = Get-TruGameCloseSeconds
    Write-TruLog ('  closing tru.exe (PID {0}) like its window would (CloseMainWindow), waiting up to {1} s' -f $Process.Id, $Limit)
    [void]$Process.Process.CloseMainWindow()
    for ($Second = 1; $Second -le $Limit; $Second++) {
        if ($Process.Process.WaitForExit(1000)) {
            Write-TruLog ('  tru.exe (PID {0}) closed after {1} s' -f $Process.Id, $Second) -Color Green
            return $true
        }
        if ($Second % 3 -eq 0) { Write-TruLog ('  waiting for tru.exe (PID {0}) to close: {1} of {2} s' -f $Process.Id, $Second, $Limit) }
    }
    Write-TruLog ('  tru.exe (PID {0}) still runs after {1} s' -f $Process.Id, $Limit) -Level WARN
    return $false
}

function Stop-TruGameProcess {
    # Stop-Process of exactly this PID after the second question; $true = ended. Never for a real process in test mode.
    param([pscustomobject]$Process)
    if (!$Process.Real) { return (Stop-TruMockGame -Process $Process) }
    if (Test-TruMockActive) { throw ('TEST MOCK safety catch: Stop-Process on the real tru.exe (PID {0}) refused' -f $Process.Id) }
    Write-TruLog ('  ending tru.exe (PID {0}) by force (Stop-Process)' -f $Process.Id) -Level WARN
    Stop-Process -Id $Process.Id -Force -ErrorAction SilentlyContinue -WhatIf:$false
    $Ended = $Process.Process.WaitForExit(5000)
    Write-TruLog ('  tru.exe (PID {0}) {1}' -f $Process.Id, $(if ($Ended) { 'ended' } else { 'still runs' }))
    return $Ended
}

function Close-TruMockGame {
    # simulated CloseMainWindow: the mock says whether the game closes; the wait is only written, not waited
    param([pscustomobject]$Process)
    $Limit = Get-TruGameCloseSeconds
    Write-TruLog ('  closing tru.exe (PID {0}) like its window would (CloseMainWindow, simulated by the test mock), waiting up to {1} s' -f $Process.Id, $Limit)
    if ([bool]$Process.Mock.closes) {
        Write-TruLog ('  tru.exe (PID {0}) closed after 2 s (simulated)' -f $Process.Id) -Color Green
        $Script:MockGameClosed[$Process.Id] = 'closed'
        return $true
    }
    for ($Second = 3; $Second -le $Limit; $Second += 3) { Write-TruLog ('  waiting for tru.exe (PID {0}) to close: {1} of {2} s (simulated)' -f $Process.Id, $Second, $Limit) }
    Write-TruLog ('  tru.exe (PID {0}) still runs after {1} s (simulated)' -f $Process.Id, $Limit) -Level WARN
    return $false
}

function Stop-TruMockGame {
    param([pscustomobject]$Process)
    Write-TruLog ('  ending tru.exe (PID {0}) by force (Stop-Process, simulated by the test mock)' -f $Process.Id) -Level WARN
    if (![bool]$Process.Mock.forceWorks) { return $false }
    $Script:MockGameClosed[$Process.Id] = 'ended'
    return $true
}

function New-TruInstallRecord {
    param([string]$Stamp)
    return [ordered]@{
        build       = 'converter-' + $ConverterVersion
        kit_format  = 0
        time        = $Stamp
        files       = [ordered]@{}
        extra       = [ordered]@{}
        mods_backup = $null
        exe_backup  = $null
        credits     = @()
        equivalent  = @()
        dlc1_only   = $false
        converter   = [ordered]@{ version = $ConverterVersion; replaced = [ordered]@{}; written = @(); steps = @() }
    }
}

function Install-TruModsDeliveries {
    # mods\ as a whole: built in mods.new_<time>, checked, then the old folder becomes mods_backup_<time>
    param([string]$Game, [object[]]$Deliveries, [System.Collections.IDictionary]$Record, [string]$Stamp)
    if (!$Deliveries.Count) { return }
    $Stage = Join-Path $Game ('mods.new_' + $Stamp)
    foreach ($Delivery in $Deliveries) {
        $Relative = $Delivery.To.Substring(5)
        $Target = Join-Path $Stage $Relative
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Target) | Out-Null
        Copy-Item -LiteralPath $Delivery.From -Destination $Target -Force
        $Record.files[($Relative -replace '\\', '/')] = Get-TruFileHash -Path $Target -Algorithm MD5
    }
    $Mods = Join-Path $Game 'mods'
    if (Test-Path -LiteralPath $Mods) {
        $Record.mods_backup = 'mods_backup_' + $Stamp
        Rename-Item -LiteralPath $Mods -NewName $Record.mods_backup
        Write-TruLog ('    old mods\ kept as {0}' -f $Record.mods_backup)
    }
    Rename-Item -LiteralPath $Stage -NewName 'mods'
    $Record.converter.written += 'mods\'
    $Script:Changes.Add(('game folder: mods\ written ({0} files){1}' -f $Deliveries.Count, $(if ($Record.mods_backup) { ', old one kept as ' + $Record.mods_backup } else { '' })))
}

function Install-TruFileDelivery {
    # one file outside mods\: the old one is kept with a time suffix, then the new one is copied and checked
    param([string]$Game, [pscustomobject]$Delivery, [System.Collections.IDictionary]$Record, [string]$Stamp)
    $Target = Join-Path $Game $Delivery.To
    $RecordKey = $Delivery.To -replace '\\', '/'
    Save-TruReplacedFile -Game $Game -Delivery $Delivery -Target $Target -Record $Record -Stamp $Stamp
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Target) | Out-Null
    Copy-Item -LiteralPath $Delivery.From -Destination $Target -Force
    $Record.extra[$RecordKey] = Get-TruFileHash -Path $Target -Algorithm MD5
    $Record.converter.written += $RecordKey
    if ($RecordKey -like 'movies/credits_*') { $Record.credits += $RecordKey }
    Write-TruLog ('    {0} written (md5 {1})' -f $Delivery.To, $Record.extra[$RecordKey])
    $Script:Changes.Add(('game folder: {0} written' -f $Delivery.To))
}

function Save-TruReplacedFile {
    param([string]$Game, [pscustomobject]$Delivery, [string]$Target, [System.Collections.IDictionary]$Record, [string]$Stamp)
    if (!(Test-Path -LiteralPath $Target -PathType Leaf)) { return }
    $Backup = '{0}.before_trudlcport_{1}' -f (Split-Path -Leaf $Target), $Stamp
    Copy-Item -LiteralPath $Target -Destination (Join-Path (Split-Path -Parent $Target) $Backup)
    Write-TruLog ('    {0} kept as {1}' -f $Delivery.To, $Backup)
    if ($Delivery.To -ne 'tru.exe') {
        $Record.converter.replaced[($Delivery.To -replace '\\', '/')] = $Backup
        return
    }
    $Record.exe_backup = $Backup
    $SteamOriginal = Join-Path $Game 'tru.exe.steam_original'
    if ((Test-Path -LiteralPath $SteamOriginal -PathType Leaf) -or (Get-TruFileHash -Path $Target -Algorithm MD5) -ne 'b36da327a320eab8b5c8464b27685840') { return }
    Copy-Item -LiteralPath $Target -Destination $SteamOriginal
    Write-TruLog '    Steam original also kept as tru.exe.steam_original (as install_dlc.py does)'
}

function Save-TruInstallRecord {
    # an older record is kept as trudlcport_install.json.before_<time>
    param([string]$Game, [System.Collections.IDictionary]$Record, [string]$Stamp)
    $Path = Join-Path $Game (Get-TruInstallRecordName)
    if (Test-Path -LiteralPath $Path -PathType Leaf) { Rename-Item -LiteralPath $Path -NewName ('{0}.before_{1}' -f (Get-TruInstallRecordName), $Stamp) }
    $Record.converter.steps = @($Script:State.chain.steps.Keys)
    [IO.File]::WriteAllText($Path, ($Record | ConvertTo-Json -Depth 6), (New-Object System.Text.UTF8Encoding($false)))
    Write-TruLog ('    install record {0}' -f $Path)
}

function Update-TruExeRecord {
    # exe stage "converted by this converter": the md5 written and the backup that holds the exe before (state.json)
    param([string]$Game, [System.Collections.IDictionary]$Record)
    if (!$Record.extra.Contains('tru.exe')) { return }
    $Script:State.exe = [ordered]@{ written_md5 = $Record.extra['tru.exe']; backup_path = (Join-Path $Game $Record.exe_backup); written_at = (Get-Date).ToString('s'); note = ('written by the converter {0} (install record {1})' -f $ConverterVersion, $Record.time) }
    Save-TruState
}

function Read-TruInstallRecord {
    param([string]$Game)
    $Path = Join-Path $Game (Get-TruInstallRecordName)
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    return ([IO.File]::ReadAllText($Path) | ConvertFrom-Json)
}

function Get-TruInstallProblems {
    # every recorded file against its md5 (mods\ files and the extra files), like install_dlc.py --verify
    param([string]$Game, [object]$Record)
    $Problems = New-Object System.Collections.Generic.List[string]
    foreach ($Entry in (Get-TruRecordPairs $Record.files)) { Add-TruInstallProblem -Problems $Problems -Path (Join-Path (Join-Path $Game 'mods') $Entry.Name) -Md5 $Entry.Value -Label ('mods/' + $Entry.Name) }
    foreach ($Entry in (Get-TruRecordPairs $Record.extra)) { Add-TruInstallProblem -Problems $Problems -Path (Join-Path $Game $Entry.Name) -Md5 $Entry.Value -Label $Entry.Name }
    return $Problems.ToArray()
}

function Get-TruRecordPairs {
    # name / value pairs of a record table, read from the JSON (object) or just built (ordered table)
    param([object]$Table)
    if ($null -eq $Table) { return @() }
    if ($Table -is [System.Collections.IDictionary]) { return @($Table.Keys | ForEach-Object { [pscustomobject]@{ Name = [string]$_; Value = [string]$Table[$_] } }) }
    return @($Table.PSObject.Properties | ForEach-Object { [pscustomobject]@{ Name = $_.Name; Value = [string]$_.Value } })
}

function Add-TruInstallProblem {
    param([System.Collections.Generic.List[string]]$Problems, [string]$Path, [string]$Md5, [string]$Label)
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) {
        $Problems.Add('missing: ' + $Label)
        return
    }
    if ((Get-TruFileHash -Path $Path -Algorithm MD5) -ne $Md5) { $Problems.Add('changed: ' + $Label) }
}

function Test-TruInstalledFiles {
    # builtin VerifyInstall and -Verify: the record of the game folder against the files; returns ExitCode / Why
    param([string]$GameFolder)
    $Record = Read-TruInstallRecord -Game $GameFolder
    if (!$Record) { return [pscustomobject]@{ ExitCode = 1; Why = ('no {0} in {1}: nothing installed (or not by this converter / install_dlc.py)' -f (Get-TruInstallRecordName), $GameFolder) } }
    $Count = @(Get-TruRecordPairs $Record.files).Count + @(Get-TruRecordPairs $Record.extra).Count
    $Problems = @(Get-TruInstallProblems -Game $GameFolder -Record $Record)
    Write-TruLog ('    installed build {0} ({1}): {2} files checked, {3}' -f $Record.build, $Record.time, $Count, $(if ($Problems.Count) { '{0} problem(s)' -f $Problems.Count } else { 'all OK' }))
    foreach ($Problem in @($Problems | Select-Object -First 50)) { Write-TruLog ('      ' + $Problem) -Level WARN }
    if ($Problems.Count) { return [pscustomobject]@{ ExitCode = 1; Why = ('{0} of {1} files: {2}' -f $Problems.Count, $Count, (@($Problems | Select-Object -First 5) -join '; ')) } }
    return [pscustomobject]@{ ExitCode = 0; Why = ('{0} files OK (build {1}, installed {2})' -f $Count, $Record.build, $Record.time) }
}

function Restore-TruInstall {
    <#
    -Restore: undoes the last install of the record, as scripts/install_dlc.py --restore does, plus the files this
    converter replaced outside mods\. Nothing is deleted: what is taken away gets the suffix .removed_<time> /
    mods_removed_<time>, the record becomes trudlcport_install.json.restored_<time>. Returns ExitCode / Why.
    #>
    param([string]$Game)
    $Record = Read-TruInstallRecord -Game $Game
    if (!$Record) { return [pscustomobject]@{ ExitCode = 1; Why = ('no {0} in {1}: nothing to restore' -f (Get-TruInstallRecordName), $Game) } }
    $Refusal = Get-TruInstallRefusal -Game $Game
    if ($Refusal) { return [pscustomobject]@{ ExitCode = 1; Why = $Refusal } }
    if (!(Confirm-TruChoice -Question ('Restore the game folder {0} to the state before the install of {1}?' -f $Game, $Record.time) -DefaultYes $false -AllowAutoYes $true -MockKey 'restore')) { return [pscustomobject]@{ ExitCode = 1; Why = 'not confirmed: nothing was changed' } }
    if (!(Confirm-TruShouldProcess -Target $Game -Action ('restore the state before the install of {0}' -f $Record.time))) { return [pscustomobject]@{ ExitCode = 1; Why = '-WhatIf: nothing was changed' } }
    $Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    Restore-TruMods -Game $Game -Record $Record -Stamp $Stamp
    Restore-TruExe -Game $Game -Record $Record -Stamp $Stamp
    Restore-TruOtherFiles -Game $Game -Record $Record -Stamp $Stamp
    Rename-Item -LiteralPath (Join-Path $Game (Get-TruInstallRecordName)) -NewName ('{0}.restored_{1}' -f (Get-TruInstallRecordName), $Stamp)
    $Script:State.exe = [ordered]@{ written_md5 = $null; backup_path = $null; written_at = $null; note = ('restored {0}: the converter''s exe is no longer in place' -f $Stamp) }
    Save-TruState
    $Script:Changes.Add(('game folder restored to the state before {0}; removed files carry the suffix _{1}' -f $Record.time, $Stamp))
    return [pscustomobject]@{ ExitCode = 0; Why = ('restored; nothing deleted, removed files carry the suffix _{0}' -f $Stamp) }
}

function Restore-TruMods {
    param([string]$Game, [object]$Record, [string]$Stamp)
    $Mods = Join-Path $Game 'mods'
    if (!@(Get-TruRecordPairs $Record.files).Count) { return }
    if (Test-Path -LiteralPath $Mods) {
        Rename-Item -LiteralPath $Mods -NewName ('mods_removed_' + $Stamp)
        Write-TruLog ('    installed mods\ moved to mods_removed_{0}' -f $Stamp)
    }
    if (!$Record.mods_backup -or !(Test-Path -LiteralPath (Join-Path $Game $Record.mods_backup))) { return }
    Rename-Item -LiteralPath (Join-Path $Game $Record.mods_backup) -NewName 'mods'
    Write-TruLog ('    previous mods\ restored from {0}' -f $Record.mods_backup)
}

function Restore-TruExe {
    param([string]$Game, [object]$Record, [string]$Stamp)
    if (!$Record.exe_backup) { return }
    $Backup = Join-Path $Game $Record.exe_backup
    if (!(Test-Path -LiteralPath $Backup -PathType Leaf)) {
        Write-TruLog ('    exe backup {0} not found: tru.exe left as it is' -f $Record.exe_backup) -Level WARN
        return
    }
    $Exe = Join-Path $Game 'tru.exe'
    Copy-Item -LiteralPath $Exe -Destination (Join-Path $Game ('tru.exe.removed_' + $Stamp))
    Copy-Item -LiteralPath $Backup -Destination $Exe -Force
    Write-TruLog ('    tru.exe restored from {0} (the converter''s exe kept as tru.exe.removed_{1})' -f $Record.exe_backup, $Stamp)
}

function Restore-TruOtherFiles {
    # files written outside mods\ and tru.exe: renamed .removed_<time>; a file they replaced comes back
    param([string]$Game, [object]$Record, [string]$Stamp)
    $Replaced = @{}
    if ($Record.PSObject.Properties['converter'] -and $Record.converter) { foreach ($Entry in (Get-TruRecordPairs $Record.converter.replaced)) { $Replaced[$Entry.Name] = $Entry.Value } }
    foreach ($Entry in (Get-TruRecordPairs $Record.extra)) {
        if ($Entry.Name -eq 'tru.exe') { continue }
        $Path = Join-Path $Game ($Entry.Name -replace '/', '\')
        if (Test-Path -LiteralPath $Path -PathType Leaf) {
            Rename-Item -LiteralPath $Path -NewName ('{0}.removed_{1}' -f (Split-Path -Leaf $Path), $Stamp)
            Write-TruLog ('    {0} renamed to {1}.removed_{2}' -f $Entry.Name, (Split-Path -Leaf $Path), $Stamp)
        }
        if (!$Replaced.ContainsKey($Entry.Name)) { continue }
        $Backup = Join-Path (Split-Path -Parent $Path) $Replaced[$Entry.Name]
        if (Test-Path -LiteralPath $Backup -PathType Leaf) { Copy-Item -LiteralPath $Backup -Destination $Path }
    }
}
