<#
.SYNOPSIS
Forward a local SQL port through SSH to an existing Podman CockroachDB container.
.DESCRIPTION
Starts a temporary Podman SQL relay bound to the SSH server's loopback address,
then forwards the local SQL port through SSH. Existing DB containers are not restarted.
Start the team's Docker wstunnel command first and leave it running. The
default SSH endpoint is localhost:2222, forwarded by that container.
Podman chooses an unused remote port by default. Enter the existing SSH password
twice: once to start/discover the relay, then to forward SQL. Wait for RELAY READY.
Ctrl+C closes the tunnel; the remote script attempts to stop its own relay.
Run Django in another PowerShell window.
.EXAMPLE
.\scripts\connect_cockroach.ps1
.EXAMPLE
.\scripts\connect_cockroach.ps1 -SshHost banjut.warokponorogo.id -SshPort 12122
.EXAMPLE
.\scripts\connect_cockroach.ps1 -AddressFamily Auto -SshVerbose
#>
[CmdletBinding()]
param(
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9._-]*$')]
    [string]$SshHost = 'localhost',
    [ValidateRange(1, 65535)]
    [int]$SshPort = 2222,
    [ValidateSet('IPv4', 'IPv6', 'Auto')]
    [string]$AddressFamily = 'IPv4',
    [switch]$SshVerbose,
    [switch]$LoadBalance,
    [ValidatePattern('^[a-zA-Z0-9_][a-zA-Z0-9_-]*$')]
    [string]$SshUser = 'banjut',
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9_.-]*$')]
    [string]$ContainerName = 'cockroach1',
    [ValidatePattern('^[a-zA-Z_][a-zA-Z0-9_]*$')]
    [string]$ContainerNetwork = 'cockroachdb_default',
    [ValidateRange(1, 65535)]
    [int]$LocalPort = 26257,
    [ValidateRange(0, 65535)]
    [int]$RemotePort = 0,
    [ValidateRange(1, 65535)]
    [int]$SqlPort = 26257
)

$ErrorActionPreference = 'Stop'
if (!(Get-Command ssh -ErrorAction SilentlyContinue)) {
    throw 'OpenSSH client is required.'
}
if (Get-NetTCPConnection -State Listen -LocalPort $LocalPort -ErrorAction SilentlyContinue) {
    throw "Local port $LocalPort is occupied. Choose another port with -LocalPort."
}

$sshTarget = "${SshUser}@${SshHost}"
$sshOptions = @('-p', "$SshPort", '-o', 'ConnectTimeout=10')
if ($AddressFamily -eq 'IPv4') { $sshOptions += '-4' }
if ($AddressFamily -eq 'IPv6') { $sshOptions += '-6' }
if ($SshVerbose) { $sshOptions += '-v' }
$relayName = 'indocommerce-sql-relay-' + [Guid]::NewGuid().ToString('N').Substring(0, 12)
$relayScriptPath = Join-Path $PSScriptRoot 'cockroach_relay.sh'
if (!(Test-Path -LiteralPath $relayScriptPath)) { throw 'Missing scripts/cockroach_relay.sh' }
$relayScript = [System.IO.File]::ReadAllText($relayScriptPath).Replace("`r", '')
$haproxyConfig = ''
if ($LoadBalance) {
    $configPath = Join-Path $PSScriptRoot 'haproxy-lab.cfg'
    $haproxyConfig = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes([System.IO.File]::ReadAllText($configPath).Replace("`r", '')))
}
function Get-RelayRemoteCommand {
    param([ValidateSet('start', 'hold')][string]$Phase)
    # All interpolated values have restricted character sets or integer validation.
    $mode = if ($LoadBalance) { 'haproxy' } else { 'socat' }
    $remoteScript = "PHASE='$Phase'`nRELAY_NAME='$relayName'`nTARGET_CONTAINER='$ContainerName'`nTARGET_NETWORK='$ContainerNetwork'`nREMOTE_PORT='$RemotePort'`nSQL_PORT='$SqlPort'`nRELAY_MODE='$mode'`nHAPROXY_CONFIG='$haproxyConfig'`n" + $relayScript
    $encodedScript = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($remoteScript))
    # Base64 avoids nested PowerShell/Windows/OpenSSH/POSIX quoting and CRLF issues.
    return "printf %s $encodedScript | base64 -d | sh"
}
Write-Host "SSH target: ${sshTarget}:$SshPort ($AddressFamily)"
if ($SshHost -in @('localhost', '127.0.0.1')) {
    Write-Host 'Keep the Docker wstunnel terminal running while this script connects through its local SSH port.'
}
Write-Host "Starting temporary relay $relayName in Podman network $ContainerNetwork."
if ($LoadBalance) { Write-Host 'Load-balanced mode: cockroach1 through cockroach7, readiness check on port 8080.' }
if ($RemotePort -eq 0) {
    Write-Host 'Podman will allocate an unused server port automatically.'
} else {
    Write-Host "Using explicitly requested server port $RemotePort. Omit -RemotePort for automatic allocation."
}
Write-Host 'SSH password prompt 1 of 2: start the relay and discover its allocated port.'
$startOutput = @(& ssh @sshOptions -T $sshTarget (Get-RelayRemoteCommand -Phase start))
$startExitCode = $LASTEXITCODE
foreach ($line in $startOutput) { Write-Host $line }
if ($startExitCode -ne 0) {
    throw "Relay startup failed. Check the SSH/Podman output above. Session cleanup if needed: podman stop $relayName"
}
$portLines = @($startOutput | Where-Object { $_ -match '^RELAY_PORT=[0-9]+$' })
if ($portLines.Count -ne 1) {
    throw "Relay did not return exactly one port mapping. Session cleanup: podman stop $relayName"
}
$allocatedPort = 0
if (![int]::TryParse($portLines[0].Substring('RELAY_PORT='.Length), [ref]$allocatedPort) -or $allocatedPort -lt 1 -or $allocatedPort -gt 65535) {
    throw "Relay returned an invalid port mapping. Session cleanup: podman stop $relayName"
}
Write-Host "Forwarding laptop 127.0.0.1:$LocalPort to server 127.0.0.1:$allocatedPort through SSH."
Write-Host 'Keep this window open. Wait for RELAY READY before testing Django.'
Write-Host 'Use these .env values for the existing insecure dev cluster:'
Write-Host "COCKROACH_DATABASE_URL=postgresql://root@127.0.0.1:$LocalPort/transactions?sslmode=disable"
Write-Host 'COCKROACH_ALLOW_INSECURE_LOCAL=true'
Write-Host 'Then run: python manage.py check_cockroach --tables'
Write-Host 'SSH password prompt 2 of 2: open the SQL tunnel. Ctrl+C closes this session.'
& ssh @sshOptions -T -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 `
    -L "127.0.0.1:${LocalPort}:127.0.0.1:${allocatedPort}" $sshTarget (Get-RelayRemoteCommand -Phase hold)
if ($LASTEXITCODE -ne 0) {
    throw "SQL tunnel/relay exited with an error. Check the SSH/Podman output above. Remote cleanup for this session, if needed: podman stop $relayName"
}
