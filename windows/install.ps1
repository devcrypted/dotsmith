#Requires -Version 5.1
<#
.SYNOPSIS
    Idempotent Windows setup: winget apps, WSL with an Ubuntu distro, then debloating
    and hardening (windows/harden.ps1).
.DESCRIPTION
    The first run asks a few questions about this machine (how hard to harden it: none,
    standard or aggressive; keep OneDrive? keep Xbox? taskbar on the left? and, for
    aggressive, which device services to keep) and saves the answers to
    %ProgramData%\dotsmith\profile.json, so later runs don't ask. -Setup asks again.
    Aggressive also removes every store app outside an allowlist, Edge, background
    services and startup apps, and sets Start/taskbar pins and Brave (windows\harden.ps1).

    Configs: links the shared nvim, starship, lazygit and git configs from config\modules\ and the
    Windows ones from config\windows\home\ (PowerShell profile, Windows Terminal font) into place,
    backing up what was there as .bak. -SkipConfigs or "skipConfigs": true turns it off.

    Personas are named toolsets (config\windows\personas.json: node, python, k8s, ai, azure,
    devops). config\windows\packages.json is installed everywhere; each selected persona adds its
    packages. The selection is asked once and saved with the other answers; -Persona
    sets it without asking. -Preset NAME (config\windows\presets.json, generated from config\presets\) starts from
    a shared preset's personas; -Persona and a saved choice win over it. -ListPackages prints what a machine would get and exits.

    Per-machine overrides (optional) go in %ProgramData%\dotsmith\config.json:
      { "skipApps":   ["Docker.DockerDesktop"],      winget IDs (base or persona) to leave out
        "extraApps":  ["Spotify.Spotify"],           more winget IDs for this machine
        "hardenSkip": ["security", "edge"],          harden.ps1 sections to leave alone
        "skipConfigs": true }                        don't link config files

    Safe to rerun: installed packages are skipped (never upgraded), enabled features
    and existing distros are left alone, and hardening runs again only when
    harden.ps1 or the answers change (or with -RerunHarden).
    It asks for Administrator rights itself, shows what it will change and asks before it starts
    (-Yes skips the questions). After a restart it goes on once, at your next sign-in, and starts
    the Linux setup inside Ubuntu (spec 0021).
.EXAMPLE
    .\windows\install.ps1
    .\windows\install.ps1 -Plan                # preview; changes nothing, needs no admin
    .\windows\install.ps1 -Setup               # answer the questions again
    .\windows\install.ps1 -SkipWsl -SkipHarden
    .\windows\install.ps1 -Yes                 # don't ask: harden with the defaults
    .\windows\install.ps1 -Persona node,k8s    # a Node.js and Kubernetes dev machine
    .\windows\install.ps1 -ListPackages        # preview the apps; changes nothing
    .\windows\install.ps1 -ListHarden          # how harden.ps1 would be called; changes nothing
    .\windows\install.ps1 -NoDotsAlias         # no `dots` command in the PowerShell profile
    irm https://dot.kamal.sh | iex             # short URL (web/worker.js)
#>
[CmdletBinding()]
param(
    # winget export/import format; edit it to change the base app list.
    [string]$PackagesFile = $(if ($PSScriptRoot) { [IO.Path]::Combine($PSScriptRoot, '..', 'config', 'windows', 'packages.json') } else { '' }),
    [string]$Distro = 'Ubuntu-24.04',
    [switch]$SkipApps,
    [switch]$SkipWsl,
    [switch]$SkipHarden,
    [switch]$RerunHarden,
    # Ask the machine questions again.
    [switch]$Setup,
    # Don't ask: use saved answers, or the defaults on a first run, and apply without confirming.
    # It never restarts Windows by itself.
    [switch]$Yes,
    # Show what would change, then exit. Changes nothing, needs no admin.
    [switch]$Plan,
    # Only the last step, the Linux setup inside WSL. Used after a restart.
    [switch]$Resume,
    # Internal: who asked for Administrator rights, to notice when another account gave them.
    [string]$ForUser,
    # Toolsets from personas.json to install on top of the base list; "none" for the base only.
    [string[]]$Persona,
    # A starting point from presets.json (e.g. fullstack-developer): its personas, unless -Persona
    # or a saved choice says otherwise. "none" clears the saved one.
    [string]$Preset,
    # Print the winget IDs this machine would get, then exit. Changes nothing, needs no admin.
    [switch]$ListPackages,
    # Print the arguments harden.ps1 would get (as JSON), then exit. Changes nothing.
    [switch]$ListHarden,
    [switch]$SkipConfigs,
    # Leave the `dots` command out of the PowerShell profile on this machine (spec 0011).
    [switch]$NoDotsAlias,
    # A setup link's query (spec 0014), e.g. preset=fullstack-developer&personas=node. Windows uses
    # its preset and personas; -Preset and -Persona typed here win.
    [string]$Link
)

