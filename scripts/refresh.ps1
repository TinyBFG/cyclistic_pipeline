param(
    [Parameter(Mandatory)]
    [string]$PythonPath,
    [string]$Workspace,
    [switch]$CheckOnly
)

$ErrorActionPreference = 'Stop'
$repository = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not $Workspace) {
    $Workspace = Join-Path $repository 'data/staging/recurring_refresh'
}
$Workspace = [IO.Path]::GetFullPath($Workspace, $repository)
$state = Join-Path $Workspace '.refresh'
if (Test-Path -LiteralPath (Join-Path $state 'paused')) {
    Write-Output 'Recurring refresh is paused.'
    exit 0
}

if (-not $CheckOnly) {
    $branch = & git -C $repository branch --show-current
    if ($LASTEXITCODE -ne 0 -or $branch -ne 'main') {
        throw 'Recurring refresh requires the reviewed main branch.'
    }
}

$python = Get-Command $PythonPath -CommandType Application -ErrorAction Stop |
    Select-Object -First 1
New-Item -ItemType Directory -Force -Path $state | Out-Null
$mode = if ($CheckOnly) { '--check-refresh' } else { '--refresh-if-changed' }
$log = Join-Path $state 'last-run.log'
$attempt = Join-Path $state ([guid]::NewGuid().ToString() + '.log')
Set-Content -LiteralPath $attempt -Value "Refresh start $([DateTimeOffset]::Now.ToString('o'))"
try {
    & $python.Source (Join-Path $repository 'main.py') $mode --output-root $Workspace *>> $attempt
    $result = $LASTEXITCODE
} catch {
    $result = 1
    Add-Content -LiteralPath $attempt -Value "Refresh launcher error: $($_.Exception.Message)"
}
Add-Content -LiteralPath $attempt -Value "Refresh exit code $result"
[IO.File]::Move($attempt, $log, $true)
Get-Content -LiteralPath $log
exit $result
