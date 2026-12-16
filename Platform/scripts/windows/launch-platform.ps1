param([switch]$NoBrowser, [switch]$NonInteractive)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new()
$OutputEncoding = [Console]::OutputEncoding
$mutex = [Threading.Mutex]::new($false, 'Local\NS3BellhopDesktopLaunch')
$ownsMutex = $false
$exitCode = 0
$logPath = Join-Path $PSScriptRoot 'last-start.log'

try {
    try { $ownsMutex = $mutex.WaitOne(0) }
    catch [Threading.AbandonedMutexException] { $ownsMutex = $true }
    if (-not $ownsMutex) {
        Write-Host '系统正在启动，请等待先前的启动窗口完成。'
        exit 0
    }
    Set-Content -LiteralPath $logPath -Value (Get-Date -Format o) -Encoding UTF8
    $config = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'config.json') -Encoding UTF8 | ConvertFrom-Json
    foreach ($field in @('Distribution', 'LinuxUser', 'RepositoryRoot')) {
        if ([string]::IsNullOrWhiteSpace($config.$field)) { throw "启动配置缺少 $field。" }
    }
    $wsl = Join-Path $env:SystemRoot 'System32\wsl.exe'
    $env:WSL_UTF8 = '1'
    $entry = $config.RepositoryRoot.TrimEnd('/') + '/Platform/scripts/desktop_start.sh'
    $host.UI.RawUI.WindowTitle = 'NS3-BELLHOP 水声仿真平台'
    Write-Host '正在启动水声仿真平台，请稍候……' -ForegroundColor Cyan
    Write-Host '系统就绪后将自动打开浏览器。'

    # Do not send native stderr to PowerShell's terminating-error handler:
    # wsl.exe's exit code is the authoritative startup result.
    $ErrorActionPreference = 'Continue'
    $output = @(& $wsl --distribution $config.Distribution --user $config.LinuxUser --exec /bin/bash $entry 2>&1 | ForEach-Object {
        $line = $_.ToString()
        Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
        $line
    })
    $wslExit = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($wslExit -ne 0) {
        $output | Select-Object -Last 12 | ForEach-Object { Write-Host $_ }
        throw "启动未完成（退出码 $wslExit），请查看上方提示。"
    }

    $urlLine = @($output | Where-Object { $_ -match '^PLATFORM_DESKTOP_URL=http://127\.0\.0\.1:[0-9]+$' })
    $readyLine = @($output | Where-Object { $_ -match '^PLATFORM_DESKTOP_READY=http://127\.0\.0\.1:[0-9]+/ready$' })
    if ($urlLine.Count -ne 1 -or $readyLine.Count -ne 1) { throw '未收到系统就绪确认，请检查启动日志。' }
    $url = $urlLine[0].Substring('PLATFORM_DESKTOP_URL='.Length)
    $readyUrl = $readyLine[0].Substring('PLATFORM_DESKTOP_READY='.Length)

    # Verify Windows -> WSL forwarding before opening the user's browser.
    $reachable = $false
    for ($attempt = 0; $attempt -lt 15; $attempt++) {
        try {
            $status = Invoke-RestMethod -Uri $readyUrl -TimeoutSec 2
            $page = Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 2
            if ($status.status -eq 'ready' -and $page.Content -match 'id="root"') { $reachable = $true; break }
        } catch { }
        Start-Sleep -Milliseconds 500
    }
    if (-not $reachable) { throw "服务已启动，但 Windows 暂时无法访问 $url。请检查 WSL 本机网络连接后重试。" }
    if (-not $NoBrowser) { Start-Process $url }
    Write-Host "系统已就绪：$url" -ForegroundColor Green
    Add-Content -LiteralPath $logPath -Value "READY $url" -Encoding UTF8
} catch {
    $exitCode = 1
    Write-Host $_.Exception.Message -ForegroundColor Red
    Add-Content -LiteralPath $logPath -Value $_.Exception.ToString() -Encoding UTF8 -ErrorAction SilentlyContinue
    Write-Host "启动日志：$logPath"
    if (-not $NonInteractive) { [void](Read-Host '按回车关闭窗口') }
} finally {
    if ($ownsMutex) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
exit $exitCode
