#requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateSet('java', 'bedrock')]
    [string]$Edition = 'java',
    [switch]$SkipPackages
)

$ErrorActionPreference = 'Stop'
$RepoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ServerDir = Join-Path $RepoDir 'server'
$HomeDir = [Environment]::GetFolderPath('UserProfile')

New-Item -ItemType Directory -Force -Path $ServerDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $RepoDir 'uploads') | Out-Null

function Get-PythonCommand {
    foreach ($name in @('python3', 'python', 'py')) {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}

function Get-JavaMajor {
    $java = Get-Command java -ErrorAction SilentlyContinue
    if (-not $java) { return 0 }
    $output = (& java -version 2>&1 | Out-String)
    if ($output -match 'version\s+"?1\.(?<major>[0-9]+)') { return [int]$Matches.major }
    if ($output -match 'version\s+"?(?<major>[0-9]+)') { return [int]$Matches.major }
    return 0
}

function Install-WingetPackage([string]$Id, [string[]]$ExtraArgs = @()) {
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $winget) { return $false }
    & winget install --id $Id -e --accept-source-agreements --accept-package-agreements @ExtraArgs
    return $LASTEXITCODE -eq 0
}

function Install-Java21 {
    if ((Get-JavaMajor) -ge 21) { return }
    if ($SkipPackages) { throw 'Java 21 is required. Install Temurin/OpenJDK 21 or rerun without -SkipPackages.' }

    if (Get-Command winget -ErrorAction SilentlyContinue) {
        [void](Install-WingetPackage 'EclipseAdoptium.Temurin.21.JRE')
    } elseif (Get-Command choco -ErrorAction SilentlyContinue) {
        & choco install -y temurin21-jre
    } elseif (Get-Command scoop -ErrorAction SilentlyContinue) {
        & scoop install temurin21-jre
    }

    if ((Get-JavaMajor) -ge 21) { return }

    # Official Eclipse Adoptium API fallback for Windows x64 / ARM64.
    $architecture = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64') { 'aarch64' } else { 'x64' }
    $apiUrl = "https://api.adoptium.net/v3/assets/latest/21/hotspot?architecture=$architecture&image_type=jre&os=windows&vendor=eclipse"
    try {
        $assets = Invoke-RestMethod -Uri $apiUrl -UseBasicParsing
        if ($assets -and $assets.Count -gt 0) {
            $package = $assets[0].binary.package
            $tempRoot = Join-Path ([IO.Path]::GetTempPath()) ("mchost-java-" + [guid]::NewGuid().ToString('N'))
            New-Item -ItemType Directory -Force -Path $tempRoot | Out-Null
            $archive = Join-Path $tempRoot ([string]$package.name)
            Invoke-WebRequest -Uri ([string]$package.link) -OutFile $archive -UseBasicParsing

            $javaHome = Join-Path $RepoDir '.runtime\java21'
            New-Item -ItemType Directory -Force -Path $javaHome | Out-Null
            Expand-Archive -LiteralPath $archive -DestinationPath $javaHome -Force

            $javaExe = Get-ChildItem -LiteralPath $javaHome -Recurse -Filter java.exe | Select-Object -First 1
            if ($javaExe) {
                $binDir = Split-Path -Parent $javaExe.FullName
                $env:PATH = "$binDir;$env:PATH"
                $env:MCHOST_JAVA_BIN = $javaExe.FullName
                if ((Get-JavaMajor) -ge 21) { return }
            }
        }
    } catch {
        Write-Warning "Automatic Adoptium download failed: $($_.Exception.Message)"
    }

    throw 'Java 21 could not be installed. Install Temurin/OpenJDK 21, set MCHOST_JAVA_BIN or JAVA_HOME, and retry.'
}

Write-Host '== mc-instant-host Windows setup ==' -ForegroundColor Cyan
Write-Host "Repository : $RepoDir"
Write-Host "Edition    : $Edition"
Write-Host "Architecture: $env:PROCESSOR_ARCHITECTURE"

if (-not $SkipPackages) {
    foreach ($commandName in @('git', 'curl', 'tar')) {
        if (-not (Get-Command $commandName -ErrorAction SilentlyContinue)) {
            $wingetId = switch ($commandName) {
                'git' { 'Git.Git' }
                'curl' { 'cURL.cURL' }
                'tar' { 'GnuWin32.Tar' }
            }
            [void](Install-WingetPackage $wingetId)
        }
    }
    if (-not (Get-PythonCommand)) { [void](Install-WingetPackage 'Python.Python.3') }
}

