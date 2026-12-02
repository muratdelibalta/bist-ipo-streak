# Watchdog for ONE OCR worker on the GPU (29 November 2026).
# Parallel GPU OCR hung the display driver on this PC and it reset three times (14:33-14:50). The user then allowed a
# single GPU worker under watch. Every 30 seconds this script looks at the System event log (display driver timeout
# 4101 / nvlddmkm, WHEA hardware errors) and at the GPU temperature; at the first sign it stops ONLY the GPU worker
# (its process id is in data\v4\gpu_worker.pid). The CPU workers are not touched. It ends when the GPU worker ends.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File dataset_v4\gpu_watchdog.ps1 [-MaxTemp 80]
param([int]$MaxTemp = 80, [double]$MaxPowerLimit = 225)
$root = Split-Path -Parent $PSScriptRoot
$log = Join-Path $root "data\v4\gpu_watchdog.log"
$workerPid = [int](Get-Content (Join-Path $root "data\v4\gpu_worker.pid"))
$smi = "C:\Windows\System32\nvidia-smi.exe"
$start = Get-Date
$plimit = $null; $clock = $null
function Write-Log([string]$m) { "$(Get-Date -Format 'HH:mm:ss') $m" | Add-Content -Path $log -Encoding utf8 }
Write-Log "watching GPU worker $workerPid (stop at: display driver event 4101/nvlddmkm, WHEA error, GPU temperature >= $MaxTemp C, power limit > $MaxPowerLimit W)"
$n = 0
while ($true) {
    $proc = Get-Process -Id $workerPid -ErrorAction SilentlyContinue
    if (-not $proc) { Write-Log "GPU worker $workerPid has ended; watchdog stops"; break }
    $reason = ""
    $ev = Get-WinEvent -FilterHashtable @{LogName = 'System'; StartTime = $start} -ErrorAction SilentlyContinue |
        Where-Object { $_.ProviderName -match 'nvlddmkm|WHEA' -or ($_.ProviderName -eq 'Display' -and $_.Id -eq 4101) }
    if ($ev) { $e = $ev | Select-Object -First 1; $reason = "event $($e.ProviderName) $($e.Id) at $($e.TimeCreated.ToString('HH:mm:ss'))" }
    $temp = $null; $util = $null; $power = $null
    if (Test-Path $smi) {
        $q = & $smi --query-gpu=temperature.gpu,utilization.gpu,power.draw,power.limit,clocks.gr --format=csv,noheader,nounits 2>$null
        if ($q) { $parts = $q.Split(','); $temp = [int]$parts[0].Trim(); $util = $parts[1].Trim(); $power = $parts[2].Trim()
                  $plimit = [double]$parts[3].Trim(); $clock = $parts[4].Trim() }
    }
    if (-not $reason -and $temp -ne $null -and $temp -ge $MaxTemp) { $reason = "GPU temperature $temp C" }
    # 30 Nov 2026: after the reset of 21:07 the GPU runs only under the administrator's power limit (<= 225 W)
    if (-not $reason -and $null -ne $plimit -and $plimit -gt $MaxPowerLimit) { $reason = "GPU power limit $plimit W is above $MaxPowerLimit W" }
    if ($reason) {
        # the venv's python.exe is a launcher that starts the real interpreter as a child process: stop the whole tree
        # (30 Nov: the worker can be a loop that starts the OCR step as a grandchild: taskkill /T stops the whole tree)
        $kids = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$workerPid" -ErrorAction SilentlyContinue | ForEach-Object { $_.ProcessId })
        & taskkill.exe /PID $workerPid /T /F 2>$null | Out-Null
        foreach ($k in $kids) { Stop-Process -Id $k -Force -ErrorAction SilentlyContinue }
        Stop-Process -Id $workerPid -Force -ErrorAction SilentlyContinue
        Write-Log "STOPPED the GPU worker ${workerPid} and its child process(es) $($kids -join ', '): $reason"
        break
    }
    $n++
    # (PowerShell names are case-insensitive: the peak must not be called $maxTemp, which is the stop threshold)
    if ($null -ne $temp -and ($null -eq $peakTemp -or $temp -gt $peakTemp)) { $peakTemp = $temp }
    if ($n % 2 -eq 1) { Write-Log "ok: GPU $temp C (peak since start $peakTemp C), load $util %, $power W (limit $plimit W), clock $clock MHz" }
    Start-Sleep -Seconds 30
}
