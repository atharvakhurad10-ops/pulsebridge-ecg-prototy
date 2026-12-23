$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$BackendPidFile = Join-Path $Root '.pulsebridge-backend.pid'
$FrontendPidFile = Join-Path $Root '.pulsebridge-frontend.pid'

try {
    $Sessions = Invoke-RestMethod -Uri 'http://127.0.0.1:8003/api/v1/devices/ecg-device-01/sessions?limit=1' -TimeoutSec 3
    if ($Sessions.items.Count -gt 0 -and $Sessions.items[0].status -eq 'recording') {
        Write-Warning 'An ECG session is still recording. Remove one electrode, wait for Patient history to show Completed, then run this stop command again. This closes the session cleanly and keeps the saved data.'
        exit 1
    }
} catch { }

$Database = Join-Path $Root 'backend\ecg-dev.sqlite3'
if (Test-Path -LiteralPath $Database) {
    $BackupFolder = Join-Path $Root 'backups'
    New-Item -ItemType Directory -Force -Path $BackupFolder | Out-Null
    $Backup = Join-Path $BackupFolder ("ecg-dev-{0}.sqlite3" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
    $BackupCode = "import sqlite3; sqlite3.connect(r'$Database').backup(sqlite3.connect(r'$Backup'))"
    & python -c $BackupCode
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $Backup)) {
        throw 'Database backup failed; services were left running.'
    }
    Write-Host "Database backup created: $Backup"
}

$StoppedAny = $false
foreach ($Entry in @(
    @{ File = $FrontendPidFile; Expected = 'vite.js' },
    @{ File = $BackendPidFile; Expected = 'app.main:app' }
)) {
    if (-not (Test-Path -LiteralPath $Entry.File)) { continue }
    $RawId = (Get-Content -LiteralPath $Entry.File -Raw).Trim()
    $ProcessId = 0
    if (-not [int]::TryParse($RawId, [ref]$ProcessId)) {
        Remove-Item -LiteralPath $Entry.File -Force
        continue
    }
    $ProcessInfo = Get-CimInstance Win32_Process -Filter "ProcessId=$ProcessId" -ErrorAction SilentlyContinue
    if ($ProcessInfo -and $ProcessInfo.CommandLine -like "*$($Entry.Expected)*") {
        Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
        $StoppedAny = $true
    }
    Remove-Item -LiteralPath $Entry.File -Force
}

if ($StoppedAny) {
    Write-Host 'PulseBridge services stopped. Saved ECG data remains in backend\ecg-dev.sqlite3.' -ForegroundColor Green
} else {
    Write-Host 'No PulseBridge services started by the launcher were running. Saved ECG data is unchanged.' -ForegroundColor Yellow
}
