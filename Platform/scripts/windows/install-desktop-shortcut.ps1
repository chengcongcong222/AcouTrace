param(
    [Parameter(Mandatory = $true)][string]$Distribution,
    [Parameter(Mandatory = $true)][string]$LinuxUser,
    [Parameter(Mandatory = $true)][string]$RepositoryRoot
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new()
if (-not $RepositoryRoot.StartsWith('/') -or $RepositoryRoot.Contains('"')) {
    throw 'RepositoryRoot 必须是 WSL 内的绝对项目路径。'
}
$installRoot = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'NS3-BELLHOP\Launcher'
$desktop = [Environment]::GetFolderPath('Desktop')
$name = 'NS3-BELLHOP 水声仿真平台'
[void](New-Item -ItemType Directory -Force -Path $installRoot)
# UTF-8 BOM keeps Windows PowerShell 5.1 Chinese text readable.
$launcher = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'launch-platform.ps1') -Encoding UTF8
Set-Content -LiteralPath (Join-Path $installRoot 'launch-platform.ps1') -Value $launcher -Encoding UTF8
@{ Distribution = $Distribution; LinuxUser = $LinuxUser; RepositoryRoot = $RepositoryRoot.TrimEnd('/') } |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $installRoot 'config.json') -Encoding UTF8

# A small local icon; no downloads, external drawing tools or service assets.
Add-Type -AssemblyName System.Drawing
$bitmap = [Drawing.Bitmap]::new(256, 256)
$graphics = [Drawing.Graphics]::FromImage($bitmap)
$graphics.SmoothingMode = [Drawing.Drawing2D.SmoothingMode]::AntiAlias
$graphics.Clear([Drawing.Color]::Transparent)
$background = [Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(222, 241, 252))
$foreground = [Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(17, 66, 101))
$pen = [Drawing.Pen]::new([Drawing.Color]::FromArgb(20, 148, 179), 8)
$font = [Drawing.Font]::new('Segoe UI', 75, [Drawing.FontStyle]::Bold, [Drawing.GraphicsUnit]::Pixel)
$shape = [Drawing.Drawing2D.GraphicsPath]::new()
$shape.AddArc(8, 8, 64, 64, 180, 90)
$shape.AddArc(184, 8, 64, 64, 270, 90)
$shape.AddArc(184, 184, 64, 64, 0, 90)
$shape.AddArc(8, 184, 64, 64, 90, 90)
$shape.CloseFigure()
$graphics.FillPath($background, $shape)
$graphics.DrawString('N3', $font, $foreground, 53, 47)
$graphics.DrawArc($pen, 45, 134, 166, 65, 20, 140)
$graphics.DrawArc($pen, 70, 145, 116, 40, 20, 140)
$png = [IO.MemoryStream]::new()
$bitmap.Save($png, [Drawing.Imaging.ImageFormat]::Png)
$bytes = $png.ToArray()
$iconPath = Join-Path $installRoot 'platform.ico'
$writer = [IO.BinaryWriter]::new([IO.File]::Create($iconPath))
try {
    # ICO directory: one 256 x 256 PNG image at offset 22.
    $writer.Write([uint16]0); $writer.Write([uint16]1); $writer.Write([uint16]1)
    $writer.Write([byte]0); $writer.Write([byte]0); $writer.Write([byte]0); $writer.Write([byte]0)
    $writer.Write([uint16]1); $writer.Write([uint16]32)
    $writer.Write([uint32]$bytes.Length); $writer.Write([uint32]22); $writer.Write($bytes)
} finally {
    $writer.Dispose(); $png.Dispose(); $font.Dispose(); $pen.Dispose()
    $background.Dispose(); $foreground.Dispose(); $shape.Dispose(); $graphics.Dispose(); $bitmap.Dispose()
}
$shell = New-Object -ComObject WScript.Shell
$shortcutPath = Join-Path $desktop ($name + '.lnk')
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$shortcut.Arguments = '-NoLogo -NoProfile -ExecutionPolicy Bypass -File "' + (Join-Path $installRoot 'launch-platform.ps1') + '"'
$shortcut.WorkingDirectory = $installRoot
$shortcut.IconLocation = "$iconPath,0"
$shortcut.Description = '启动水声仿真平台并打开网页；已运行时直接打开。'
$shortcut.WindowStyle = 1
$shortcut.Save()
[pscustomobject]@{ Shortcut = $shortcutPath; Launcher = $installRoot; Distribution = $Distribution; RepositoryRoot = $RepositoryRoot } | ConvertTo-Json
