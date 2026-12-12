param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('install','install-tunnel','start','status','shutdown','stop','resume','rotate-local','rotate-tunnel',
                 'enable-startup','disable-startup','tunnel-configure','tunnel-doctor','tunnel-run')]
    [string] $Action,
    [string] $TunnelId
)

$ErrorActionPreference = 'Stop'
$runtime = Join-Path $PSScriptRoot '.powerbridge'
$state = Join-Path $runtime 'state'
$python = Join-Path $runtime '.venv\Scripts\python.exe'
$bridge = Join-Path $PSScriptRoot 'bridge.py'
$tunnel = Join-Path $runtime 'tunnel\tunnel-client.exe'
$profile = Join-Path $state 'tunnel.yaml'
$protectedKey = Join-Path $state 'tunnel-api.dpapi'
$taskName = 'PowerBridge'
$baseUrl = 'http://127.0.0.1:8765'
$env:PYTHONDONTWRITEBYTECODE = '1'

function Invoke-Bridge {
    & $python $bridge --state $state @args
    if ($LASTEXITCODE -ne 0) { throw "PowerBridge returned exit code $LASTEXITCODE." }
}

function Get-BridgeHealth {
    try {
        $key = [IO.File]::ReadAllText((Join-Path $state 'local.key')).Trim()
        $request = [Net.HttpWebRequest]::Create("$baseUrl/healthz")
        $request.Proxy = $null
        $request.Headers['Authorization'] = "Bearer $key"
        $request.Timeout = 1000
        try { $response = $request.GetResponse() }
        catch [Net.WebException] {
            $response = $_.Exception.Response
            if ($null -eq $response -or [int]$response.StatusCode -ne 503) { return $null }
        }
        try {
            $reader = New-Object IO.StreamReader($response.GetResponseStream())
            try { $result = $reader.ReadToEnd() | ConvertFrom-Json }
            finally { $reader.Dispose() }
            if ($result.service -eq 'PowerBridge') { return $result }
        }
        finally { $response.Dispose() }
    }
    catch { return $null }
}