if (-not (Get-PythonCommand)) { throw 'Python 3 was not found. Install Python 3 and retry.' }

if ($Edition -eq 'java') {
    Install-Java21

    $PaperVersion = '1.21.4'
    $ServerJar = Join-Path $ServerDir 'server.jar'
    $EulaFile = Join-Path $ServerDir 'eula.txt'

    if (-not ((Test-Path $ServerJar) -and (Test-Path $EulaFile))) {
        $buildsUrl = "https://api.papermc.io/v2/projects/paper/versions/$PaperVersion/builds"
        $builds = Invoke-RestMethod -Uri $buildsUrl -UseBasicParsing
        $Latest = $builds.builds[-1]
        if (-not $Latest -or -not $Latest.build) { throw 'Could not determine latest PaperMC build number.' }

        $buildNumber = $Latest.build
        $jarName = [string]$Latest.downloads.application.name
        if (-not $jarName) { $jarName = "paper-$PaperVersion-$buildNumber.jar" }
        $jarName = Split-Path -Leaf $jarName
        $downloadUrl = "https://api.papermc.io/v2/projects/paper/versions/$PaperVersion/builds/$buildNumber/downloads/$jarName"

        Write-Host "Downloading PaperMC $PaperVersion build $buildNumber..."
        Invoke-WebRequest -Uri $downloadUrl -OutFile $ServerJar -UseBasicParsing
        Set-Content -LiteralPath $EulaFile -Value 'eula=true' -Encoding ASCII
    }

    $startCmd = Join-Path $ServerDir 'start.cmd'
    if (-not (Test-Path $startCmd)) {
        @'
@echo off
cd /d "%~dp0"
java -Xms1G -Xmx2G -XX:+UseG1GC -jar server.jar --nogui
'@ | Set-Content -LiteralPath $startCmd -Encoding ASCII
    }

    $startPs1 = Join-Path $ServerDir 'start.ps1'
    if (-not (Test-Path $startPs1)) {
        @'
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$JavaBin = if ($env:MCHOST_JAVA_BIN) { $env:MCHOST_JAVA_BIN } else { 'java' }
& $JavaBin -Xms1G -Xmx2G '-XX:+UseG1GC' -jar server.jar --nogui
'@ | Set-Content -LiteralPath $startPs1 -Encoding UTF8
    }
} else {
    $startCmd = Join-Path $ServerDir 'start.cmd'
    if (-not (Test-Path $startCmd)) {
        throw 'Bedrock on Windows requires PocketMine-MP for Windows in server/ with start.cmd. Install PocketMine-MP Windows, then rerun setup.ps1 -Edition bedrock -SkipPackages. Java can be installed automatically with -Edition java.'
    }
}

# Create repo-local Windows launchers and a per-user global shim.
$repoCmd = Join-Path $RepoDir 'mchostserverown.cmd'
if (-not (Test-Path $repoCmd)) { throw "Missing launcher: $repoCmd" }

$shimDir = Join-Path $HomeDir '.mchostserverown\bin'
New-Item -ItemType Directory -Force -Path $shimDir | Out-Null
$shimPath = Join-Path $shimDir 'mchostserverown.cmd'
$shimContent = "@echo off`r`n`"$repoCmd`" %*`r`n"
Set-Content -LiteralPath $shimPath -Value $shimContent -Encoding ASCII

$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if ([string]::IsNullOrWhiteSpace($userPath)) { $userPath = '' }
$pathEntries = @($userPath -split ';' | Where-Object { $_ })
if ($pathEntries -notcontains $shimDir) {
    $newPath = (@($pathEntries) + $shimDir) -join ';'
    [Environment]::SetEnvironmentVariable('Path', $newPath, 'User')
}
$env:PATH = "$shimDir;$env:PATH"

Write-Host ''
Write-Host 'Setup complete.' -ForegroundColor Green
Write-Host "Repository directory: $RepoDir"
Write-Host 'Global command      : mchostserverown'
Write-Host "Windows launcher    : $repoCmd"
Write-Host 'Restart your terminal if mchostserverown is not found.'
