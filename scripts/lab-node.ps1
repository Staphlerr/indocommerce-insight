<#
.SYNOPSIS
Explicitly stop, start, or inspect one existing CockroachDB container over SSH.
.EXAMPLE
.\scripts\lab-node.ps1 -Action Status -Node cockroach3
.EXAMPLE
.\scripts\lab-node.ps1 -Action Stop -Node cockroach3
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Status', 'Stop', 'Start')][string]$Action,
    [Parameter(Mandatory)][ValidatePattern('^cockroach[1-7]$')][string]$Node,
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9._-]*$')][string]$SshHost = 'localhost',
    [ValidateRange(1,65535)][int]$SshPort = 2222,
    [ValidatePattern('^[a-zA-Z0-9_][a-zA-Z0-9_-]*$')][string]$SshUser = 'banjut',
    [switch]$Abrupt
)
$ErrorActionPreference = 'Stop'
$remoteCommand = switch ($Action) {
    'Status' { "podman inspect --format '{{.Name}} {{.State.Status}}' $Node" }
    'Stop' { if ($Abrupt) { "podman kill --signal KILL $Node" } else { "podman stop --time 10 $Node" } }
    'Start' { "podman start $Node" }
}
Write-Host "$Action on $Node through ${SshUser}@${SshHost}:$SshPort. No containers or volumes are removed."
& ssh -4 -p $SshPort -o ConnectTimeout=10 -T "${SshUser}@${SshHost}" $remoteCommand
if ($LASTEXITCODE -ne 0) { throw 'Node action failed. Inspect the SSH/Podman output above.' }
