<#
.SYNOPSIS
  Windows firewall of a SANAA server (task M6.1): open only the ports of this PC, only to the
  PCs that need them. Run it once, in PowerShell as Administrator, on S1 (with S5), S2 and S4.

.DESCRIPTION
  - Turns the firewall on for every profile, with incoming connections blocked by default.
  - Disables the broad "allow" rules that Docker Desktop created when it was installed (they
    let any address reach every published port), and remembers them for -Remove.
  - Adds one rule per port of this PC (group "SANAA"), limited to the allowed addresses.
  The table is the one of docs/servers.md and infra/servers/ports.py.
  The addresses come from infra/env/servers.env (git-ignored); nothing secret is written.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File infra\servers\firewall-windows.ps1 -Server S2
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File infra\servers\firewall-windows.ps1 -Server S2 -Remove
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet('S1', 'S2', 'S4')][string]$Server,
    [switch]$Remove,
    [string]$EnvFile = ''
)
$ErrorActionPreference = 'Stop'
# Windows PowerShell 5.1 can leave $PSScriptRoot empty in param() defaults: find the folder here.
$scriptDir = $PSScriptRoot
if (-not $scriptDir) { $scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path }
if (-not $scriptDir) { $scriptDir = Join-Path (Get-Location) 'infra\servers' }
if (-not $EnvFile) { $EnvFile = Join-Path $scriptDir '..\env\servers.env' }
$Group = 'SANAA'
$StateDir = Join-Path $env:ProgramData 'sanaa'
$StateFile = Join-Path $StateDir 'disabled-docker-rules.txt'

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { throw 'Run this script in PowerShell as Administrator.' }

function Restore-DockerRules {
    if (Test-Path $StateFile) {
        foreach ($name in Get-Content $StateFile) {
            if ($name) {
                try { Enable-NetFirewallRule -Name $name -ErrorAction Stop; Write-Host "re-enabled: $name" }
                catch { Write-Host "already gone: $name" }
            }
        }
        Remove-Item $StateFile
    }
}

if ($Remove) {
    Get-NetFirewallRule -Group $Group -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    Restore-DockerRules
    Write-Host "Removed the SANAA rules of $Server and re-enabled the Docker Desktop rules."
    return
}

# The addresses of infra/env/servers.env
if (-not (Test-Path $EnvFile)) { throw "$EnvFile is missing: copy infra\env\servers.env.example and fill it in." }
$values = @{}
foreach ($line in Get-Content $EnvFile) {
    if ($line -match '^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$') { $values[$Matches[1]] = $Matches[2] }
}
$addr = @{}
foreach ($pc in 'S1', 'S2', 'S3', 'S4') {
    $a = $values["$($pc)_ADDRESS"]
    if (-not $a -or $a -match 'x') { throw "$($pc)_ADDRESS is not filled in $EnvFile." }
    $addr[$pc] = $a
}
$extra = @()
if ($values['TEAM_EXTRA']) { $extra = $values['TEAM_EXTRA'].Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ } }
$team = @($addr.S1, $addr.S2, $addr.S3, $addr.S4) + $extra

# The table of docs/servers.md: port, what, allowed addresses ('Any' = everyone).
$rules = @{
    'S1' = @(
        @{ Port = 80;    What = 'Traefik';                   From = 'Any' },
        @{ Port = 8081;  What = 'Traefik dashboard';         From = $team },
        @{ Port = 8500;  What = 'Consul';                    From = $team },
        @{ Port = 15672; What = 'RabbitMQ page';             From = $team },
        @{ Port = 5672;  What = 'RabbitMQ AMQP';             From = @($addr.S2, $addr.S3, $addr.S4) },
        @{ Port = 8004;  What = 'notifications (S5)';        From = @($addr.S1) }
    )
    'S2' = @(@{ Port = 8001; What = 'auth'; From = @($addr.S1, $addr.S3, $addr.S4) })
    'S4' = @(@{ Port = 8003; What = 'jobs'; From = @($addr.S1) })
}

# 1. The firewall is on everywhere and blocks what no rule allows.
Set-NetFirewallProfile -Profile Domain, Private, Public -Enabled True -DefaultInboundAction Block

# 2. Docker Desktop's own allow rules (any address, any port of its backend): disabled.
New-Item -ItemType Directory -Force $StateDir | Out-Null
$dockerRules = Get-NetFirewallApplicationFilter -All |
    Where-Object { $_.Program -match 'docker|vpnkit|wslrelay' } |
    Get-NetFirewallRule |
    Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Allow' -and $_.Enabled -eq 'True' }
foreach ($rule in $dockerRules) {
    Disable-NetFirewallRule -Name $rule.Name
    Add-Content -Path $StateFile -Value $rule.Name
    Write-Host "disabled Docker Desktop rule: $($rule.DisplayName)"
}

# 3. The SANAA rules of this PC (old ones replaced).
Get-NetFirewallRule -Group $Group -ErrorAction SilentlyContinue | Remove-NetFirewallRule
foreach ($r in $rules[$Server]) {
    New-NetFirewallRule -DisplayName "SANAA $Server $($r.Port) $($r.What)" -Group $Group `
        -Direction Inbound -Protocol TCP -LocalPort $r.Port -RemoteAddress $r.From `
        -Action Allow -Profile Any | Out-Null
}

Write-Host ""
Write-Host "Rules of $Server (group $Group):"
Get-NetFirewallRule -Group $Group | ForEach-Object {
    $port = ($_ | Get-NetFirewallPortFilter).LocalPort
    $from = ($_ | Get-NetFirewallAddressFilter).RemoteAddress -join ', '
    '  {0,-6} from {1}' -f $port, $from
}
Write-Host ""
Write-Host 'Every other incoming connection is blocked. Undo with -Remove.'
