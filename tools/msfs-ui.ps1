<#
  msfs-ui.ps1 - minimal UI-automatisering for MSFS 2024.

  Bruk:
    .\msfs-ui.ps1 -Capture out.png
    .\msfs-ui.ps1 -Click 2290,1302
    .\msfs-ui.ps1 -Key "^{TAB}"
    .\msfs-ui.ps1 -Focus
#>
param(
    [string]$ProcessName = 'FlightSimulator2024',
    [string]$Capture,
    [string]$Click,
    [string]$Key,
    [switch]$Focus,
    [int]$Clicks = 1,
    [int]$DelayMs = 900
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing, System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Ui {
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, IntPtr e);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int n);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
  [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint a, uint b, bool attach);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  public struct RECT { public int Left, Top, Right, Bottom; }
  public const uint LEFTDOWN = 0x0002, LEFTUP = 0x0004;

  public static bool ForceFocus(IntPtr h) {
    ShowWindow(h, 9);
    IntPtr fg = GetForegroundWindow();
    uint fgPid;
    uint fgThread = GetWindowThreadProcessId(fg, out fgPid);
    uint myThread = GetCurrentThreadId();
    bool attached = false;
    if (fgThread != myThread) { attached = AttachThreadInput(myThread, fgThread, true); }
    SetForegroundWindow(h);
    BringWindowToTop(h);
    if (attached) { AttachThreadInput(myThread, fgThread, false); }
    return GetForegroundWindow() == h;
  }

  public static void ClickOnce(int x, int y) {
    SetCursorPos(x, y);
    System.Threading.Thread.Sleep(160);
    mouse_event(LEFTDOWN, 0, 0, 0, IntPtr.Zero);
    System.Threading.Thread.Sleep(70);
    mouse_event(LEFTUP, 0, 0, 0, IntPtr.Zero);
  }
}
"@

$p = Get-Process -Name $ProcessName -ErrorAction SilentlyContinue | Sort-Object StartTime -Descending | Select-Object -First 1
if (-not $p) { Write-Error "Prosessen $ProcessName kjorer ikke"; exit 1 }
$p.Refresh()
$h = $p.MainWindowHandle
if ($h -eq [IntPtr]::Zero) { Write-Error "Ingen hovedvindu"; exit 2 }

if ($Focus -or $Click -or $Key) {
    $got = [Ui]::ForceFocus($h)
    Write-Output "Fokus: $got (vindu er foreground: $([Ui]::GetForegroundWindow() -eq $h))"
    Start-Sleep -Milliseconds 700
}

if ($Click) {
    $parts = $Click -split ','
    $x = [int]$parts[0]; $y = [int]$parts[1]
    $r = New-Object Ui+RECT
    [Ui]::GetWindowRect($h, [ref]$r) | Out-Null
    $sx = $r.Left + $x
    $sy = $r.Top + $y
    # Forste klikk aktiverer vinduet; deretter N klikk paa knappen
    [Ui]::ClickOnce($sx, $sy)
    Start-Sleep -Milliseconds 300
    for ($i = 0; $i -lt [Math]::Max(1, $Clicks); $i++) {
        [Ui]::ClickOnce($sx, $sy)
        Start-Sleep -Milliseconds 250
    }
    Write-Output "Klikket $([Math]::Max(1,$Clicks))x paa $sx,$sy (vindu $($r.Left),$($r.Top))"
    Start-Sleep -Milliseconds $DelayMs
}

if ($Key) {
    [System.Windows.Forms.SendKeys]::SendWait($Key)
    Write-Output "Sendte tast: $Key"
    Start-Sleep -Milliseconds $DelayMs
}

if ($Capture) {
    $r = New-Object Ui+RECT
    [Ui]::GetWindowRect($h, [ref]$r) | Out-Null
    $w = $r.Right - $r.Left; $hh = $r.Bottom - $r.Top
    $bmp = New-Object System.Drawing.Bitmap $w, $hh
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    $ok = [Ui]::PrintWindow($h, $hdc, 2)
    $g.ReleaseHdc($hdc); $g.Dispose()
    $dir = Split-Path $Capture -Parent
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    $bmp.Save($Capture, [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    Write-Output "Lagret $Capture ($((Get-Item $Capture).Length) bytes, $w x $hh, PrintWindow=$ok)"
}