$ErrorActionPreference = 'Stop'

if ($Link) {
    # The same check as the website's Worker and dotsmith/core/link.py: nothing else reaches this script.
    if ($Link.Length -gt 2048 -or $Link -notmatch '^[A-Za-z0-9.,=&+\-_]*$') {
        throw 'dot.kamal.sh: this link has characters a setup link never has; nothing was run'
    }
    foreach ($pair in $Link -split '&' | Where-Object { $_ }) {
        $key, $value = $pair -split '=', 2
        # Recorded as if typed: later steps check $PSBoundParameters to know what was given.
        if ($key -eq 'preset' -and -not $PSBoundParameters.ContainsKey('Preset')) {
            $Preset = $value
            $PSBoundParameters['Preset'] = $value
        }
        if ($key -eq 'personas' -and -not $PSBoundParameters.ContainsKey('Persona')) {
            $Persona = $value -split ','
            $PSBoundParameters['Persona'] = $Persona
        }
    }
}
$RepoUrl = 'https://github.com/devcrypted/dotsmith'
$RawBase = 'https://raw.githubusercontent.com/devcrypted/dotsmith/main'
$InstallUrl = 'https://dot.kamal.sh'
$StateDir = [IO.Path]::Combine("$env:ProgramData", 'dotsmith')  # Combine: tests run on Linux, without ProgramData
# One local folder (spec 0019): an install from before moves from %ProgramData%\dotfiles, once, never over an existing one.
$OldStateDir = [IO.Path]::Combine("$env:ProgramData", 'dotfiles')
if (-not $Plan -and (Test-Path -LiteralPath $OldStateDir) -and -not (Test-Path -LiteralPath $StateDir)) {
    Move-Item -LiteralPath $OldStateDir -Destination $StateDir
    Write-Host "note: moved $OldStateDir to $StateDir"
}
$ProfileFile = Join-Path $StateDir 'profile.json'
$ConfigFile = Join-Path $StateDir 'config.json'
$StateFile = Join-Path $StateDir 'state.json'

# --- Starting itself again, and the Linux half (spec 0021) ---------------------------
# This script's own command line: from its file, or downloaded again when it came through iex.
function Get-RelaunchCommand([string]$ScriptPath, [hashtable]$Bound) {
    $quote = { param($Text) "'" + ([string]$Text).Replace("'", "''") + "'" }
    $start = if ($ScriptPath) { '& ' + (& $quote $ScriptPath) } else { "& ([scriptblock]::Create((irm '$InstallUrl/windows')))" }
    $parts = @($start)
    foreach ($name in $Bound.Keys | Sort-Object) {
        $value = $Bound[$name]
        if ($value -is [switch]) { if ($value) { $parts += "-$name" } }
        else { $parts += "-$name " + (@($value | ForEach-Object { & $quote $_ }) -join ',') }
    }
    return $parts -join ' '
}

# What to run inside Ubuntu: the same one command as on any Linux machine.
function Get-LinuxCommand([string]$Link, [switch]$Yes) {
    $url = "$InstallUrl/linux"
    if ($Link) { $url += "?$Link" }
    $command = "curl -fsSL '$url' | bash"
    if ($Yes) { $command += ' -s -- --yes' }
    return $command
}

# What a run will do, one line per part.
function Get-PlanLine([string[]]$Package, [switch]$Config, [switch]$Wsl, [string]$Distro, [string]$HardenLevel) {
    if ($Package) { "  + apps, if missing ($($Package.Count)): $($Package -join ', ')" }
    if ($Config) { '  + link the shared config files (what is there is kept as .bak)' }
    if ($Wsl) { "  + WSL with $Distro, then the Linux setup inside it" }
    if ($HardenLevel -and $HardenLevel -ne 'none') { "  ~ debloat and harden Windows: $HardenLevel (removes preinstalled apps)" }
}

