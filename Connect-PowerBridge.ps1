param(
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^tunnel_[A-Za-z0-9_-]{8,100}$')]
    [string] $TunnelId
)

$ErrorActionPreference = 'Stop'
$bridge = Join-Path $PSScriptRoot 'PowerBridge.ps1'
$Host.UI.RawUI.WindowTitle = 'PowerBridge - private tunnel key'

Write-Host 'Paste the dedicated PowerBridge Runtime key at the masked prompt.'
& $bridge start
& $bridge tunnel-configure -TunnelId $TunnelId
& $bridge tunnel-doctor
& $bridge tunnel-run
