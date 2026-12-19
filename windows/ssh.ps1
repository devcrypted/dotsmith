#Requires -Version 5.1
<#
.SYNOPSIS
    Set up an SSH key on this Windows machine (spec 0017), safely.
.DESCRIPTION
    Windows is the untrusted machine, so by default this makes a NEW key just for GitHub
    (id_ed25519_github) and never installs your main ("master") key. Installing it needs
    -FromFile together with -AllowMaster.

    The folder and key get owner-only permissions with icacls, the OpenSSH Authentication
    Agent service is set to start automatically, and ~/.ssh/config gets a marked block with
    AddKeysToAgent. A key that already exists is never overwritten (-Force backs it up first).
    Safe to rerun.
.PARAMETER DryRun
    List what would happen and change nothing.
.PARAMETER FromFile
    Install this existing private key (refused unless -AllowMaster).
.PARAMETER AllowMaster
    Allow your main key on this machine.
.PARAMETER Name
    The key's file name under ~/.ssh (default: id_ed25519_github, or id_ed25519 with -FromFile).
.PARAMETER Comment
    The new key's comment (default: user@computer).
.PARAMETER Force
    Replace a key that exists, after backing it up with a timestamp.
.PARAMETER SshDir
    The folder (default: ~/.ssh).
#>
[CmdletBinding()]
param(
    [switch]$DryRun,
    [string]$FromFile,
    [switch]$AllowMaster,
    [string]$Name,
    [string]$Comment,
    [switch]$Force,
    [string]$SshDir
)

$ErrorActionPreference = 'Stop'
$BlockBegin = '# >>> dotsmith ssh >>>'
$BlockEnd = '# <<< dotsmith ssh <<<'

# What this run would do: a plain object, so the tests need no Windows.
function Get-SshPlan {
    [CmdletBinding()]
    param([string]$SshDir, [string]$FromFile, [switch]$AllowMaster, [string]$Name, [switch]$KeyExists, [switch]$Force)
    $master = [bool]$FromFile
    if (-not $Name) { $Name = if ($master) { 'id_ed25519' } else { 'id_ed25519_github' } }
    $plan = [pscustomobject]@{
        Mode = 'generate'; Name = $Name; KeyPath = [IO.Path]::Combine($SshDir, $Name); Refused = $false; Reason = ''
    }
    if ($KeyExists -and -not $Force) { $plan.Mode = 'present'; return $plan }
    if ($master) {
        $plan.Mode = 'existing'
        if (-not $AllowMaster) {
            $plan.Refused = $true
            $plan.Reason = 'Windows is an untrusted machine: installing your main key here needs -AllowMaster. ' +
                'Run without -FromFile to make a separate GitHub-only key instead.'
        }
    }
    $plan
}

# icacls arguments that leave only the user with access (no inheritance, no other groups).
function Get-AclArgument {
    [CmdletBinding()]
    [OutputType([System.Array])]
    param([string]$Path, [string]$User, [switch]$Directory)
    $grant = if ($Directory) { "${User}:(OI)(CI)F" } else { "${User}:(F)" }
    @($Path, '/inheritance:r', '/grant:r', $grant)
}

function Get-AgentStep {
    @('Set-Service ssh-agent -StartupType Automatic', 'Start-Service ssh-agent')
}

function Get-ConfigBlock([string]$Name) {
    "$BlockBegin`nHost *`n    AddKeysToAgent yes`n    IdentityFile ~/.ssh/$Name`n$BlockEnd`n"
}

# Add or refresh the marked block; text outside it is untouched. $true when the file changed.
function Set-ConfigBlock {
    [CmdletBinding(SupportsShouldProcess)]
    param([string]$Path, [string]$Name)
    $block = Get-ConfigBlock $Name
    $text = if (Test-Path $Path) { [IO.File]::ReadAllText($Path) } else { '' }
    $start = $text.IndexOf($BlockBegin)
    $end = $text.IndexOf($BlockEnd)
    if ($start -ge 0 -and $end -gt $start) {
        $new = $text.Substring(0, $start) + $block + $text.Substring($end + $BlockEnd.Length).TrimStart("`r", "`n")
    } else {
        $sep = if ($text -and -not $text.EndsWith("`n`n")) { "`n" } else { '' }
        $new = $text + $sep + $block
    }
    if ($new -eq $text) { return $false }
    if ($PSCmdlet.ShouldProcess($Path, 'write the dotsmith ssh block')) { [IO.File]::WriteAllText($Path, $new) }
    $true
}

function Write-Step([string]$Text) {
    if ($DryRun) { Write-Host "  would: $Text" -ForegroundColor Yellow } else { Write-Host "  $Text" -ForegroundColor Green }
}

