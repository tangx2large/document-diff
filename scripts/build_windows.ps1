<#
.SYNOPSIS
    Build the Windows program folder with PyInstaller and check that it runs.

.DESCRIPTION
    Produces dist\DocumentDiff\ containing DocumentDiff.exe (window) and
    document-diff-cli.exe (command line), copies licence files next to them,
    then starts both programs once to make sure the build actually works.

    Run in an environment that has the project's dependencies and the "build"
    extra installed:

        python -m pip install -e ".[build]"
        powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1

    Windows limits paths to about 260 characters unless long paths are
    enabled, and PyInstaller creates deep folders. Build from a short path
    such as C:\src\document-diff.

.PARAMETER Python
    Python interpreter to use. Default: "python" from PATH.

.PARAMETER Release
    Fail unless the LGPL/GPL licence texts are present in dist\DocumentDiff\licenses.
    Use this for anything that will be given to other people.

.PARAMETER Zip
    Also write dist\DocumentDiff-<version>-windows-x64.zip.
#>
param(
    [string]$Python = "python",
    [switch]$Release,
    [switch]$Zip
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Invoke-Checked {
    param([string]$What, [scriptblock]$Command)
    Write-Host "==> $What"
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$What failed with exit code $LASTEXITCODE" }
}

$env:PYTHONUTF8 = "1"
$dist = Join-Path $root "dist\DocumentDiff"

Invoke-Checked "PyInstaller" {
    & $Python -m PyInstaller --noconfirm --clean --log-level WARN `
        --distpath (Join-Path $root "dist") --workpath (Join-Path $root "build") `
        (Join-Path $root "packaging\document-diff.spec")
}

$licenceArguments = @((Join-Path $root "scripts\collect_licenses.py"), $dist)
if ($Release) { $licenceArguments += "--require-lgpl" }
Invoke-Checked "Licence files" { & $Python @licenceArguments }

# --- Check the build really runs -------------------------------------------
$samples = Join-Path $root "build\smoke-samples"
Invoke-Checked "Sample documents" {
    & $Python (Join-Path $root "scripts\generate_fixtures.py") $samples | Out-Null
}
$cli = Join-Path $dist "document-diff-cli.exe"
$gui = Join-Path $dist "DocumentDiff.exe"
$old = Join-Path $samples "contract_v1.docx"
$new = Join-Path $samples "contract_v2.hwpx"

Write-Host "==> Command-line program: identical files must exit 0"
& $cli $old $old --quiet
if ($LASTEXITCODE -ne 0) { throw "expected exit code 0, got $LASTEXITCODE" }

Write-Host "==> Command-line program: revised file must exit 1 and write reports"
$report = Join-Path $samples "report.json"
& $cli $old $new --quiet --json $report --html (Join-Path $samples "report.html")
if ($LASTEXITCODE -ne 1) { throw "expected exit code 1, got $LASTEXITCODE" }
$summary = (Get-Content $report -Raw -Encoding UTF8 | ConvertFrom-Json).summary
if ($summary.modified -lt 1) { throw "report shows no modified entries" }

Write-Host "==> Command-line program: the same text as PDF and as HWPX must match"
& $cli (Join-Path $samples "contract_v1.pdf") (Join-Path $samples "contract_v1.hwpx") `
    --ignore-line-breaks --quiet
if ($LASTEXITCODE -ne 0) { throw "expected exit code 0, got $LASTEXITCODE" }

Write-Host "==> Window program: open, compare, close (--self-test)"
$process = Start-Process -FilePath $gui -ArgumentList @("--self-test", "`"$old`"", "`"$new`"") `
    -PassThru -Wait
if ($process.ExitCode -ne 0) { throw "window self-test failed with exit code $($process.ExitCode)" }

if ($Zip) {
    $init = Get-Content (Join-Path $root "src\document_diff\__init__.py") -Raw
    if ($init -notmatch '__version__\s*=\s*"([^"]+)"') { throw "version not found" }
    $version = $Matches[1]
    $archive = Join-Path $root "dist\DocumentDiff-$version-windows-x64.zip"
    if (Test-Path $archive) { Remove-Item $archive -Confirm:$false }
    Compress-Archive -Path $dist -DestinationPath $archive
    Write-Host "==> $archive"
}

Write-Host "Build OK: $dist"
