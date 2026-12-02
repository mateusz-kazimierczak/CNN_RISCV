# Run with Windows PowerShell on the CV-Wally workstation.
param(
    [Parameter(Mandatory)][ValidatePattern('^/[a-zA-Z0-9_./-]+$')][string]$Project,
    [Parameter(Mandatory)][ValidatePattern('^[a-zA-Z0-9_-]+$')][string]$Label,
    [ValidatePattern('^/[a-zA-Z0-9_./-]+$')][string]$RecoverD1
)
$ErrorActionPreference = 'Stop'
$wsl = [IO.Path]::Combine([Environment]::SystemDirectory, 'wsl.exe')
$command = "$wsl -d Ubuntu-22.04 --exec python3 $Project/tools/cvw/post_x5/stage3_run.py $Project $Project/build/experiments/post-x5/stage-3/$Label"
if ($RecoverD1) { $command += " --recover-d1 $RecoverD1" }
$result = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine=$command}
if ($result.ReturnValue -ne 0) { throw "WSL launch failed ($($result.ReturnValue))" }
$result | Select-Object ReturnValue,ProcessId | ConvertTo-Json -Compress
