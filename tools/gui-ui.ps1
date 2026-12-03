<#
  gui-ui.ps1 - generisk UI-automatisering for vanlige Windows-vinduer.

  Løser at DeepSeek-vinduet ligger som "alltid øverst": vi setter målvinduet
  midlertidig øverst mens vi klikker eller tar bilde.

  Bruk:
    .\gui-ui.ps1 -TitleMatch 'OptiShade' -Capture out.png
    .\gui-ui.ps1 -TitleMatch 'OptiShade' -Click 400,300
    .\gui-ui.ps1 -TitleMatch 'OptiShade' -Key '{TAB}'
#>
param(
    [string]$TitleMatch,
    [string]$ProcessName,
    [string]$Capture,
    [string]$Click,
    [string]$Key,
    [int]$Clicks = 0,
    [int]$Scroll = 0,
    [int]$DelayMs = 1500
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing, System.Windows.Forms
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public class GuiUi {
  public delegate bool EnumProc(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr p);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowTextW(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
  [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint a, uint b, bool c);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, IntPtr e);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  public struct RECT { public int Left, Top, Right, Bottom; }
  public const uint LEFTDOWN=0x0002, LEFTUP=0x0004, WHEEL=0x0800;
  public static readonly IntPtr TOPMOST = new IntPtr(-1);
  public static readonly IntPtr NOTOPMOST = new IntPtr(-2);

  public static IntPtr Find(string needle) {
    IntPtr best = IntPtr.Zero; int area = 0;
    EnumWindows((h,p) => {
      if(!IsWindowVisible(h)) return true;
      var sb = new StringBuilder(512); GetWindowTextW(h, sb, 512);
      if(sb.ToString().IndexOf(needle, StringComparison.OrdinalIgnoreCase) < 0) return true;
      RECT r; GetWindowRect(h, out r);
      int a = (r.Right-r.Left)*(r.Bottom-r.Top);
      if(a > area && (r.Right-r.Left) > 150) { area=a; best=h; }
      return true;
    }, IntPtr.Zero);
    return best;
  }
  public static void Focus(IntPtr h) {
    IntPtr fg = GetForegroundWindow(); uint p; uint ft = GetWindowThreadProcessId(fg, out p);
    uint mt = GetCurrentThreadId(); bool att=false;
    if(ft != mt) att = AttachThreadInput(mt, ft, true);
    SetForegroundWindow(h); BringWindowToTop(h);
    if(att) AttachThreadInput(mt, ft, false);
  }
  public static void ClickAt(int x, int y) {
    SetCursorPos(x,y); System.Threading.Thread.Sleep(140);
    mouse_event(LEFTDOWN,0,0,0,IntPtr.Zero); System.Threading.Thread.Sleep(80);
    mouse_event(LEFTUP,0,0,0,IntPtr.Zero);
  }
  public static void Wheel(int delta) {
    mouse_event(WHEEL, 0, 0, unchecked((uint)delta), IntPtr.Zero);
  }
}
"@

$h = [IntPtr]::Zero
if ($ProcessName) {
    $p = Get-Process -Name $ProcessName -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($p) { $p.Refresh(); $h = $p.MainWindowHandle }
}
if ($h -eq [IntPtr]::Zero -and $TitleMatch) { $h = [GuiUi]::Find($TitleMatch) }
if ($h -eq [IntPtr]::Zero) { Write-Error "Fant ikke vindu (tittel='$TitleMatch' prosess='$ProcessName')"; exit 1 }

$r = New-Object GuiUi+RECT
[GuiUi]::GetWindowRect($h, [ref]$r) | Out-Null
$w = $r.Right-$r.Left; $hh = $r.Bottom-$r.Top
$sb = New-Object System.Text.StringBuilder 512
[GuiUi]::GetWindowTextW($h, $sb, 512) | Out-Null
Write-Output "Vindu: '$($sb.ToString())' ${w}x${hh} ved ($($r.Left),$($r.Top))"

$restore = $false
if ($Click -or $Key -or $Scroll -ne 0) {
    [GuiUi]::SetWindowPos($h, [GuiUi]::TOPMOST, 0,0,0,0, 0x0001 -bor 0x0002) | Out-Null
    [GuiUi]::Focus($h)
    $restore = $true
    Start-Sleep -Milliseconds 700
}

if ($Click) {
    $parts = $Click -split ','
    $x = $r.Left + [int]$parts[0]; $y = $r.Top + [int]$parts[1]
    [GuiUi]::ClickAt($x, $y)
    Start-Sleep -Milliseconds 350
    for ($i=0; $i -lt $Clicks; $i++) { [GuiUi]::ClickAt($x, $y); Start-Sleep -Milliseconds 280 }
    Write-Output "Klikket paa $x,$y (ekstra: $Clicks)"
    Start-Sleep -Milliseconds $DelayMs
}

if ($Scroll -ne 0) {
    $scx = if ($Click) { $r.Left + [int]($Click -split ',')[0] } else { $r.Left + [int]($w/2) }
    $scy = if ($Click) { $r.Top + [int]($Click -split ',')[1] } else { $r.Top + [int]($hh/2) }
    [GuiUi]::SetCursorPos($scx, $scy) | Out-Null
    Start-Sleep -Milliseconds 250
    $steps = [Math]::Max(1, [Math]::Abs($Scroll) / 120)
    for ($i = 0; $i -lt $steps; $i++) {
        [GuiUi]::Wheel([Math]::Sign($Scroll) * 120)
        Start-Sleep -Milliseconds 90
    }
    Write-Output "Rullet $Scroll ved $scx,$scy"
    Start-Sleep -Milliseconds $DelayMs
}

if ($Key) {
    [System.Windows.Forms.SendKeys]::SendWait($Key)
    Write-Output "Sendte tast: $Key"
    Start-Sleep -Milliseconds $DelayMs
}

if ($Capture) {
    $bmp = New-Object System.Drawing.Bitmap $w, $hh
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc(); $ok = [GuiUi]::PrintWindow($h, $hdc, 2); $g.ReleaseHdc($hdc); $g.Dispose()
    $dir = Split-Path $Capture -Parent
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    $bmp.Save($Capture, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
    Write-Output "Lagret $Capture ($((Get-Item $Capture).Length) bytes, PrintWindow=$ok)"
}

if ($restore) { [GuiUi]::SetWindowPos($h, [GuiUi]::NOTOPMOST, 0,0,0,0, 0x0001 -bor 0x0002) | Out-Null }