if ($Action -eq 'install') {
    New-Item -ItemType Directory -Path $state -Force | Out-Null
    $acl = Get-Acl -LiteralPath $state
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($rule in @($acl.Access)) { $acl.RemoveAccessRuleSpecific($rule) }
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
    foreach ($identity in @($sid, [Security.Principal.SecurityIdentifier]::new('S-1-5-18'))) {
        $entry = [Security.AccessControl.FileSystemAccessRule]::new(
            $identity, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
        $acl.AddAccessRule($entry)
    }
    Set-Acl -LiteralPath $state -AclObject $acl
    if (-not (Test-Path -LiteralPath $python)) {
        & python -m venv (Join-Path $runtime '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
    }
    & $python -m pip install --disable-pip-version-check -q -r (Join-Path $PSScriptRoot 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    Invoke-Bridge init
    return
}
if ($Action -eq 'install-tunnel') {
    $architecture = switch ([System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture) {
        'X64' { 'amd64' }
        'Arm64' { 'arm64' }
        default { throw 'OpenAI supplies Windows tunnel binaries for x64 and ARM64.' }
    }
    New-Item -ItemType Directory -Path $runtime -Force | Out-Null
    $version = 'v0.0.23'
    $release = Invoke-RestMethod -Uri "https://api.github.com/repos/openai/tunnel-client/releases/tags/$version"
    $name = "tunnel-client-$version-windows-$architecture.zip"
    $asset = $release.assets | Where-Object { $_.name -eq $name }
    if (-not $asset -or $asset.digest -notmatch '^sha256:[0-9a-f]{64}$') {
        throw 'Official release archive or SHA-256 digest is missing.'
    }
    $archive = Join-Path $runtime $name
    Invoke-WebRequest -Uri "https://github.com/openai/tunnel-client/releases/download/$version/$name" -OutFile $archive -UseBasicParsing
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ine $asset.digest.Substring(7)) {
        throw 'OpenAI tunnel-client archive failed SHA-256 verification.'
    }
    Expand-Archive -LiteralPath $archive -DestinationPath (Split-Path -Parent $tunnel) -Force
    & $tunnel --version
    if ($LASTEXITCODE -ne 0) { throw 'Installed tunnel-client could not start.' }
    return
}
if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath (Join-Path $state 'local.key'))) {
    throw 'Run PowerBridge.ps1 install first.'
}

switch ($Action) {
    'start' {
        $health = Get-BridgeHealth
        if ($health) { $health; return }
        $process = Start-Process -FilePath $python -ArgumentList @('-B', ('"{0}"' -f $bridge),
            '--state', ('"{0}"' -f $state), 'serve') -WindowStyle Hidden -PassThru
        for ($i = 0; $i -lt 50; $i++) {
            Start-Sleep -Milliseconds 150
            $health = Get-BridgeHealth
            if ($health) { $health; return }
            if ($process.HasExited) { break }
        }
        throw 'PowerBridge failed to listen. See the troubleshooting guide for foreground diagnostics.'
    }
    'status' {
        $health = Get-BridgeHealth
        if ($health) { $health } else { 'PowerBridge is offline.' }
    }
    'shutdown' {
        Invoke-Bridge shutdown
        for ($i = 0; $i -lt 40; $i++) {
            if (-not (Get-BridgeHealth)) { return }
            Start-Sleep -Milliseconds 150
        }
        throw 'PowerBridge is still responding after the shutdown request.'
    }
    'stop' { Invoke-Bridge stop }
    'resume' { Invoke-Bridge resume }
    'rotate-local' { Invoke-Bridge rotate local }
    'rotate-tunnel' { Invoke-Bridge rotate tunnel }
    'enable-startup' {
        $author = [Security.Principal.WindowsIdentity]::GetCurrent().Name
        $exe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
        $argument = '-NoProfile -NonInteractive -WindowStyle Hidden -File "{0}" start' -f $PSCommandPath
        $taskAction = New-ScheduledTaskAction -Execute $exe -Argument $argument
        $trigger = New-ScheduledTaskTrigger -AtLogOn -User $author
        $principal = New-ScheduledTaskPrincipal -UserId $author -LogonType Interactive -RunLevel Limited
        $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        Register-ScheduledTask -TaskName $taskName -Action $taskAction -Trigger $trigger -Principal $principal -Settings $settings
    }
    'disable-startup' {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    }
    'tunnel-configure' {
        if ($TunnelId -notmatch '^tunnel_[A-Za-z0-9_-]{8,100}$') { throw 'Supply the dedicated OpenAI tunnel ID via -TunnelId.' }
        $secret = Read-Host -Prompt 'OpenAI tunnel runtime API key' -AsSecureString
        try { $secret | ConvertFrom-SecureString | Set-Content -LiteralPath $protectedKey -Encoding ASCII }
        finally { $secret.Dispose() }
        $keyPath = (Join-Path $state 'tunnel.key').Replace("'", "''")
        $profileText = @"
config_version: 1
control_plane:
  tunnel_id: $TunnelId
  api_key: env:CONTROL_PLANE_API_KEY
health:
  listen_addr: 127.0.0.1:8766
admin_ui:
  open_browser: false
mcp:
  oauth_discovery: disabled
  server_urls:
    - channel: main
      url: $baseUrl/mcp
  extra_headers:
    X-PowerBridge-Key: 'file:$keyPath'
  discovery_extra_headers:
    X-PowerBridge-Key: 'file:$keyPath'
"@
        [IO.File]::WriteAllText($profile, $profileText, [Text.UTF8Encoding]::new($false))
        "Tunnel profile configured. Run tunnel-doctor, then tunnel-run."
    }
    { $_ -in 'tunnel-doctor','tunnel-run' } {
        if (-not (Test-Path -LiteralPath $tunnel)) { throw 'Run PowerBridge.ps1 install-tunnel first.' }
        if (-not (Test-Path -LiteralPath $profile)) { throw 'Run tunnel-configure first.' }
        $key = Get-Content -LiteralPath $protectedKey | ConvertTo-SecureString
        $original = $env:CONTROL_PLANE_API_KEY
        $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($key)
        try {
            $env:CONTROL_PLANE_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
            if ($Action -eq 'tunnel-doctor') { & $tunnel doctor --profile-file $profile --explain }
            else { & $tunnel run --profile-file $profile }
            if ($LASTEXITCODE -ne 0) { throw "Tunnel client returned exit code $LASTEXITCODE." }
        }
        finally {
            $env:CONTROL_PLANE_API_KEY = $original
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
            $key.Dispose()
        }
    }
}
