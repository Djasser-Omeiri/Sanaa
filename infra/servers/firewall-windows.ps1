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
#
# Tailscale for Windows creates its own rule "Tailscale-In", which allows EVERY port from every
# Tailscale address, and creates it again each time Tailscale starts. An allow rule cannot
# narrow it, but in Windows Firewall a block rule always wins over an allow rule. So, for the
# Tailscale addresses (100.64.0.0/10) only:
#   - each port open to some PCs only gets a block rule for every OTHER Tailscale address;
#   - every TCP port that is not in the table of this PC is blocked (the database, 8004 on
#     the other PCs, anything else listening on the PC).
# The home network, localhost and the PC's other programs are not touched.
$TailnetFirst = '100.64.0.0'
$TailnetLast = '100.127.255.255'

function ConvertTo-Number([string]$ip) {
    $b = [System.Net.IPAddress]::Parse($ip).GetAddressBytes()
    return ([uint64]$b[0] -shl 24) + ([uint64]$b[1] -shl 16) + ([uint64]$b[2] -shl 8) + [uint64]$b[3]
}
function ConvertTo-Address([uint64]$n) {
    return '{0}.{1}.{2}.{3}' -f (($n -shr 24) -band 255), (($n -shr 16) -band 255), (($n -shr 8) -band 255), ($n -band 255)
}
# The Tailscale addresses that are NOT in $allowed, as ranges "a-b".
function Get-OtherTailnetAddresses([string[]]$allowed) {
    $first = ConvertTo-Number $TailnetFirst
    $last = ConvertTo-Number $TailnetLast
    $numbers = @()
    foreach ($a in $allowed) {
        $parsed = $null
        if ([System.Net.IPAddress]::TryParse($a, [ref]$parsed)) { $numbers += ConvertTo-Number $a }
        else { Write-Warning "'$a' is not an IPv4 address: it is ignored in the block rules" }
    }
    $ranges = @()
    $start = $first
    foreach ($n in ($numbers | Sort-Object -Unique)) {
        if ($n -lt $first -or $n -gt $last) { continue }
        if ($n -gt $start) { $ranges += "$(ConvertTo-Address $start)-$(ConvertTo-Address ($n - 1))" }
        $start = $n + 1
    }
    if ($start -le $last) { $ranges += "$(ConvertTo-Address $start)-$(ConvertTo-Address $last)" }
    return $ranges
}
# Every TCP port that is NOT in $ports, as ranges "a-b".
function Get-OtherPorts([int[]]$ports) {
    $ranges = @()
    $start = 1
    foreach ($p in ($ports | Sort-Object -Unique)) {
        if ($p -gt $start) {
            if ($p - 1 -eq $start) { $ranges += "$start" } else { $ranges += "$start-$($p - 1)" }
        }
        $start = $p + 1
    }
    if ($start -le 65535) { $ranges += "$start-65535" }
    return $ranges
}

Get-NetFirewallRule -Group $Group -ErrorAction SilentlyContinue | Remove-NetFirewallRule
foreach ($r in $rules[$Server]) {
    New-NetFirewallRule -DisplayName "SANAA $Server $($r.Port) $($r.What)" -Group $Group `
        -Direction Inbound -Protocol TCP -LocalPort $r.Port -RemoteAddress $r.From `
        -Action Allow -Profile Any | Out-Null
    if ($r.From -ne 'Any') {
        New-NetFirewallRule -DisplayName "SANAA $Server $($r.Port) block the other Tailscale addresses" `
            -Group $Group -Direction Inbound -Protocol TCP -LocalPort $r.Port `
            -RemoteAddress (Get-OtherTailnetAddresses $r.From) -Action Block -Profile Any | Out-Null
    }
}
$myPorts = @($rules[$Server] | ForEach-Object { [int]$_.Port })
New-NetFirewallRule -DisplayName "SANAA $Server block every other port from Tailscale" -Group $Group `
    -Direction Inbound -Protocol TCP -LocalPort (Get-OtherPorts $myPorts) `
    -RemoteAddress "$TailnetFirst-$TailnetLast" -Action Block -Profile Any | Out-Null

Write-Host ""
Write-Host "Rules of $Server (group $Group):"
Get-NetFirewallRule -Group $Group | ForEach-Object {
    $ports = ($_ | Get-NetFirewallPortFilter).LocalPort
    $from = @(($_ | Get-NetFirewallAddressFilter).RemoteAddress)
    $portText = if ($ports.Count -gt 3) { "every port except $($myPorts -join ', ')" } else { $ports -join ', ' }
    $fromText = if ($from.Count -gt 3) { "$($from.Count) address ranges" } else { $from -join ', ' }
    '  {0,-5} {1,-42} from {2}' -f $_.Action, $portText, $fromText
}
Write-Host ""
Write-Host 'Block rules win over allow rules (Tailscale-In included). Undo everything with -Remove.'
