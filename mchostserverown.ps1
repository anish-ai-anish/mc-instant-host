#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Arguments = @()
)

$ErrorActionPreference = 'Stop'
$RepoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ServerDir = Join-Path $RepoDir 'server'
$SessionFile = Join-Path $RepoDir '.session_active'
$HostReadyFile = Join-Path $RepoDir '.host_ready'
$LiveLog = Join-Path $RepoDir '.mc_live.log'

if ($null -eq $Arguments) { $Arguments = @() } else { $Arguments = @($Arguments) }

function Get-PythonCommand {
    if ($env:MCHOST_PYTHON_BIN) { return $env:MCHOST_PYTHON_BIN }
    foreach ($name in @('python3', 'python', 'py')) {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    throw 'Python 3 was not found. Run setup.ps1 first or install Python 3.'
}

function Invoke-PythonScript([string]$ScriptName, [string[]]$ScriptArguments = @()) {
    $python = Get-PythonCommand
    & $python (Join-Path $RepoDir $ScriptName) @ScriptArguments
}

function Get-RestArguments([string[]]$InputArguments) {
    if ($InputArguments.Count -le 1) { return @() }
    return @($InputArguments[1..($InputArguments.Count - 1)])
}

function Stop-MCServer($Process) {
    if ($null -eq $Process) { return }
    try { $Process.Refresh() } catch { }
    try {
        if (-not $Process.HasExited) {
            if (Get-Command taskkill -ErrorAction SilentlyContinue) {
                & taskkill /PID $Process.Id /T /F 2>$null | Out-Null
            } else {
                $Process.Kill()
            }
            [void]$Process.WaitForExit(5000)
        }
    } catch { }
}

function Get-ConnectedPlayers {
    $players = @{}
    if (-not (Test-Path $LiveLog)) { return 'None' }

    foreach ($line in @(Get-Content -LiteralPath $LiveLog -ErrorAction SilentlyContinue)) {
        if ($line -match '(?<name>[A-Za-z0-9_]{1,16})\s+joined\s+the\s+game') {
            $players[$Matches.name] = $true
        } elseif ($line -match '(?<name>[A-Za-z0-9_]{1,16})(\[[^]]*\])?\s+logged\s+in') {
            $players[$Matches.name] = $true
        } elseif ($line -match '(?<name>[A-Za-z0-9_]{1,16})(\[[^]]*\])?\s+(left\s+the\s+game|disconnected|logged\s+out)') {
            [void]$players.Remove($Matches.name)
        }
    }

    if ($players.Count -eq 0) { return 'None' }
    return (@($players.Keys | Sort-Object) -join ', ')
}

function Get-PingInfo {
    if (-not (Test-Path $LiveLog)) {
        return 'No ping/latency output detected; server core/plugin does not output ping automatically.'
    }
    $matches = @(Get-Content -LiteralPath $LiveLog -ErrorAction SilentlyContinue | Where-Object { $_ -match 'ping|latency' })
    if ($matches.Count -eq 0) {
        return 'No ping/latency output detected; server core/plugin does not output ping automatically.'
    }
    return [string]$matches[-1]
}

function Show-Dashboard($Process, [DateTime]$StartTime) {
    Clear-Host
    $elapsed = (Get-Date) - $StartTime
    $totalSeconds = [int][Math]::Max(0, $elapsed.TotalSeconds)
    $uptime = '{0:D2}:{1:D2}:{2:D2}' -f [int]($totalSeconds / 3600), [int](($totalSeconds % 3600) / 60), [int]($totalSeconds % 60)

    $totalMb = 0
    $usedMb = 0
    $osInfo = Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue
    if ($osInfo) {
        $totalMb = [int][Math]::Round([double]$osInfo.TotalVisibleMemorySize / 1024)
        $freeMb = [int][Math]::Round([double]$osInfo.FreePhysicalMemory / 1024)
        $usedMb = [Math]::Max(0, $totalMb - $freeMb)
    }

    $cpuPct = 0
    $cpuValues = @(Get-CimInstance Win32_Processor -ErrorAction SilentlyContinue | ForEach-Object { [double]$_.LoadPercentage })
    if ($cpuValues.Count -gt 0) {
        $average = ($cpuValues | Measure-Object -Average).Average
        if ($average -ne $null) { $cpuPct = [int][Math]::Round($average) }
    }

    $recent = @()
    if (Test-Path $LiveLog) { $recent = @(Get-Content -LiteralPath $LiveLog -Tail 12 -ErrorAction SilentlyContinue) }

    $pidText = if ($Process -and $Process.Id) { [string]$Process.Id } else { 'unknown' }
    $isRunning = $false
    if ($Process) {
        try { $Process.Refresh(); $isRunning = -not $Process.HasExited } catch { $isRunning = $false }
    }
    $status = if ($isRunning) { 'RUNNING' } else { 'STOPPED' }

    Write-Host '============================================================'
    Write-Host ' mchostserverown - live Minecraft server dashboard'
    Write-Host '============================================================'
    Write-Host ("Server Status & PID : {0} (PID {1})" -f $status, $pidText)
    Write-Host "Uptime              : $uptime"
    Write-Host ("RAM Usage           : {0} MB / {1} MB" -f $usedMb, $totalMb)
    Write-Host ("CPU Usage           : {0}%" -f $cpuPct)
    Write-Host ("Connected Players   : {0}" -f (Get-ConnectedPlayers))
    Write-Host ("Ping / Latency      : {0}" -f (Get-PingInfo))
    Write-Host '------------------------------------------------------------'
    Write-Host 'Recent server log:'
    if ($recent.Count -eq 0) { Write-Host '(no log output yet)' } else { $recent | ForEach-Object { Write-Host $_ } }
    Write-Host '------------------------------------------------------------'
    Write-Host 'Press Ctrl+C to stop the server and return to your terminal.'
}

# ------------------------------ Safe extras ----------------------------------
if ($Arguments.Count -gt 0) {
    $command = $Arguments[0].ToLowerInvariant()
    $rest = Get-RestArguments $Arguments
    switch ($command) {
        'backup' { Invoke-PythonScript 'world_backup.py' (@('backup') + $rest); exit $LASTEXITCODE }
        'backups' { Invoke-PythonScript 'world_backup.py' (@('list') + $rest); exit $LASTEXITCODE }
        'list-backups' { Invoke-PythonScript 'world_backup.py' (@('list') + $rest); exit $LASTEXITCODE }
        'restore' { Invoke-PythonScript 'world_backup.py' (@('restore') + $rest); exit $LASTEXITCODE }
        'backup-help' { Invoke-PythonScript 'world_backup.py' @('help'); exit $LASTEXITCODE }
        'curseforge' { Invoke-PythonScript 'curseforge_install.py' $rest; exit $LASTEXITCODE }
        'curseforge-install' { Invoke-PythonScript 'curseforge_install.py' $rest; exit $LASTEXITCODE }
        'add-mod' { Invoke-PythonScript 'curseforge_install.py' $rest; exit $LASTEXITCODE }
        'add-plugin' { Invoke-PythonScript 'curseforge_install.py' $rest; exit $LASTEXITCODE }
        'plugin' { Invoke-PythonScript 'curseforge_install.py' $rest; exit $LASTEXITCODE }
    }
}

# ------------------------------- Stage A/B/C ---------------------------------
if (-not (Test-Path $SessionFile)) {
    Clear-Host
    Write-Host '============================================================'
    Write-Host '              mchostserverown has started pls login'
    Write-Host '============================================================'
    Write-Host 'Type -login to open the browser control panel.'
    Write-Host 'Type -exit, exit, or quit to leave.'
    Write-Host ''

    while ($true) {
        $answer = Read-Host '>'
        if ($null -eq $answer) { Write-Host; Write-Host 'Goodbye.'; exit 0 }
        $trimmed = $answer.Trim()
        if ($trimmed -ieq '-login') {
            Invoke-PythonScript 'control_panel.py'
            break
        } elseif ($trimmed -ieq '-exit' -or $trimmed -ieq 'exit' -or $trimmed -ieq 'quit') {
            Write-Host 'Goodbye.'; exit 0
        } else {
            Write-Host 'Unrecognized input. Type -login to login, or -exit / exit / quit to quit.'
        }
    }
} elseif (-not (Test-Path $HostReadyFile)) {
    Invoke-PythonScript 'control_panel.py'
} else {
    Remove-Item -LiteralPath $HostReadyFile -Force
    New-Item -ItemType Directory -Force -Path $ServerDir | Out-Null
    Set-Content -LiteralPath $LiveLog -Value '' -Encoding UTF8

    $wrapperPath = Join-Path $ServerDir '.mchostserverown-live.cmd'
    $escapedLog = $LiveLog.Replace('"', '""')

    if (Test-Path (Join-Path $ServerDir 'start.cmd')) {
        $callLine = "call start.cmd >> `"$escapedLog`" 2>&1"
    } elseif (Test-Path (Join-Path $ServerDir 'server.jar')) {
        $javaBin = if ($env:MCHOST_JAVA_BIN) { $env:MCHOST_JAVA_BIN } else { 'java' }
        $callLine = "`"$javaBin`" -Xms1G -Xmx2G -XX:+UseG1GC -jar server.jar --nogui >> `"$escapedLog`" 2>&1"
    } else {
        throw "No start.cmd or server.jar found in $ServerDir. Run setup.ps1 first."
    }

    $wrapperContent = "@echo off`r`ncd /d `"%~dp0`"`r`n$callLine`r`n"
    Set-Content -LiteralPath $wrapperPath -Value $wrapperContent -Encoding ASCII

    $process = Start-Process -FilePath $env:ComSpec -ArgumentList "/c `"$wrapperPath`"" -WorkingDirectory $ServerDir -NoNewWindow -PassThru
    $startTime = Get-Date
    $refresh = if ($env:MCHOST_REFRESH_SECONDS) { [double]$env:MCHOST_REFRESH_SECONDS } else { 2 }
    if ($refresh -lt 0.1) { $refresh = 0.1 }

    try {
        while ($true) {
            $process.Refresh()
            if ($process.HasExited) { break }
            Show-Dashboard $process $startTime
            Start-Sleep -Seconds $refresh
        }
        Show-Dashboard $process $startTime
    } finally {
        Stop-MCServer $process
    }
}
