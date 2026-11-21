<#
.SYNOPSIS
    Installs a Windows Start Menu shortcut for General LLM.

.DESCRIPTION
    Uses WScript.Shell COM object to create a .lnk shortcut pointing to run.bat
    in the user's Start Menu Programs directory.
#>
[CmdletBinding()]
param(
    [string]$ShortcutDirectory = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs",
    [string]$ProjectRoot = ""
)

$ErrorActionPreference = "Stop"

if (-not $ProjectRoot) {
    $ProjectRoot = (Resolve-Path "$PSScriptRoot\..").Path
} else {
    $ProjectRoot = (Resolve-Path $ProjectRoot).Path
}

$RunBat = Join-Path $ProjectRoot "run.bat"
if (-not (Test-Path $RunBat)) {
    Write-Error "Could not find run.bat at expected location: $RunBat"
    exit 1
}

if (-not (Test-Path $ShortcutDirectory)) {
    New-Item -ItemType Directory -Force -Path $ShortcutDirectory | Out-Null
}

$ShortcutPath = Join-Path $ShortcutDirectory "General LLM.lnk"

try {
    $WshShell = New-Object -ComObject WScript.Shell
    $Shortcut = $WshShell.CreateShortcut($ShortcutPath)
    $Shortcut.TargetPath = $RunBat
    $Shortcut.WorkingDirectory = $ProjectRoot
    $Shortcut.Description = "General LLM Desktop Assistant"
    $Shortcut.Save()
} catch {
    Write-Error "Failed to create shortcut: $_"
    exit 1
}

if (Test-Path $ShortcutPath) {
    Write-Host "Successfully created Start Menu shortcut at: $ShortcutPath"
} else {
    Write-Error "Shortcut file was not created: $ShortcutPath"
    exit 1
}
