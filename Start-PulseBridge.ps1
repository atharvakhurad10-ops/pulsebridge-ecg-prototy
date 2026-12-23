$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$Logs = Join-Path $Root 'logs'
$BackendUrl = 'http://127.0.0.1:8003'
$FrontendUrl = 'http://127.0.0.1:5173/'
$BackendPidFile = Join-Path $Root '.pulsebridge-backend.pid'
$FrontendPidFile = Join-Path $Root '.pulsebridge-frontend.pid'

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw 'Python was not found. Install Python 3 and make sure Add Python to PATH is enabled.'
}
if (-not (Get-Command node.exe -ErrorAction SilentlyContinue)) {
    throw 'Node.js was not found. Install Node.js LTS and reopen PowerShell.'
}
if (-not (Test-Path (Join-Path $Backend '.env'))) {
    Copy-Item (Join-Path $Backend '.env.example') (Join-Path $Backend '.env')
    Write-Warning 'Created backend\.env from the example. Review AI provider settings if you want AI chat.'
}

New-Item -ItemType Directory -Force -Path $Logs | Out-Null
$EmptyInput = Join-Path $Logs 'empty-input.txt'
if (-not (Test-Path -LiteralPath $EmptyInput)) { Set-Content -LiteralPath $EmptyInput -Value '' }
$SystemPython = (Get-Command python).Source
$Python = Join-Path $Backend '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) {
    & $SystemPython -m venv (Join-Path $Backend '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the backend Python environment.' }
}
$PythonCheck = & $Python -c 'import fastapi,uvicorn,pydantic,dotenv' 2>$null
if ($LASTEXITCODE -ne 0) {
    & $Python -m pip install -r (Join-Path $Backend 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Could not install backend requirements.' }
}
$Node = (Get-Command node.exe).Source
$Npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue)
if (-not (Test-Path (Join-Path $Frontend 'node_modules\vite\bin\vite.js'))) {
    if (-not $Npm) { throw 'npm was not found. Install Node.js LTS.' }
    Push-Location $Frontend
    try { & $Npm.Source ci; if ($LASTEXITCODE -ne 0) { throw 'npm ci failed.' } }
    finally { Pop-Location }
}

$BackendReady = $false
try {
    $Health = Invoke-RestMethod -Uri "$BackendUrl/api/v1/health" -TimeoutSec 3
    $BackendReady = ($Health.api -eq 'available' -and $Health.database -eq 'connected')
} catch { $BackendReady = $false }

if (-not $BackendReady) {
    # Enable only this local backend process for the ESP32 TCP adapter.
    $env:TCP_INGEST_ENABLED = 'true'
    $env:TCP_BIND_HOST = '0.0.0.0'
    $env:TCP_PORT = '8080'
    $env:DEVICE_ID = 'ecg-device-01'
    $BackendProc = Start-Process -FilePath $Python `
        -ArgumentList @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8003') `
        -WorkingDirectory $Backend -WindowStyle Hidden -PassThru `
        -RedirectStandardInput $EmptyInput `
        -RedirectStandardOutput (Join-Path $Logs 'backend.log') `
        -RedirectStandardError (Join-Path $Logs 'backend-error.log')
    Set-Content -LiteralPath $BackendPidFile -Value $BackendProc.Id -NoNewline
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        Start-Sleep -Seconds 1
        try {
            $Health = Invoke-RestMethod -Uri "$BackendUrl/api/v1/health" -TimeoutSec 2
            if ($Health.api -eq 'available' -and $Health.database -eq 'connected') { $BackendReady = $true; break }
        } catch { }
    }
    if (-not $BackendReady) { throw "Backend did not start. Check $Logs\backend-error.log" }
}
Add-Content -LiteralPath (Join-Path $Logs 'launcher.log') -Value 'Backend ready.'

$FrontendReady = $false
try {
    $Client = New-Object System.Net.Sockets.TcpClient
    $Client.Connect('127.0.0.1', 5173)
    $FrontendReady = $Client.Connected
    $Client.Close()
} catch { $FrontendReady = $false }

if (-not $FrontendReady) {
    $Vite = Join-Path $Frontend 'node_modules\vite\bin\vite.js'
    $FrontendProc = Start-Process -FilePath $Node `
        -ArgumentList @($Vite,'--host','127.0.0.1','--port','5173','--strictPort') `
        -WorkingDirectory $Frontend -WindowStyle Hidden -PassThru `
        -RedirectStandardInput $EmptyInput `
        -RedirectStandardOutput (Join-Path $Logs 'frontend.log') `
        -RedirectStandardError (Join-Path $Logs 'frontend-error.log')
    Set-Content -LiteralPath $FrontendPidFile -Value $FrontendProc.Id -NoNewline
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        Start-Sleep -Seconds 1
        try {
            $Client = New-Object System.Net.Sockets.TcpClient
            $Client.Connect('127.0.0.1', 5173)
            $FrontendReady = $Client.Connected
            $Client.Close()
            if ($FrontendReady) { break }
        } catch { }
    }
    if (-not $FrontendReady) { throw "Dashboard did not start. Check $Logs\frontend-error.log" }
}
Add-Content -LiteralPath (Join-Path $Logs 'launcher.log') -Value 'Frontend ready.'

$FirmwareSecrets = Join-Path $Root 'hardware\secrets.h'
if (-not (Test-Path -LiteralPath $FirmwareSecrets)) {
    $FirmwareSecrets = Join-Path $Root 'hardware\secrets.example.h'
}
if (Test-Path $FirmwareSecrets) {
    $SecretsText = Get-Content -LiteralPath $FirmwareSecrets -Raw
    $Match = [regex]::Match($SecretsText, '#define\s+ECG_SERVER_IP\s+"([^"]+)"')
    if ($Match.Success) {
        $ExpectedIp = $Match.Groups[1].Value
        $LocalIps = @(Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred -ErrorAction SilentlyContinue |
            Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' } |
            ForEach-Object { $_.IPAddress })
        if ($ExpectedIp -notin $LocalIps) {
            Write-Warning "ESP32 firmware targets $ExpectedIp, while this laptop currently has: $($LocalIps -join ', '). Join the configured Wi-Fi/hotspot. If its address changed, update PYTHON_SERVER_IP in hardware\ESP32_ECG_WebStream_Fixed.ino and upload the sketch again."
        }
    }
}
Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public static class PulseBridgeShell { [DllImport("shell32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr ShellExecute(IntPtr hwnd, string operation, string file, string parameters, string directory, int showCommand); }'
[PulseBridgeShell]::ShellExecute([IntPtr]::Zero, 'open', $FrontendUrl, $null, $Root, 1) | Out-Null
Write-Host 'PulseBridge is open in your browser.' -ForegroundColor Green
Write-Host "Persistent recordings: $(Join-Path $Backend 'ecg-dev.sqlite3')"
Write-Host "Logs: $Logs"
Write-Host 'To stop the app later, run .\Stop-PulseBridge.ps1. The database is kept.'
