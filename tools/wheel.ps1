<#
  wheel.ps1 - rullehjul i et MSFS-vindu (eller annet vindu).

  Bakgrunn: msfs-ui.ps1 har ingen scroll, og gui-ui.ps1 sin -Scroll virker ikke.
  Denne bruker SendInput/mouse_event direkte, som MSFS responderer paa.

  Bruk:
    .\wheel.ps1 -X 1500 -Y 700 -Notches 5          # rull ned 5 hakk
    .\wheel.ps1 -X 1500 -Y 700 -Notches -5 -TitleMatch 'Nimay'
#>
param(
    [int]$X = 1280,
    [int]$Y = 720,
    [int]$Notches = 3,
    [string]$ProcessName = 'FlightSimulator2024',
    [string]$TitleMatch = '',
    [int]$DelayMs = 400
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Wheel {
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, int d, IntPtr e);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  public struct RECT { public int Left, Top, Right, Bottom; }
  public const uint WHEEL = 0x0800;
  public static void Scroll(int x, int y, int notches) {
    SetCursorPos(x, y);
    System.Threading.Thread.Sleep(120);
    // Ett hakk = 120 enheter. Negativt = nedover.
    mouse_event(WHEEL, 0, 0, notches * 120, IntPtr.Zero);
  }
}
"@

$proc = $null
if ($TitleMatch) {
    $proc = Get-Process | Where-Object { $_.MainWindowTitle -match $TitleMatch } | Select-Object -First 1
} else {
    $proc = Get-Process -Name $ProcessName -ErrorAction SilentlyContinue | Sort-Object StartTime -Descending | Select-Object -First 1
}
if (-not $proc) { Write-Error "Fant ikke vinduet"; exit 1 }

$h = $proc.MainWindowHandle
[Wheel]::SetForegroundWindow($h) | Out-Null
Start-Sleep -Milliseconds 400

$r = New-Object Wheel+RECT
[Wheel]::GetWindowRect($h, [ref]$r) | Out-Null
$sx = $r.Left + $X
$sy = $r.Top + $Y
[Wheel]::Scroll($sx, $sy, $Notches)
Start-Sleep -Milliseconds $DelayMs
Write-Output "Rullet $Notches hakk ved $sx,$sy"