# Go on after the next sign-in, once, as this user and without Administrator rights. Windows
# ignores a RunOnce entry over 260 characters, so the command itself goes in a small file.
function Register-Resume([string]$Command, [string]$Folder = (Join-Path $env:LOCALAPPDATA 'dotsmith')) {
    $file = Join-Path $Folder 'resume.ps1'
    $value = "powershell.exe -NoExit -NoProfile -ExecutionPolicy Bypass -File `"$file`""
    if ($value.Length -gt 260) { throw "the path $file is too long for Windows to go on after a restart" }
    New-Item -ItemType Directory -Force -Path $Folder | Out-Null
    Set-Content -Encoding UTF8 -LiteralPath $file -Value $Command
    $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\RunOnce'
    New-Item -Path $key -Force -ErrorAction SilentlyContinue | Out-Null
    Set-ItemProperty -Path $key -Name 'dotsmith' -Value $value
}

# wsl.exe on this console, so what runs inside can ask questions. Returns its exit code.
function Invoke-Wsl([string]$Arguments) {
    return (Start-Process wsl.exe -ArgumentList $Arguments -NoNewWindow -Wait -PassThru).ExitCode
}

# Run the Linux installer inside WSL. False when Ubuntu isn't ready; it says what to do then.
function Invoke-LinuxSetup([string]$Distro, [string]$Command) {
    # `wsl --list` prints UTF-16; strip the NULs before comparing names.
    $distros = (wsl.exe --list --quiet 2>$null) -replace "`0", '' | Where-Object { $_ }
    if ($distros -notcontains $Distro) {
        Write-Host "Installing $Distro..." -ForegroundColor Yellow
        [void](Invoke-Wsl "--install --distribution $Distro --no-launch")
    }
    $uid = { "$(wsl.exe -d $Distro -- id -u 2>$null)".Trim() }
    if ((& $uid) -in '', '0') {
        Write-Host "`
First, make your $Distro user: choose a name and a password." -ForegroundColor Cyan
        Write-Host 'When you see its prompt ($), type: exit' -ForegroundColor Cyan
        [void](Invoke-Wsl "-d $Distro")
        if ((& $uid) -in '', '0') {
            Write-Warning "$Distro has no user yet. Open it from the Start menu, make one, then run there: $Command"
            return $false
        }
    }
    Write-Host "Starting the Linux setup in $Distro..." -ForegroundColor Cyan
    if ((Invoke-Wsl "-d $Distro --cd ~ -- bash -c `"$Command`"") -eq 0) { return $true }
    Write-Warning "The Linux setup did not finish. To go on, open $Distro and run: $Command"
    return $false
}

# A clone from before the current layout can't be used: keep it under another name. Never deleted.
function Move-OldClone([string]$Root) {
    $unsaved = @(git -C $Root status --porcelain) + @(git -C $Root stash list) + @(git -C $Root log --oneline --branches HEAD --not --remotes)
    if (@($unsaved | Where-Object { $_ }).Count) {
        Write-Warning "$Root is from an older version and holds work that is saved nowhere else. Commit and push it, or move it away, then run this again."
        return $false
    }
    $backup = "$Root.old-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    Rename-Item -LiteralPath $Root -NewName (Split-Path -Leaf $backup)
    Write-Host "Kept the older $Root as $backup" -ForegroundColor Green
    return $true
}

$scriptPath = if ($PSScriptRoot) { $PSCommandPath } else { '' }
$linuxCommand = Get-LinuxCommand -Link $Link -Yes:$Yes
if ($Resume) {
    if (Invoke-LinuxSetup -Distro $Distro -Command $linuxCommand) {
        Write-Host "`
All done. Open Ubuntu from the Start menu and try: dots status" -ForegroundColor Green
    }
    return
}

$listOnly = $ListPackages -or $ListHarden -or $Plan
if (-not $listOnly) {
    if ([Environment]::OSVersion.Version.Build -lt 22000) { throw 'dotsmith needs Windows 11. Nothing was changed.' }
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    if (-not ([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        Write-Host 'Asking for Administrator rights: the setup goes on in a new window.' -ForegroundColor Cyan
        $bound = @{} + $PSBoundParameters
        $bound['ForUser'] = $identity.Name
        $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes((Get-RelaunchCommand -ScriptPath $scriptPath -Bound $bound)))
        try {
            Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoExit', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', $encoded
        } catch {
            throw 'Administrator rights were not given, so nothing was changed.'
        }
        return
    }
    if ($ForUser -and $ForUser -ne $identity.Name) {
        throw "This window runs as $($identity.Name), not $ForUser, so it would set up the wrong account. Sign in with an administrator account, or make $ForUser one, then run this again. Nothing was changed."
    }
}

# A file of this repo by its path from the repo root (forward slashes): the checkout this script
# sits in (windows\ is one level below the root), or a download when piped through `iex`.
function Get-RepoFile([string]$Relative) {
    if ($PSScriptRoot) {
        $local = Join-Path (Join-Path $PSScriptRoot '..') $Relative
        if (Test-Path $local) { return (Resolve-Path $local).Path }
    }
    $path = Join-Path $env:TEMP ('dotfiles-' + (Split-Path -Leaf $Relative))
    Invoke-WebRequest "$RawBase/$Relative" -OutFile $path -UseBasicParsing
    return $path
}

function Read-Json([string]$Path) {
    if (Test-Path $Path) { return Get-Content -Raw $Path | ConvertFrom-Json }
    return $null
}

# The base list plus the selected personas' packages, minus skipApps, plus extraApps.
function Resolve-PackageList($List, [string[]]$Selected, $KnownPersonas, [string[]]$Skip, [string[]]$Extra) {
    $winget = $List.Sources | Where-Object { $_.SourceDetails.Name -eq 'winget' } | Select-Object -First 1
    $add = {
        param($Id)
        if (@($winget.Packages.PackageIdentifier) -notcontains $Id) {
            $winget.Packages += [pscustomobject]@{ PackageIdentifier = $Id }
        }
    }
    foreach ($name in $Selected) {
        foreach ($id in $KnownPersonas.$name.packages) { & $add $id }
    }
    foreach ($source in $List.Sources) {
        $source.Packages = @($source.Packages | Where-Object { $Skip -notcontains $_.PackageIdentifier })
    }
    foreach ($id in $Extra) { & $add $id }
    $List.Sources = @($List.Sources | Where-Object { @($_.Packages).Count })
    return $List
}

# A numbered menu: numbers or names, "none" for the base only, Enter keeps the default.
function Read-PersonaChoice($KnownPersonas, [string[]]$Current) {
    $names = @($KnownPersonas.PSObject.Properties.Name)
    Write-Host '  Personas: toolsets for the work this machine does. Pick any number.'
    for ($i = 0; $i -lt $names.Count; $i++) {
        Write-Host ('       {0}  {1,-7}  {2}' -f ($i + 1), $names[$i], $KnownPersonas.($names[$i]).about)
    }
    $shown = if ($Current) { $Current -join ',' } else { 'none' }
    while ($true) {
        $reply = (Read-Host "     Numbers or names (e.g. 1 3), or none [$shown]").Trim().ToLower()
        if ($reply -eq '') { return $Current }
        if ($reply -in 'none', '-', '0') { return @() }
        $picked = @()
        foreach ($token in ($reply -split '[,\s]+' | Where-Object { $_ })) {
            if ($token -match '^\d+$' -and [int]$token -ge 1 -and [int]$token -le $names.Count) { $token = $names[[int]$token - 1] }
            if ($names -notcontains $token) { $picked = $null; break }
            $picked += $token
        }
        if ($null -ne $picked) { return @($picked | Select-Object -Unique) }
        Write-Host '     Please answer with numbers or names from the list, or none.'
    }
}

# --- Per-machine overrides (config.json, optional) ---------------------------------
# Not named $skipApps/$extraApps: PowerShell variables are case-insensitive, so $skipApps
# would overwrite the -SkipApps switch.
$local = Read-Json $ConfigFile
$skipIds = @($local.skipApps | Where-Object { $_ })
$extraIds = @($local.extraApps | Where-Object { $_ })
$hardenSkip = @($local.hardenSkip | Where-Object { $_ })
if ($local) { Write-Host "Using overrides from $ConfigFile" -ForegroundColor DarkCyan }

# --- Machine profile: asked once, saved -------------------------------------------
$levels = 'none', 'standard', 'aggressive'
$defaults = [ordered]@{
    hardenLevel = 'standard'; keepOneDrive = $false; keepXbox = $false; taskbarLeft = $false
    # Aggressive only: device services to leave alone (harden.ps1 -Keep).
    keepPrinting = $true; keepBluetooth = $true; keepHello = $true; keepRemote = $true
}
$keepGroups = [ordered]@{ printing = 'keepPrinting'; bluetooth = 'keepBluetooth'; hello = 'keepHello'; remote = 'keepRemote' }
$saved = Read-Json $ProfileFile
# Profiles from before the levels saved `harden: true/false`.
if ($saved -and $null -eq $saved.hardenLevel -and $null -ne $saved.harden) {
    $saved | Add-Member -NotePropertyName hardenLevel -NotePropertyValue $(if ($saved.harden) { 'standard' } else { 'none' })
}
$answers = [ordered]@{}
foreach ($key in $defaults.Keys) {
    $value = $defaults[$key]
    if ($saved -and $null -ne $saved.$key) { $value = if ($value -is [bool]) { [bool]$saved.$key } else { [string]$saved.$key } }
    $answers[$key] = $value
}
if ($levels -notcontains $answers.hardenLevel) {
    throw "hardenLevel in $ProfileFile must be one of: $($levels -join ', ')"
}
# The keep answers are asked (and missed) only on the aggressive level.
$missing = @($defaults.Keys | Where-Object {
        ($keepGroups.Values -notcontains $_ -or $answers.hardenLevel -eq 'aggressive') -and (-not $saved -or $null -eq $saved.$_)
    })
$interactive = [Environment]::UserInteractive -and -not [Console]::IsInputRedirected -and -not $Yes

# Personas. Precedence: -Persona, then the saved answer, then (asked below) nothing. They
# are kept apart from $answers: hardening's fingerprint must not change with them.
$knownPersonas = Get-Content -Raw (Get-RepoFile 'config/windows/personas.json') | ConvertFrom-Json
$personaNames = @($knownPersonas.PSObject.Properties.Name)
$personasGiven = $PSBoundParameters.ContainsKey('Persona')
$personasSaved = $saved -and ($saved.PSObject.Properties.Name -contains 'personas')
# Presets: -Preset, else the saved one. Its personas are the default; a saved choice that
# differs from it is kept in profile.json, so a later change to the preset still arrives.
$knownPresets = Get-Content -Raw (Get-RepoFile 'config/windows/presets.json') | ConvertFrom-Json
$presetNames = @($knownPresets.PSObject.Properties.Name)
$presetGiven = $PSBoundParameters.ContainsKey('Preset')
$presetName = ''
if ($presetGiven) { if ($Preset -ne 'none') { $presetName = $Preset } }
elseif ($saved -and $saved.preset) { $presetName = [string]$saved.preset }
if ($presetName -and $presetNames -notcontains $presetName) {
    throw "No such preset for Windows: $presetName (available: $($presetNames -join ', '))"
}
$presetPersonas = if ($presetName) { @($knownPresets.$presetName.personas | Where-Object { $_ }) } else { @() }
if ($personasGiven) {
    $personas = @($Persona | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ -and $_ -ne 'none' })
} elseif ($personasSaved) {
    $personas = @($saved.personas | Where-Object { $_ })
} else {
    $personas = $presetPersonas
}
$unknown = @($personas | Where-Object { $personaNames -notcontains $_ })
if ($unknown) {
    throw "No such persona: $($unknown -join ', ') (available: $($personaNames -join ', '))"
}
$personasKnown = $personasGiven -or $personasSaved -or [bool]$presetName

function Ask([string]$Question, [bool]$Default) {
    $hint = if ($Default) { '[Y/n]' } else { '[y/N]' }
    while ($true) {
        $reply = (Read-Host "  $Question $hint").Trim().ToLower()
        if ($reply -eq '') { return $Default }
        if ($reply -in 'y', 'yes') { return $true }
        if ($reply -in 'n', 'no') { return $false }
        Write-Host '     Please answer y or n.'
    }
}

# The toolsets are asked unless this run's command settled them: with -Persona, or a -Preset (spec 0030).
function Test-AskPersona([System.Collections.IDictionary]$Bound) {
    return -not ($Bound.Contains('Persona') -or ($Bound.Contains('Preset') -and $Bound['Preset'] -ne 'none'))
}

function Read-Choice([string]$Question, [string[]]$Choices, [string]$Default) {
    while ($true) {
        $reply = (Read-Host "  $Question ($($Choices -join ' / ')) [$Default]").Trim().ToLower()
        if ($reply -eq '') { return $Default }
        if ($Choices -contains $reply) { return $reply }
        Write-Host "     Please answer $($Choices -join ', ')."
    }
}

if (-not $listOnly -and $interactive -and ($Setup -or $missing -or -not $personasKnown)) {
    Write-Host "`nA few questions about this machine (saved to $ProfileFile; Enter keeps the [default]):" -ForegroundColor Cyan
    if (Test-AskPersona $PSBoundParameters) {
        $personas = @(Read-PersonaChoice $knownPersonas $personas)
        $personasKnown = $true
    }
    Write-Host '  Hardening: none leaves Windows alone; standard removes preinstalled apps, telemetry, ads,'
    Write-Host '  Copilot/Recall and clutter and tightens security; aggressive also removes every store app'
    Write-Host '  outside an allowlist and Edge, cuts background services and startup apps, and sets'
    Write-Host '  Start/taskbar pins and Brave as the default browser, and saves battery hard when unplugged.'
    $answers.hardenLevel = Read-Choice -Question 'How hard should Windows be debloated and hardened?' -Choices $levels -Default $answers.hardenLevel
    if ($answers.hardenLevel -ne 'none') {
        $answers.keepOneDrive = Ask 'Keep OneDrive?' $answers.keepOneDrive
        $answers.keepXbox = Ask 'Keep the Xbox app and Game Bar?' $answers.keepXbox
        $answers.taskbarLeft = Ask 'Move the taskbar icons to the left?' $answers.taskbarLeft
    }
    if ($answers.hardenLevel -eq 'aggressive') {
        $answers.keepPrinting = Ask 'Keep printing and scanning?' $answers.keepPrinting
        $answers.keepBluetooth = Ask 'Keep Bluetooth?' $answers.keepBluetooth
        $answers.keepHello = Ask 'Keep Windows Hello (face/fingerprint sign-in)?' $answers.keepHello
        $answers.keepRemote = Ask 'Keep Remote Desktop, file sharing and mobile hotspot?' $answers.keepRemote
    }
    Write-Host ''
}
if (-not $listOnly -and ($Setup -or $missing -or $personasGiven -or $presetGiven -or ($interactive -and $personasKnown -and -not $personasSaved))) {
    New-Item -ItemType Directory -Force -Path $StateDir | Out-Null
    # Without a personas answer the file omits it, so a later run with a terminal asks.
    $toSave = [ordered]@{} + $answers
    if ($presetName) { $toSave.preset = $presetName }
    $samePersonas = $presetName -and -not (Compare-Object @($personas) @($presetPersonas))
    if ($personasKnown -and -not $samePersonas) { $toSave.personas = @($personas) }
    $toSave | ConvertTo-Json | Set-Content -Encoding UTF8 $ProfileFile
    if (-not $interactive) { Write-Host "Saved default answers to $ProfileFile (rerun with -Setup to change them)." -ForegroundColor DarkCyan }
}

# --- Apps --------------------------------------------------------------------------
if ($ListPackages -or $Plan -or -not $SkipApps) {
    if (-not $PackagesFile) { $PackagesFile = Get-RepoFile 'config/windows/packages.json' }
    $list = Resolve-PackageList -List (Get-Content -Raw $PackagesFile | ConvertFrom-Json) -Selected $personas `
        -KnownPersonas $knownPersonas -Skip $skipIds -Extra $extraIds
    $packageIds = @($list.Sources.Packages.PackageIdentifier | Select-Object -Unique)
    if ($ListPackages) { return $packageIds }
}

# What harden.ps1 is called with, from the answers and config.json.
function Get-HardenParameter {
    $a = [ordered]@{ Level = $answers.hardenLevel; KeepOneDrive = $answers.keepOneDrive; KeepXbox = $answers.keepXbox; TaskbarLeft = $answers.taskbarLeft }
    if ($answers.hardenLevel -eq 'aggressive') { $a.Keep = [string[]]@($keepGroups.Keys | Where-Object { $answers[$keepGroups[$_]] }) }
    if ($hardenSkip) { $a.Skip = [string[]]$hardenSkip }
    return $a
}
if ($ListHarden) {
    Get-HardenParameter | ConvertTo-Json
    return
}

# --- The preview, and the question (spec 0021) ----------------------------------------
$planned = @{ Config = -not $SkipConfigs -and -not $local.skipConfigs; Wsl = -not $SkipWsl; Distro = $Distro }
if (-not $SkipApps) { $planned.Package = $packageIds }
if (-not $SkipHarden) { $planned.HardenLevel = $answers.hardenLevel }
Write-Host "`nThis will set up:" -ForegroundColor Cyan
Get-PlanLine @planned | ForEach-Object { Write-Host $_ }
Write-Host '  What is already in place is left alone.'
if ($Plan) { Write-Host 'Nothing was changed.'; return }
if (-not $Yes) {
    if (-not $interactive) { throw 'Nobody to ask, so nothing was changed. Run it again with -Yes to apply this.' }
    if (-not (Ask 'Apply these changes?' $false)) { Write-Host 'Nothing was changed.'; return }
}

if (-not $SkipApps -and -not (Get-Command winget -ErrorAction SilentlyContinue)) {
    # Fresh VMs and Windows Server images can lack winget; the rest still runs.
    Write-Warning 'winget was not found, so apps are skipped. Install "App Installer" from the Microsoft Store (or update Windows), then run this again.'
    $SkipApps = $true
}
if (-not $SkipApps) {
    if (-not $PackagesFile) { $PackagesFile = Get-RepoFile 'config/windows/packages.json' }
    if ($personas -or $skipIds -or $extraIds) {
        # Resolve the base list, personas and config.json into a copy for winget.
        $list = Resolve-PackageList -List (Get-Content -Raw $PackagesFile | ConvertFrom-Json) -Selected $personas `
            -KnownPersonas $knownPersonas -Skip $skipIds -Extra $extraIds
        $PackagesFile = Join-Path $env:TEMP 'dotfiles-packages.local.json'
        [IO.File]::WriteAllText($PackagesFile, ($list | ConvertTo-Json -Depth 6))  # UTF-8, no BOM
    }
    Write-Host 'Installing winget packages (installed ones are skipped)...' -ForegroundColor Cyan
    winget import --import-file $PackagesFile --no-upgrade --ignore-unavailable `
        --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "winget import reported problems (exit code $LASTEXITCODE); see the output above."
    }
}

# --- Configs: the same files as on Linux, linked from the repo -------------------------
# A link to a repo file, so `git pull` updates it. Whatever was there is kept as .bak.
function Install-ConfigLink([string]$Source, [string]$Target) {
    if (-not (Test-Path -LiteralPath $Source)) { Write-Warning "missing in the repo: $Source"; return }
    $item = Get-Item -LiteralPath $Target -Force -ErrorAction SilentlyContinue
    if ($item -and $item.LinkType -eq 'SymbolicLink' -and $item.Target -eq $Source) { return }
    if ($item) {
        # Delete only the link: Remove-Item on a directory link would walk into its target.
        if ($item.LinkType -and $item.PSIsContainer) { [IO.Directory]::Delete($Target) }
        elseif ($item.LinkType) { [IO.File]::Delete($Target) }
        else { Move-Item -LiteralPath $Target -Destination "$Target.bak" -Force }
    }
    New-Item -ItemType Directory -Force -Path (Split-Path $Target) | Out-Null
    New-Item -ItemType SymbolicLink -Path $Target -Target $Source | Out-Null
    Write-Host "  linked $Target" -ForegroundColor Green
}

# The repo on disk: this script's checkout, or a clone when it was piped through iex.
function Get-RepoRoot {
    if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot '..\config\modules'))) { return (Resolve-Path (Join-Path $PSScriptRoot '..')).Path }
    $root = Join-Path $env:USERPROFILE 'dotfiles'
    if (Test-Path (Join-Path $root 'config\modules')) { return $root }
    $old = Test-Path (Join-Path $root '.git')
    # winget just installed git; this session's PATH predates it.
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { return $null }
    if ($old -and -not (Move-OldClone $root)) { return $null }
    git clone --quiet $RepoUrl $root
    if ($LASTEXITCODE -ne 0) { return $null }
    return $root
}