# Dot-sourced (by the tests): stop here, with the functions defined and nothing changed.
if ($MyInvocation.InvocationName -eq '.') { return }

if (-not $SshDir) { $SshDir = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.ssh' }
$probe = Get-SshPlan -SshDir $SshDir -FromFile $FromFile -AllowMaster:$AllowMaster -Name $Name -Force:$Force
$exists = (Test-Path $probe.KeyPath)
$plan = Get-SshPlan -SshDir $SshDir -FromFile $FromFile -AllowMaster:$AllowMaster -Name $Name -KeyExists:$exists -Force:$Force

if ($plan.Refused) {
    Write-Host "error: $($plan.Reason)" -ForegroundColor Red
    exit 2
}
if ($plan.Mode -eq 'present') {
    Write-Host "$($plan.KeyPath) already exists: left as it is (-Force replaces it, after a backup)"
    exit 0
}
$user = "$([Environment]::UserDomainName)\$([Environment]::UserName)"
$pub = "$($plan.KeyPath).pub"
if (-not $Comment) { $Comment = "$([Environment]::UserName)@$([Environment]::MachineName)" }

if ($DryRun) {
    if ($exists) { Write-Step "back $($plan.KeyPath) up with a timestamp" }
    Write-Step "make $SshDir with owner-only permissions (icacls)"
    if ($plan.Mode -eq 'generate') {
        Write-Step "run: ssh-keygen -t ed25519 -a 100 -C $Comment -f $($plan.KeyPath) (asks for a passphrase)"
    } else {
        Write-Step "copy $FromFile to $($plan.KeyPath) (owner-only), check it with ssh-keygen -y, write the .pub"
    }
    Write-Step 'add the dotsmith block to ~/.ssh/config'
    Get-AgentStep | ForEach-Object { Write-Step $_ }
    Write-Step "ssh-add $($plan.KeyPath)"
    return
}

if ($exists) {
    $stamp = Get-Date -Format 'yyyyMMddHHmmss'
    foreach ($f in @($plan.KeyPath, $pub)) {
        if (Test-Path $f) { Move-Item $f "$($plan.KeyPath).bak-$stamp$([IO.Path]::GetExtension($f) -replace '^$','')" }
    }
}
if (-not (Test-Path $SshDir)) { New-Item -ItemType Directory -Path $SshDir | Out-Null }
& icacls @(Get-AclArgument -Path $SshDir -User $user -Directory) | Out-Null

if ($plan.Mode -eq 'generate') {
    & ssh-keygen -t ed25519 -a 100 -C $Comment -f $plan.KeyPath
    if ($LASTEXITCODE -ne 0) { Write-Host 'error: ssh-keygen did not make a key' -ForegroundColor Red; exit 4 }
} else {
    Copy-Item -LiteralPath $FromFile -Destination $plan.KeyPath
    & icacls @(Get-AclArgument -Path $plan.KeyPath -User $user) | Out-Null
    $derived = & ssh-keygen -y -P '""' -f $plan.KeyPath 2>$null
    if ($LASTEXITCODE -ne 0) { $derived = & ssh-keygen -y -f $plan.KeyPath }  # encrypted: asks for the passphrase
    if ($LASTEXITCODE -ne 0 -or -not $derived) {
        Remove-Item $plan.KeyPath -Force
        Write-Host 'error: that is not a usable private key' -ForegroundColor Red
        exit 4
    }
    Set-Content -Path $pub -Value $derived
}
& icacls @(Get-AclArgument -Path $plan.KeyPath -User $user) | Out-Null
Write-Step "key ready: $($plan.KeyPath)"
if (Test-Path $pub) { Write-Host (Get-Content $pub -Raw) }
if ($plan.Mode -eq 'generate') { Write-Host 'Add it to GitHub: https://github.com/settings/ssh/new  (nothing was uploaded)' }

if (Set-ConfigBlock -Path (Join-Path $SshDir 'config') -Name $plan.Name) { Write-Step 'updated ~/.ssh/config' }
& icacls @(Get-AclArgument -Path (Join-Path $SshDir 'config') -User $user) | Out-Null

$agent = Get-Service ssh-agent -ErrorAction SilentlyContinue
if ($agent) {
    try {
        Set-Service ssh-agent -StartupType Automatic
        Start-Service ssh-agent
        & ssh-add $plan.KeyPath
    } catch {
        Write-Host "note: could not start the OpenSSH agent ($($_.Exception.Message)); run these in an elevated PowerShell:"
        Get-AgentStep | ForEach-Object { Write-Host "  $_" }
    }
} else {
    Write-Host 'note: the OpenSSH Authentication Agent service is not installed (Settings > Optional features > OpenSSH Client).'
}
