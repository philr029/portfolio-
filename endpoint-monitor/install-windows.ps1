#Requires -Version 5.1
#Requires -RunAsAdministrator
param(
    [string]$PythonPath,
    [ValidateRange(5, 60)][int]$IntervalMinutes = 15,
    [ValidatePattern('^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')][string]$DeviceId = $env:COMPUTERNAME,
    [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
$taskName = 'Portfolio Endpoint Monitor'
if ($Uninstall) {
    if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    }
    Write-Output 'Background collection stopped. Installed files and the last snapshot were retained.'
    exit
}
if (-not $PythonPath) {
    throw 'Set -PythonPath to a machine-wide Python 3.9+ python.exe under Program Files.'
}
$python = Get-Item -LiteralPath $PythonPath
$programFiles = [IO.Path]::GetFullPath($env:ProgramFiles).TrimEnd('\') + '\'
if ($python.PSIsContainer -or $python.Name -ine 'python.exe' -or
    -not $python.FullName.StartsWith($programFiles, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Use a trusted machine-wide Python installation under Program Files.'
}
for ($candidate = $python; $null -ne $candidate; $candidate = $candidateDirectory) {
    if ($candidate.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "Reparse points are unsupported: $($candidate.FullName)"
    }
    $candidateDirectory = if ($candidate.PSIsContainer) { $candidate.Parent } else { $candidate.Directory }
}
if ((Get-AuthenticodeSignature -LiteralPath $python.FullName).Status -ne 'Valid') {
    throw 'The Python executable needs a valid Authenticode signature.'
}
& $python.FullName -I -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'
if ($LASTEXITCODE -ne 0) { throw 'Python 3.9 or newer is required.' }
$folder = Join-Path $env:ProgramFiles 'PortfolioEndpointMonitor'
$installed = Get-Item -LiteralPath $folder -ErrorAction SilentlyContinue
if ($installed -and (-not $installed.PSIsContainer -or
    ($installed.Attributes -band [IO.FileAttributes]::ReparsePoint))) {
    throw 'The installation path must be a normal directory.'
}
if (-not $installed) { New-Item -ItemType Directory -Path $folder | Out-Null }
$acl = New-Object System.Security.AccessControl.DirectorySecurity
$acl.SetAccessRuleProtection($true, $false)
foreach ($sid in @('S-1-5-18', 'S-1-5-32-544')) {
    $identity = [System.Security.Principal.SecurityIdentifier]::new($sid)
    $rule = [System.Security.AccessControl.FileSystemAccessRule]::new(
        $identity, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
    $acl.AddAccessRule($rule)
}
$acl.SetOwner([System.Security.Principal.SecurityIdentifier]::new('S-1-5-32-544'))
Set-Acl -LiteralPath $folder -AclObject $acl
$collector = Join-Path $folder 'monitor.py'
$snapshot = Join-Path $folder 'snapshot.json'
foreach ($target in @($collector, $snapshot)) {
    $existing = Get-Item -LiteralPath $target -ErrorAction SilentlyContinue
    if ($existing -and ($existing.PSIsContainer -or
        ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint))) {
        throw "Unexpected installation file: $target"
    }
}
if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
}
$staged = Join-Path $folder ([guid]::NewGuid().ToString() + '.tmp')
try {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'monitor.py') -Destination $staged
    if (Test-Path -LiteralPath $collector) {
        [IO.File]::Replace($staged, $collector, $null)
    } else {
        [IO.File]::Move($staged, $collector)
    }
} finally {
    if (Test-Path -LiteralPath $staged) { Remove-Item -LiteralPath $staged }
}
$arguments = '-I "{0}" collect --device "{1}" --out "{2}"' -f $collector, $DeviceId, $snapshot
$action = New-ScheduledTaskAction -Execute $python.FullName -Argument $arguments -WorkingDirectory $folder
$startup = New-ScheduledTaskTrigger -AtStartup
$repeat = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes) `
    -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 3)
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger @($startup, $repeat) `
    -Settings $settings -Principal $principal -Description 'Local sign-in, restart, device health and input idle snapshots.' `
    -Force | Out-Null
Start-ScheduledTask -TaskName $taskName
Write-Output "Collection started. Latest snapshot: $snapshot"
