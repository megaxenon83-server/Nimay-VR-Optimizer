<#
  nvapp-ui.ps1 - styrer NVIDIA App-vinduet (CEF).

  Vinduet ligger bak andre alltid-oaverst-vinduer, saa vi setter det midlertidig
  oeverst mens vi klikker, og bruker PrintWindow for bilder.

  Bruk:
    .\nvapp-ui.ps1 -Capture out.png
    .\nvapp-ui.ps1 -Click 50,185
    .\nvapp-ui.ps1 -Scroll -300
#>
param(
    [string]$Capture,
    [string]$Click,
    [int]$Clicks = 1,
    [int]$DelayMs = 1500,
    [int]$Scroll = 0
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public class NvUi {
  public delegate bool EnumProc(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr p);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowTextW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetClassNameW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, IntPtr e);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  public struct RECT { public int Left, Top, Right, Bottom; }
  public const uint LEFTDOWN=0x0002, LEFTUP=0x0004, WHEEL=0x0800;
  public static readonly IntPtr TOPMOST = new IntPtr(-1);
  public static readonly IntPtr NOTOPMOST = new IntPtr(-2);
  public static IntPtr App() {
    IntPtr best = IntPtr.Zero;
    EnumWindows((h,p) => {
      if(!IsWindowVisible(h)) return true;
      var cn = new StringBuilder(256); GetClassNameW(h, cn, 256);
      var tt = new StringBuilder(256); GetWindowTextW(h, tt, 256);
      if(cn.ToString() == "CEFCLIENT" && tt.ToString().IndexOf("NVIDIA", StringComparison.OrdinalIgnoreCase) >= 0) { best = h; return false; }
      return true;
    }, IntPtr.Zero);
    return best;
  }
  public static void Click(int x, int y) {
    SetCursorPos(x,y); System.Threading.Thread.Sleep(150);
    mouse_event(LEFTDOWN,0,0,0,IntPtr.Zero); System.Threading.Thread.Sleep(80);
    mouse_event(LEFTUP,0,0,0,IntPtr.Zero);
  }
  public static void Wheel(int delta) {
    mouse_event(WHEEL, 0, 0, unchecked((uint)delta), IntPtr.Zero);
  }
}
"@

$h = [NvUi]::App()
if ($h -eq [IntPtr]::Zero) { Write-Error "Fant ikke NVIDIA App-vinduet"; exit 1 }
$r = New-Object NvUi+RECT
[NvUi]::GetWindowRect($h, [ref]$r) | Out-Null
$w = $r.Right - $r.Left; $hh = $r.Bottom - $r.Top

$restore = $false
if ($Click -or $Scroll -ne 0) {
    [NvUi]::SetWindowPos($h, [NvUi]::TOPMOST, 0,0,0,0, 0x0001 -bor 0x0002) | Out-Null
    [NvUi]::SetForegroundWindow($h) | Out-Null
    $restore = $true
    Start-Sleep -Milliseconds 700
}

if ($Click) {
    $parts = $Click -split ','
    $x = $r.Left + [int]$parts[0]; $y = $r.Top + [int]$parts[1]
    # Forste klikk aktiverer vinduet. Deretter N klikk (0 = bare aktiveringsklikket).
    [NvUi]::Click($x, $y)
    Start-Sleep -Milliseconds 350
    for ($i = 0; $i -lt $Clicks; $i++) { [NvUi]::Click($x, $y); Start-Sleep -Milliseconds 280 }
    Write-Output "Klikket paa $x,$y (ekstra klikk: $Clicks)"
    Start-Sleep -Milliseconds $DelayMs
}

if ($Scroll -ne 0) {
    [NvUi]::SetCursorPos($r.Left + [int]($w/2), $r.Top + [int]($hh/2)) | Out-Null
    Start-Sleep -Milliseconds 200
    $steps = [Math]::Abs($Scroll) / 120
    for ($i = 0; $i -lt $steps; $i++) { [NvUi]::Wheel([Math]::Sign($Scroll) * 120); Start-Sleep -Milliseconds 90 }
    Write-Output "Rullet $Scroll"
    Start-Sleep -Milliseconds $DelayMs
}

if ($Capture) {
    $bmp = New-Object System.Drawing.Bitmap $w, $hh
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc(); $ok = [NvUi]::PrintWindow($h, $hdc, 2); $g.ReleaseHdc($hdc); $g.Dispose()
    $dir = Split-Path $Capture -Parent
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    $bmp.Save($Capture, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
    Write-Output "Lagret $Capture ($((Get-Item $Capture).Length) bytes, ${w}x${hh})"
}

if ($restore) { [NvUi]::SetWindowPos($h, [NvUi]::NOTOPMOST, 0,0,0,0, 0x0001 -bor 0x0002) | Out-Null }
