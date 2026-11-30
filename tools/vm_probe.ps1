# vm_probe.ps1 - SONDA TUTTO-IN-UNO, SOLA LETTURA su tru.exe (sospende un thread alla volta per microsecondi; nessuna scrittura nel processo).
# Raccoglie in un colpo solo, in <OutDir>:
#   threads.tsv   per campione e thread: cpuMs, stato/attesa, esp/ebp, ritorni nel codice tru.exe, ritorni nei moduli grafici/audio/hook (libs)
#   proc.tsv      per campione: cpu totale, working set, page fault, I/O (operazioni/byte letti/scritti), CPU di sistema (kernel/user/idle)
#   data_NNN.bin  snapshot della sezione .data di tru.exe (0x88E000, 8.7 MB) ogni -DataEvery campioni: servono a trovare i contatori/stati che cambiano per frame
#   stack_<tid>_<s>.bin  stack grezzo (0x4000 byte da esp) dei thread con CPU > 0 ai campioni 0 e meta'
#   modules.tsv   moduli caricati (base, size, path)
# Eseguire con PowerShell 32 bit:
#   C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe -NoProfile -ExecutionPolicy Bypass -File Z:\tru-port\tools\vm_probe.ps1 -OutDir Z:\tru-port\work\live\probe_X [-Samples 120] [-IntervalMs 200] [-DataEvery 10]
param([string]$OutDir = 'Z:\tru-port\work\live\probe', [int]$Samples = 120, [int]$IntervalMs = 200, [int]$DataEvery = 10, [int]$StackBytes = 0x1000)
$ErrorActionPreference = 'Stop'
Add-Type @'
using System; using System.Collections.Generic; using System.Runtime.InteropServices; using System.Text;
public static class PB {
  [DllImport("kernel32.dll")] public static extern IntPtr OpenProcess(int a, bool b, int pid);
  [DllImport("kernel32.dll")] public static extern IntPtr OpenThread(int a, bool b, int tid);
  [DllImport("kernel32.dll")] public static extern int SuspendThread(IntPtr h);
  [DllImport("kernel32.dll")] public static extern int ResumeThread(IntPtr h);
  [DllImport("kernel32.dll")] public static extern bool GetThreadContext(IntPtr h, byte[] ctx);
  [DllImport("kernel32.dll")] public static extern bool ReadProcessMemory(IntPtr h, IntPtr a, byte[] b, int n, out int r);
  [DllImport("kernel32.dll")] public static extern bool GetProcessIoCounters(IntPtr h, out IOC c);
  [DllImport("kernel32.dll")] public static extern bool GetSystemTimes(out long idle, out long kernel, out long user);
  [DllImport("psapi.dll")] public static extern bool GetProcessMemoryInfo(IntPtr h, out PMC c, int cb);
  [StructLayout(LayoutKind.Sequential)] public struct IOC { public ulong ro, wo, oo, rb, wb, ob; }
  [StructLayout(LayoutKind.Sequential)] public struct PMC { public int cb, PageFaultCount; public UIntPtr PeakWS, WS, a, b, c, d, PagefileUsage, PeakPagefile; }
  public static byte[] Read(IntPtr h, long a, int n) { var b = new byte[n]; int r; if (!ReadProcessMemory(h, (IntPtr)a, b, n, out r)) { if (r <= 0) return null; Array.Resize(ref b, r); } return b; }
  // parole dello stack dentro [lo,hi) (codice tru.exe), max n
  public static string Rets(byte[] b, uint lo, uint hi, int n) {
    var sb = new StringBuilder(); int c = 0;
    for (int i = 0; i + 3 < b.Length && c < n; i += 4) { uint v = BitConverter.ToUInt32(b, i); if (v >= lo && v < hi) { if (c++ > 0) sb.Append(' '); sb.Append(v.ToString("x6")); } }
    return sb.ToString();
  }
  // parole dello stack dentro i moduli dati (formato nome+offset), max n; ranges = base,size,nome ripetuti
  public static string Libs(byte[] b, uint[] bases, uint[] sizes, string[] names, int n) {
    var sb = new StringBuilder(); int c = 0;
    for (int i = 0; i + 3 < b.Length && c < n; i += 4) { uint v = BitConverter.ToUInt32(b, i); if (v < 0x10000) continue;
      for (int k = 0; k < bases.Length; k++) if (v >= bases[k] && v - bases[k] < sizes[k]) { if (c++ > 0) sb.Append(' '); sb.Append(names[k] + "+" + (v - bases[k]).ToString("x")); break; } }
    return sb.ToString();
  }
}
'@
New-Item -ItemType Directory -Force $OutDir | Out-Null
$p = Get-Process tru | Select-Object -First 1
$hp = [PB]::OpenProcess(0x0410, $false, $p.Id)
$mods = @($p.Modules)
$mods | % { "{0:x8}`t{1:x}`t{2}" -f [int64]$_.BaseAddress, $_.ModuleMemorySize, $_.FileName } | Set-Content "$OutDir\modules.tsv"
$want = 'd3d9.dll','d3d11.dll','dxgi.dll','neptune_umd_x86.dll','Microsoft.Internal.WarpPal.dll','binkw32.dll','ModLoader.asi','TR8-Menu-Hook.asi','dsound.dll','xtajit.dll','ntdll.dll','KERNELBASE.dll','win32u.dll','gdi32full.dll','kernel32.dll'
$sel = @($mods | ? { $want -contains $_.ModuleName })
[uint32[]]$lb = $sel | % { [uint32][int64]$_.BaseAddress }; [uint32[]]$ls = $sel | % { [uint32]$_.ModuleMemorySize }; [string[]]$ln = $sel | % { $_.ModuleName }
$h = @{}; foreach ($t in $p.Threads) { $x = [PB]::OpenThread(0x0002 -bor 0x0008 -bor 0x0040, $false, $t.Id); if ($x -ne [IntPtr]::Zero) { $h[$t.Id] = $x } }
$sw = [Diagnostics.Stopwatch]::StartNew()
$wt = New-Object System.IO.StreamWriter("$OutDir\threads.tsv", $false); $wt.WriteLine("sample`ttMs`ttid`tcpuMs`tstate`twait`tesp`tebp`trets`tlibs")
$wp = New-Object System.IO.StreamWriter("$OutDir\proc.tsv", $false); $wp.WriteLine("sample`ttMs`tcpuMs`twsMB`tpageFaults`treadOps`treadBytes`twriteOps`twriteBytes`tsysIdle`tsysKernel`tsysUser")
$dataBase = 0x88E000; $dataSize = 0x847000
for ($s = 0; $s -lt $Samples; $s++) {
  if ($p.HasExited) { break }
  $p.Refresh(); $cpu = @{}; $st = @{}; $wr = @{}
  foreach ($t in $p.Threads) { try { $cpu[$t.Id] = [int]$t.TotalProcessorTime.TotalMilliseconds; $st[$t.Id] = [string]$t.ThreadState; $wr[$t.Id] = [string]$t.WaitReason } catch {} }
  $io = New-Object PB+IOC; [void][PB]::GetProcessIoCounters($hp, [ref]$io)
  $pm = New-Object PB+PMC; $pm.cb = [Runtime.InteropServices.Marshal]::SizeOf($pm); [void][PB]::GetProcessMemoryInfo($hp, [ref]$pm, $pm.cb)
  $si = 0L; $sk = 0L; $su = 0L; [void][PB]::GetSystemTimes([ref]$si, [ref]$sk, [ref]$su)
  $wp.WriteLine(("{0}`t{1}`t{2}`t{3}`t{4}`t{5}`t{6}`t{7}`t{8}`t{9}`t{10}`t{11}" -f $s, $sw.ElapsedMilliseconds, [int]$p.TotalProcessorTime.TotalMilliseconds, [int]($p.WorkingSet64 / 1MB), $pm.PageFaultCount, $io.ro, $io.rb, $io.wo, $io.wb, $si, $sk, $su))
  foreach ($id in @($h.Keys)) {
    $ctx = New-Object byte[] 716; [BitConverter]::GetBytes([uint32]0x10007).CopyTo($ctx, 0)
    [void][PB]::SuspendThread($h[$id]); $ok = [PB]::GetThreadContext($h[$id], $ctx)
    $rets = ''; $libs = ''; $esp = 0; $ebp = 0
    if ($ok) {
      $esp = [BitConverter]::ToUInt32($ctx, 0xc4); $ebp = [BitConverter]::ToUInt32($ctx, 0xb4)
      $b = [PB]::Read($hp, [int64]$esp, $StackBytes)
      if ($b -ne $null) {
        $rets = [PB]::Rets($b, 0x401000, 0x840000, 48); $libs = [PB]::Libs($b, $lb, $ls, $ln, 16)
        if ($s -eq 0 -or $s -eq [int]($Samples / 2)) { if ($cpu[$id] -gt 100) { $bb = [PB]::Read($hp, [int64]$esp, 0x4000); if ($bb) { [IO.File]::WriteAllBytes("$OutDir\stack_${id}_$s.bin", $bb) } } }
      }
    }
    [void][PB]::ResumeThread($h[$id])
    if ($ok) { $wt.WriteLine($s.ToString() + "`t" + $sw.ElapsedMilliseconds + "`t" + $id + "`t" + $cpu[$id] + "`t" + $st[$id] + "`t" + $wr[$id] + "`t" + $esp.ToString('x8') + "`t" + $ebp.ToString('x8') + "`t" + $rets + "`t" + $libs) }
  }
  if ($DataEvery -gt 0 -and ($s % $DataEvery) -eq 0) { $d = [PB]::Read($hp, $dataBase, $dataSize); if ($d) { [IO.File]::WriteAllBytes(("{0}\data_{1:D3}.bin" -f $OutDir, $s), $d) } }
  $wt.Flush(); $wp.Flush(); Start-Sleep -Milliseconds $IntervalMs
}
$wt.Close(); $wp.Close(); "campioni $s thread $($h.Count) -> $OutDir"
