param([switch]$Admin, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts\env.ps1')
. (Join-Path $PSScriptRoot 'scripts\web-lifecycle.ps1')
$url = "http://127.0.0.1:$($env:PORT)"
$sha = [Security.Cryptography.SHA256]::Create()
try { $lockName = 'Local\TechGuys-' + ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes("$appRoot|$env:PORT")))).Replace('-','').Substring(0,24) } finally { $sha.Dispose() }
$mutex = [Threading.Mutex]::new($false, $lockName)
$locked = $false
try {
    try { $locked = $mutex.WaitOne(10000) } catch [Threading.AbandonedMutexException] { $locked = $true }
    if (-not $locked) { throw '另一个启动请求正在进行，请稍后重试。' }
    if (-not (Test-TechWebReady $url)) {
        $stamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfff')
        $entry = Join-Path $appRoot 'web\dist\output\server\index.mjs'
        if (-not (Test-Path -LiteralPath $entry)) { throw '缺少生产构建，请先运行 setup.ps1。' }
        # Redirect output and create a separate hidden process. The launcher must
        # not own its lifetime: closing this window must not stop the website.
        $server = Start-Process -FilePath (Get-Command node).Source -ArgumentList @('"' + $entry + '"') -WorkingDirectory (Join-Path $appRoot 'web') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $appRoot "logs\web-$stamp.log") -RedirectStandardError (Join-Path $appRoot "logs\web-$stamp.err.log") -PassThru
        $ready = $false
        for ($attempt=0; $attempt -lt 30; $attempt++) {
            if ($server.HasExited) { throw "服务启动失败。可能是4320端口被其他程序占用；请查看 logs\web-$stamp.err.log。" }
            if (Test-TechWebReady $url) { $ready=$true; break }
            Start-Sleep -Milliseconds 250
        }
        # Record only after health is confirmed; never overwrite an existing
        # owner's PID with a failed duplicate startup.
        if (-not $ready) {
            $server.Refresh()
            if (-not $server.HasExited) { Stop-Process -Id $server.Id }
            throw '服务启动超时；请查看本次日志后重新启动。'
        }
        $metadata = Join-Path $appRoot 'data\web-server.json'
        @{pid=$server.Id;start_ticks=$server.StartTime.ToUniversalTime().Ticks;app_root=$appRoot} | ConvertTo-Json | Set-Content -LiteralPath "$metadata.partial" -Encoding UTF8
        Move-Item -LiteralPath "$metadata.partial" -Destination $metadata -Force
    }
} finally {
    if ($locked) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
$openUrl = "$url/"
if ($Admin) {
    # Existing local authentication flow, no new credentials or permissions.
    $null = Invoke-RestMethod "$url/api/admin/session" -TimeoutSec 5
    $localKey = (Get-Content -LiteralPath (Join-Path $appRoot 'data\operations\admin-key.txt') -Raw).Trim()
    $openUrl = "$url/admin#access=$localKey"
}
if (-not $NoBrowser) { Start-Process $openUrl }
Write-Output "Tech-guys已在后台运行：$url/"
Write-Output '可以关闭此窗口。需要停止时请运行“停止网站.cmd”。电脑重启后请运行“启动网站.cmd”。'