if ($NoDotsAlias) {
    # The profile reads this; a user variable, so every new PowerShell window sees it.
    [Environment]::SetEnvironmentVariable('DOTFILES_DOTS_ALIAS', '0', 'User')
    Write-Host '  dots: left out of the PowerShell profile (DOTFILES_DOTS_ALIAS=0)' -ForegroundColor Green
}

if (-not $SkipConfigs -and -not $local.skipConfigs) {
    Write-Host 'Linking config files...' -ForegroundColor Cyan
    $repo = Get-RepoRoot
    if (-not $repo) {
        Write-Warning 'Config files skipped: the repo could not be downloaded (see above, or git is not installed yet). Run this again.'
    } else {
        $docs = [Environment]::GetFolderPath('MyDocuments')
        # repo path -> where the Windows build of the tool reads it
        $links = @(
            @('config\modules\nvim\.config\nvim', (Join-Path $env:LOCALAPPDATA 'nvim'))
            @('config\modules\starship\.config\starship.toml', (Join-Path $HOME '.config\starship.toml'))
            @('config\modules\lazygit\.config\lazygit\config.yml', (Join-Path $env:LOCALAPPDATA 'lazygit\config.yml'))
            @('config\modules\git\.config\git\config', (Join-Path $HOME '.config\git\config'))
            @('config\modules\git\.config\git\ignore', (Join-Path $HOME '.config\git\ignore'))
            @('config\windows\home\terminal\dotfiles.json', (Join-Path $env:LOCALAPPDATA 'Microsoft\Windows Terminal\Fragments\dotfiles\dotfiles.json'))
            @('config\windows\home\powershell\profile.ps1', (Join-Path $docs 'PowerShell\Microsoft.PowerShell_profile.ps1'))
            @('config\windows\home\powershell\profile.ps1', (Join-Path $docs 'WindowsPowerShell\Microsoft.PowerShell_profile.ps1'))
        )
        foreach ($link in $links) { Install-ConfigLink (Join-Path $repo $link[0]) $link[1] }
    }
}

