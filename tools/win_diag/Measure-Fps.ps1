<#
.SYNOPSIS
    Counts the frames the game really shows per second, independent of any in-game or overlay counter.
.DESCRIPTION
    Overlays count Present calls; when a frame is presented twice they show twice the rate the game renders. This
    script records the game window with ffmpeg (gdigrab) for a few seconds and then counts how many of the recorded
    images differ from the one before (ffmpeg's mpdecimate filter). Nothing in the game or its folder is read or
    changed. Same method and output as fps_check.py next to it.

    captured = images ffmpeg could grab per second (the upper limit of this measurement)
    distinct = images that differ from the previous one = frames the game really showed
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File tools\win_diag\Measure-Fps.ps1 -Seconds 30
    (game running in a level; move the camera the whole time)
#>
[CmdletBinding()]
param(
    [ValidateRange(5, 600)][int]$Seconds = 30,
    [ValidateRange(5, 240)][int]$Rate = 60,
    [string]$WindowTitle = 'Tomb Raider: Underworld',
    [string]$OutDir = '',
    [string]$FfmpegPath = '',
    [switch]$Keep,
    [switch]$Trace
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($Trace) {
    Set-PSDebug -Trace 1
}
# numbers with a decimal point on every Windows language, the same as fps_check.py
[System.Threading.Thread]::CurrentThread.CurrentCulture = [System.Globalization.CultureInfo]::InvariantCulture

function Write-Log {
    param([string]$Message)
    $Line = '{0} {1}' -f (Get-Date -Format 'HH:mm:ss'), $Message
    Add-Content -LiteralPath $script:LogFile -Value $Line -Encoding UTF8
    Write-Host $Line
}

function Find-Ffmpeg {
    if ($FfmpegPath) {
        if (Test-Path -LiteralPath $FfmpegPath -PathType Leaf) {
            return $FfmpegPath
        }
        return $null
    }
    $Command = Get-Command 'ffmpeg' -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (!$Command) {
        return $null
    }
    return $Command.Source
}

function Get-LastFrameCount {
    param([string]$ProgressFile)
    $Hits = @(Select-String -LiteralPath $ProgressFile -Pattern '^frame=(\d+)\s*$')
    if ($Hits.Count -eq 0) {
        return 0
    }
    return [int]$Hits[-1].Matches[0].Groups[1].Value
}

function Invoke-Ffmpeg {
    param([string[]]$Arguments, [string]$What)
    Write-Log "  $What ..."
    Write-Verbose ('ffmpeg ' + ($Arguments -join ' '))
    $OldPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $Output = @(& $script:Ffmpeg @Arguments 2>&1)
    $ExitCode = $LASTEXITCODE
    $ErrorActionPreference = $OldPreference
    foreach ($Line in $Output) {
        Add-Content -LiteralPath $script:LogFile -Value ('    ffmpeg: ' + $Line) -Encoding UTF8
    }
    if ($ExitCode -ne 0) {
        throw ('{0} failed (ffmpeg exit {1}), see {2}' -f $What, $ExitCode, $script:LogFile)
    }
}

function Get-Verdict {
    param([double]$CapturedPerSecond, [double]$DistinctPerSecond)
    if ($CapturedPerSecond -le 0) {
        return 'no images captured - is the window title right and the game not minimised?'
    }
    $Share = $DistinctPerSecond / $CapturedPerSecond
    if ($Share -lt 0.9) {
        return ('the game shows about {0:N0} frames per second ({1:N0} % of the captured images are new); a higher number in an overlay counts repeated frames' -f $DistinctPerSecond, (100 * $Share))
    }
    return ('the game shows at least {0:N0} frames per second; the capture ({1:N0} per second) is the limit, so the real rate may be higher' -f $DistinctPerSecond, $CapturedPerSecond)
}

$script:Ffmpeg = Find-Ffmpeg
if (!$script:Ffmpeg) {
    Write-Host 'ffmpeg not found: put ffmpeg.exe on PATH or pass -FfmpegPath (https://ffmpeg.org/download.html)'
    exit 2
}
$OwnTemp = !$OutDir
if ($OwnTemp) {
    $OutDir = Join-Path ([System.IO.Path]::GetTempPath()) ('tru_fps_' + [guid]::NewGuid().ToString('N').Substring(0, 8))
}
$null = New-Item -ItemType Directory -Force -Path $OutDir
$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$script:LogFile = Join-Path $OutDir ('Measure-Fps_{0}.log' -f $Stamp)
$Video = Join-Path $OutDir ('fps_check_{0}.mp4' -f $Stamp)
$ProgressRecord = Join-Path $OutDir ('fps_check_{0}.record.txt' -f $Stamp)
$ProgressCount = Join-Path $OutDir ('fps_check_{0}.count.txt' -f $Stamp)

Write-Log "Measure-Fps: ffmpeg $script:Ffmpeg, log $script:LogFile"
Write-Log '  move the camera in the game the whole time (a still picture has no new frames)'
try {
    Invoke-Ffmpeg -What ("recording $Seconds s of the window '$WindowTitle' at $Rate fps") -Arguments @(
        '-hide_banner', '-nostats', '-loglevel', 'error', '-y', '-progress', $ProgressRecord,
        '-f', 'gdigrab', '-framerate', "$Rate", '-t', "$Seconds", '-i', ('title=' + $WindowTitle),
        '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '12', '-pix_fmt', 'yuv420p', $Video)
    $Captured = Get-LastFrameCount -ProgressFile $ProgressRecord
    Invoke-Ffmpeg -What 'counting distinct images (mpdecimate)' -Arguments @(
        '-hide_banner', '-nostats', '-loglevel', 'error', '-y', '-progress', $ProgressCount,
        '-i', $Video, '-vf', 'mpdecimate', '-fps_mode', 'vfr', '-f', 'null', 'NUL')
    $Distinct = Get-LastFrameCount -ProgressFile $ProgressCount
} catch {
    Write-Log $_.Exception.Message
    exit 1
}
$CapturedPerSecond = $Captured / [double]$Seconds
$DistinctPerSecond = $Distinct / [double]$Seconds
Write-Log ('captured  {0,5} images = {1,5:N1} per second (asked {2})' -f $Captured, $CapturedPerSecond, $Rate)
Write-Log ('distinct  {0,5} images = {1,5:N1} per second' -f $Distinct, $DistinctPerSecond)
Write-Log ('result: ' + (Get-Verdict -CapturedPerSecond $CapturedPerSecond -DistinctPerSecond $DistinctPerSecond))
Remove-Item -LiteralPath $ProgressRecord, $ProgressCount
if ($Keep) {
    Write-Log "video: $Video"
    exit 0
}
Remove-Item -LiteralPath $Video
Write-Host "log: $script:LogFile"
exit 0