# --- WSL ---------------------------------------------------------------------------
$restartNeeded = $false
if (-not $SkipWsl) {
    foreach ($feature in 'Microsoft-Windows-Subsystem-Linux', 'VirtualMachinePlatform', 'HypervisorPlatform') {
        if ((Get-WindowsOptionalFeature -Online -FeatureName $feature).State -ne 'Enabled') {
            Write-Host "Enabling $feature..." -ForegroundColor Yellow
            $result = Enable-WindowsOptionalFeature -Online -FeatureName $feature -All -NoRestart
            $restartNeeded = $restartNeeded -or $result.RestartNeeded
        }
    }
    # `wsl --list` prints UTF-16; strip the NULs before comparing names.
    $distros = (wsl.exe --list --quiet 2>$null) -replace "`0", '' | Where-Object { $_ }
    if ($distros -notcontains $Distro) {
        Write-Host "Installing WSL distro $Distro..." -ForegroundColor Yellow
        wsl.exe --install --distribution $Distro --no-launch
    }
}

# --- Debloat and harden: once, then again when harden.ps1 or the answers change ----
if (-not $SkipHarden -and $answers.hardenLevel -ne 'none') {
    $script = Get-RepoFile 'windows/harden.ps1'
    $data = Get-RepoFile 'config/windows/harden.json'
    $sha = [Security.Cryptography.SHA256]::Create()
    $settings = @{ answers = $answers; skip = $hardenSkip } | ConvertTo-Json -Compress -Depth 4
    $bytes = [IO.File]::ReadAllBytes($script) + [IO.File]::ReadAllBytes($data) + [Text.Encoding]::UTF8.GetBytes($settings)
    $fingerprint = [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '').Substring(0, 16)
    $state = Read-Json $StateFile
    if ($state -and $state.harden -eq $fingerprint -and -not $RerunHarden) {
        Write-Host 'Debloat and hardening: done earlier (rerun with -RerunHarden).' -ForegroundColor DarkGray
    } else {
        Write-Host 'Debloating and hardening Windows...' -ForegroundColor Cyan
        $hardenArgs = Get-HardenParameter
        $hardenArgs.DataFile = $data
        & $script @hardenArgs
        New-Item -ItemType Directory -Force -Path $StateDir | Out-Null
        @{ harden = $fingerprint; at = (Get-Date).ToString('s') } | ConvertTo-Json | Set-Content -Encoding UTF8 $StateFile
        $restartNeeded = $true
    }
}

# --- The end: restart if needed, then the Linux half ----------------------------------
Write-Host "`nWindows is set up." -ForegroundColor Green
if ($SkipWsl) {
    if ($restartNeeded) { Write-Warning 'Restart Windows to finish.' }
    return
}
if ($restartNeeded) {
    $next = @{ Resume = [switch]$true; Distro = $Distro; Yes = $Yes }
    if ($Link) { $next.Link = $Link }
    Register-Resume (Get-RelaunchCommand -ScriptPath $scriptPath -Bound $next)
    Write-Host 'Windows has to restart. The Linux setup then starts by itself when you sign in.' -ForegroundColor Cyan
    if ($interactive -and (Ask 'Save your work first. Restart now?' $false)) { Restart-Computer }
    else { Write-Warning 'Restart Windows when you are ready.' }
    return
}
if (Invoke-LinuxSetup -Distro $Distro -Command $linuxCommand) {
    Write-Host "`nAll done. Open Ubuntu from the Start menu and try: dots status" -ForegroundColor Green
}
