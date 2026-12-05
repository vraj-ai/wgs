[CmdletBinding()]
param(
    [string]$Source = "",
    [string]$Python = "",
    [string]$EvidenceRoot = "",
    [string]$LiveGameExe = "",
    [switch]$Nvidia,
    [switch]$DoctorOnly,
    [switch]$KeepProfile,
    [int]$TimeoutSeconds = 120
)

$ErrorActionPreference = "Stop"
if (-not $Source) { $Source = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path }
if (-not $Python) { $Python = Join-Path $Source ".venv\Scripts\python.exe" }
if (-not $EvidenceRoot) { $EvidenceRoot = Join-Path $env:LOCALAPPDATA "wgo-verify\runs" }

$Wgo = Join-Path (Split-Path $Python) "wgo.exe"
$Guard = Join-Path $PSScriptRoot "guarded_wgo.py"
$RunId = "{0}-{1}" -f (Get-Date -Format "yyyyMMdd-HHmmss"), $PID
$Evidence = Join-Path $EvidenceRoot $RunId
$TempRoot = Join-Path $env:TEMP "wgo-verify-$RunId"
$TempHome = Join-Path $TempRoot "home"
$WgoHome = Join-Path $TempHome ".wgo"
$RealWgoHome = Join-Path ([Environment]::GetFolderPath("UserProfile")) ".wgo"
$SyntheticName = "WGO Verify Synthetic"
$SyntheticExe = Join-Path $TempRoot "game\WgoVerifySynthetic.exe"
$HighPerformanceGuid = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
$SyntheticRtss = "C:\Program Files (x86)\RivaTuner Statistics Server\Profiles\WgoVerifySynthetic.exe.cfg"
$GpuPrefKey = "HKCU:\Software\Microsoft\DirectX\UserGpuPreferences"
$Utf8NoBom = New-Object System.Text.UTF8Encoding $false
$Results = New-Object System.Collections.ArrayList

function Write-Utf8([string]$Path, [string]$Text) {
    [System.IO.File]::WriteAllText($Path, $Text, $Utf8NoBom)
}

function Add-Result([string]$Id, [string]$Status, [string]$Label, [string]$Detail) {
    [void]$Results.Add([pscustomobject]@{ id = $Id; status = $Status; label = $Label; detail = $Detail })
    Write-Host ("[{0}] {1} ({2}) {3}" -f $Status, $Id, $Label, $Detail)
}

function Test-All([string]$Id, [string]$Label, [object[]]$Checks) {
    $failed = @($Checks | Where-Object { -not $_[1] } | ForEach-Object { $_[0] })
    if ($failed.Count -eq 0) {
        Add-Result $Id "PASS" $Label (($Checks | ForEach-Object { $_[0] }) -join "; ")
    } else {
        Add-Result $Id "FAIL" $Label ("failed: " + ($failed -join "; "))
    }
}

function Format-Arg([string]$Value) {
    if ($Value -eq "") { return '""' }
    if ($Value -notmatch '[\s"]') { return $Value }
    return '"' + ($Value -replace '"', '\"') + '"'
}

function Invoke-Wgo([string]$Step, [string[]]$WgoArgs, [string]$Stdin = "", [switch]$Guarded, [string]$GuardMode = "") {
    $in = Join-Path $Evidence "$Step.stdin.txt"
    $out = Join-Path $Evidence "$Step.stdout.txt"
    $err = Join-Path $Evidence "$Step.stderr.txt"
    Write-Utf8 $in $Stdin
    if ($Guarded -or $GuardMode) {
        $exe = $Python
        $argv = @("-B", $Guard) + $WgoArgs
        $how = "guarded"
    } else {
        $exe = $Wgo
        $argv = $WgoArgs
        $how = "wgo.exe"
    }
    $argLine = ($argv | ForEach-Object { Format-Arg $_ }) -join " "
    $env:WGO_VERIFY_GUARD_MODE = $GuardMode
    try {
        $startArgs = @{ FilePath = $exe; WorkingDirectory = $TempRoot; NoNewWindow = $true; PassThru = $true
            RedirectStandardInput = $in; RedirectStandardOutput = $out; RedirectStandardError = $err }
        if ($argLine) { $startArgs.ArgumentList = $argLine }
        $p = Start-Process @startArgs
        $null = $p.Handle
        if ($p.WaitForExit($TimeoutSeconds * 1000)) { $code = $p.ExitCode } else { Stop-Process -Id $p.Id -Force; $code = "timeout" }
    } finally {
        Remove-Item Env:WGO_VERIFY_GUARD_MODE -ErrorAction SilentlyContinue
    }
    $mode = if ($GuardMode) { " WGO_VERIFY_GUARD_MODE=$GuardMode" } else { "" }
    Write-Utf8 (Join-Path $Evidence "$Step.cmd.txt") ("[{0}{1}] wgo {2}`r`nexit={3}`r`n" -f $how, $mode, ($WgoArgs -join " "), $code)
    return [pscustomobject]@{
        Code = $code
        Out = [System.IO.File]::ReadAllText($out, [System.Text.Encoding]::UTF8)
        Err = [System.IO.File]::ReadAllText($err, [System.Text.Encoding]::UTF8)
    }
}

function Get-TreeFingerprint([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return "<absent>" }
    return (Get-ChildItem -LiteralPath $Path -Recurse -Force -ErrorAction SilentlyContinue | Sort-Object FullName |
        ForEach-Object { "{0}|{1}|{2}" -f $_.FullName, $_.Length, $_.LastWriteTimeUtc.Ticks }) -join "`n"
}

function Get-SystemState {
    $scheme = ([regex]::Match(((& powercfg.exe /getactivescheme) -join " "), '[0-9a-fA-F-]{36}')).Value
    $pref = (Get-ItemProperty -Path $GpuPrefKey -Name $SyntheticExe -ErrorAction SilentlyContinue).$SyntheticExe
    if ($null -eq $pref) { $pref = "<none>" }
    return "active_power_scheme=$scheme`nsynthetic_gpu_preference=$pref`nsynthetic_rtss_profile_exists=$(Test-Path -LiteralPath $SyntheticRtss)"
}

function Get-ReportPath([string]$Text) {
    return ([regex]::Match($Text, 'Report saved to (.+?)\r?$', "Multiline")).Groups[1].Value.Trim()
}

function Read-Report([string]$Path, [string]$Into) {
    if (-not $Path -or -not (Test-Path -LiteralPath $Path)) { return "" }
    Copy-Item -LiteralPath $Path $Into
    return [System.IO.File]::ReadAllText($Path, [System.Text.Encoding]::UTF8)
}

function Has([string]$Text, [string]$Needle) { return $Text.IndexOf($Needle, [StringComparison]::OrdinalIgnoreCase) -ge 0 }

function Save-Summary {
    Write-Utf8 (Join-Path $Evidence "summary.json") ($Results | ConvertTo-Json -Depth 4)
    $lines = @("# wgo verification run $RunId", "", "| status | id | label | detail |", "|---|---|---|---|")
    $lines += $Results | ForEach-Object { "| {0} | {1} | {2} | {3} |" -f $_.status, $_.id, $_.label, ($_.detail -replace '\|', '/') }
    Write-Utf8 (Join-Path $Evidence "summary.md") (($lines -join "`r`n") + "`r`n")
}

if ([System.IO.Path]::GetFullPath($Evidence).StartsWith([System.IO.Path]::GetFullPath($Source), [StringComparison]::OrdinalIgnoreCase)) {
    throw "Evidence root must live outside the repo: $Evidence"
}
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) { throw "Refusing to run from an elevated shell. Open a normal PowerShell and retry." }
foreach ($required in @($Python, $Wgo)) { if (-not (Test-Path -LiteralPath $required)) { throw "Missing $required - create .venv and pip install -e "".[dev]"" first." } }

New-Item -ItemType Directory -Force -Path $Evidence, $TempHome, (Split-Path $SyntheticExe) | Out-Null
$env:USERPROFILE = $TempHome
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"
$env:PYTHONDONTWRITEBYTECODE = "1"
Remove-Item Env:WGO_RUN_INTEGRATION, Env:PYTHONPATH -ErrorAction SilentlyContinue

$realWgoBefore = Get-TreeFingerprint $RealWgoHome
$systemBefore = Get-SystemState
Write-Utf8 (Join-Path $Evidence "system-before.txt") $systemBefore
$exitCode = 0
try {
    $probe = & $Python -B -c "import sys, wgo, pathlib; print(pathlib.Path(wgo.__file__).resolve()); print(wgo.__version__)"
    $gitHead = (& git -C $Source rev-parse --short HEAD) -join ""
    $gitDirty = @(& git -C $Source status --porcelain).Count
    Write-Utf8 (Join-Path $Evidence "doctor.txt") ("wgo_version={0}`ngit_head={1}`ngit_dirty_paths={2}`nadmin={3}`n" -f $probe[1], $gitHead, $gitDirty, $isAdmin)
    $expectedPkg = [System.IO.Path]::GetFullPath((Join-Path $Source "src\wgo"))
    Test-All "doctor-source" "CLI" @(
        ,@("venv wgo is the editable worktree source", (Has $probe[0] $expectedPkg))
        ,@("not elevated", (-not $isAdmin))
    )
    $guards = Invoke-Wgo "doctor-guards" @() -GuardMode "list"
    $self = Invoke-Wgo "doctor-guard-selftest" @() -GuardMode "selftest"
    Test-All "doctor-guard" "CLI" @(
        ,@("UAC relaunch fenced", ((Has $guards.Out "shell32.ShellExecuteW") -and (Has $guards.Out "wgo.elevation.relaunch_elevated")))
        ,@("adapters fenced", ((Has $guards.Out "wgo.system.power.set_power_plan") -and (Has $guards.Out "wgo.gpu.nvapi.write_drs_setting") -and (Has $guards.Out "wgo.optimization.snapshot.save_snapshot")))
        ,@("selftest blocked elevation (exit 97)", (($self.Code -eq 97) -and (Has $self.Err "WGO-VERIFY TRIPWIRE")))
    )
    if ($DoctorOnly -or @($Results | Where-Object { $_.status -eq "FAIL" }).Count -gt 0) { return }

    $r = Invoke-Wgo "cli-version" @("--version")
    Test-All "cli-version" "CLI" @(@("exit 0", ($r.Code -eq 0)), @("wgo $($probe[1])", (Has $r.Out "wgo $($probe[1])")))

    $r = Invoke-Wgo "cli-help" @("--help")
    $checks = @(,@("exit 0", ($r.Code -eq 0)))
    foreach ($c in @("profile", "add-game", "list", "list-games", "delete", "detect", "apply", "revert", "diagnose", "setup")) { $checks += ,@("lists $c", ($r.Out -match "(?m)^    $([regex]::Escape($c))(\s|$)")) }
    Test-All "cli-help" "CLI" $checks

    $r = Invoke-Wgo "cli-help-diagnose" @("diagnose", "--help")
    $checks = @(,@("exit 0", ($r.Code -eq 0)))
    foreach ($s in @("--symptom", "fps-low", "stutter", "wasted-power", "gpu-underused")) { $checks += ,@($s, (Has $r.Out $s)) }
    Test-All "cli-help-diagnose" "CLI" $checks

    $hasDryRun = Has (Invoke-Wgo "cli-help-apply" @("apply", "--help")).Out "--dry-run"
    Add-Result "cli-help-apply" "INFO" "CLI" ("apply --help advertises --dry-run: {0}" -f $hasDryRun)

    $r = Invoke-Wgo "menu-exit" @() "9`n"
    $itemCount = @([regex]::Matches($r.Out, '(?m)^\s+\d+\. ')).Count
    Test-All "menu-exit" "CLI" @(
        ,@("exit 0", ($r.Code -eq 0))
        ,@("menu header", (Has $r.Out "what do you want to do?"))
        ,@("9 items (saw $itemCount)", ($itemCount -eq 9))
    )

    $r = Invoke-Wgo "menu-list" @() "6`n9`n"
    Test-All "menu-list" "CLI" @(
        ,@("exit 0", ($r.Code -eq 0))
        ,@("empty list message", (Has $r.Out "No profiles yet"))
        ,@("subcommand hint", (Has $r.Out 'you can run `wgo list`'))
    )

    $r = Invoke-Wgo "setup-empty" @("setup")
    Test-All "setup-empty" "CLI" @(
        ,@("exit 1 (profiles.json missing)", ($r.Code -eq 1))
        ,@("profiles.json FAIL", (Has $r.Out "[FAIL] profiles.json"))
        ,@("temp ~/.wgo/logs created", (Test-Path (Join-Path $WgoHome "logs")))
    )
    foreach ($hw in @("HWiNFO Remote Sensor", "NVIDIA driver", "RTSS installed")) {
        $state = if (Has $r.Out "[OK] $hw") { "OK" } elseif (Has $r.Out "[FAIL] $hw") { "FAIL" } else { "missing-line" }
        Add-Result "setup-hw-$($hw -replace '\W','-')" "INFO" "HARDWARE" "$hw -> $state"
    }

    $r = Invoke-Wgo "profile" @("profile")
    Test-All "profile" "CLI" @(
        ,@("exit 0", ($r.Code -eq 0))
        ,@("power plan", (Has $r.Out "Power plan:"))
        ,@("top CPU/RAM", ((Has $r.Out "Top 5 CPU consumers") -and (Has $r.Out "Top 5 RAM consumers")))
        ,@("GPU section", ($r.Out -match '(?m)^GPU'))
        ,@("thermals section", (Has $r.Out "Thermals & Throttling"))
    )
    Add-Result "profile-hw-gpu" "INFO" "HARDWARE" ([regex]::Match($r.Out, '(?m)^GPU.*$')).Value.Trim()

    Write-Utf8 $SyntheticExe ""
    $profiles = @{ version = 1; games = @(@{ name = $SyntheticName; exe_path = $SyntheticExe; power_plan = $HighPerformanceGuid; frame_cap = 60 }) }
    Write-Utf8 (Join-Path $WgoHome "profiles.json") ($profiles | ConvertTo-Json -Depth 5)

    $r = Invoke-Wgo "list" @("list")
    Test-All "list" "SYNTHETIC" @(@("exit 0", ($r.Code -eq 0)), @("shows synthetic game", (Has $r.Out $SyntheticName)))

    $r = Invoke-Wgo "detect" @("detect")
    Test-All "detect" "SYNTHETIC" @(@("exit 0", ($r.Code -eq 0)), @("not running", (Has $r.Out "No registered game is currently running.")))

    $reportsDir = Join-Path $Evidence "reports"
    New-Item -ItemType Directory -Force -Path $reportsDir | Out-Null
    $r = Invoke-Wgo "diagnose-synthetic" @("diagnose", $SyntheticName, "--symptom", "stutter")
    $saved = Get-ReportPath $r.Out
    $report = Read-Report $saved $reportsDir
    Test-All "diagnose-synthetic" "SYNTHETIC-STATIC" @(
        ,@("exit 0", ($r.Code -eq 0))
        ,@("not-running warning", (Has $r.Out "is not running"))
        ,@("report saved under temp ~/.wgo/logs", ($report -and (Has $saved (Join-Path $WgoHome "logs"))))
        ,@("report symptom stutter, static only", (($report -match 'Symptom:\s+stutter') -and (Has $report "static only")))
        ,@("report frame cap 60 fps", (Has $report "60 fps via rtss"))
    )

    $r = Invoke-Wgo "diagnose-picker" @("diagnose", $SyntheticName) "3`n"
    $saved = Get-ReportPath $r.Out
    $null = Read-Report $saved $reportsDir
    Test-All "diagnose-picker" "SYNTHETIC-STATIC" @(@("symptom picker shown", (Has $r.Out "What is wrong?")), @("picked wasted-power", ($saved -like "*-wasted-power.txt")))

    $r = Invoke-Wgo "diagnose-unknown" @("diagnose", "No Such Game", "--symptom", "fps-low")
    Test-All "diagnose-unknown" "CLI" @(@("exit 1", ($r.Code -eq 1)), @("no game named", (Has $r.Err "no game named")))

    Copy-Item -LiteralPath (Join-Path $env:SystemRoot "System32\ping.exe") -Destination $SyntheticExe -Force
    $fixture = Start-Process -FilePath $SyntheticExe -ArgumentList "-t", "127.0.0.1" -WindowStyle Hidden -PassThru
    try {
        $r = Invoke-Wgo "detect-running-fixture" @("detect")
        Test-All "detect-running-fixture" "LIVE-PROCESS" @(
            ,@("matched the registered path and PID", ($r.Code -eq 0 -and (Has $r.Out "PID $($fixture.Id)")))
        )
        $r = Invoke-Wgo "diagnose-running-fixture" @("diagnose", $SyntheticName, "--symptom", "stutter")
        $report = Read-Report (Get-ReportPath $r.Out) $reportsDir
        Test-All "diagnose-running-fixture" "LIVE-PROCESS" @(
            ,@("sampled the registered PID", ($r.Code -eq 0 -and (Has $report "game running, PID $($fixture.Id)")))
            ,@("collected more than one sample", ($report -match 'Samples taken:\s+(?:[2-9]|[1-9]\d+)\b'))
        )
    } finally {
        if (-not $fixture.HasExited) { $fixture.Kill(); $fixture.WaitForExit() }
        $fixture.Dispose()
    }

    $r = Invoke-Wgo "revert-empty" @("revert") -Guarded
    Test-All "revert-empty" "CLI" @(@("exit 1", ($r.Code -eq 1)), @("no tripwire", (-not (Has $r.Err "TRIPWIRE"))))

    if (-not $hasDryRun) {
        Add-Result "apply-dry-run" "FAIL" "DRY-RUN" "the installed CLI is missing the required --dry-run option"
    } else {
        $before = Get-SystemState
        $r = Invoke-Wgo "apply-dry-run" @("apply", $SyntheticName, "--dry-run") -Guarded
        $after = Get-SystemState
        Test-All "apply-dry-run" "DRY-RUN" @(
            ,@("no elevation or write attempt (exit $($r.Code))", (($r.Code -ne 97) -and -not (Has $r.Err "TRIPWIRE")))
            ,@("exit 0", ($r.Code -eq 0))
            ,@("plan has power plan and RTSS steps", ((Has $r.Out "Planned safe fixes") -and (Has $r.Out "Power plan:") -and (Has $r.Out "RTSS frame cap")))
            ,@("says dry-run", (Has ($r.Out + $r.Err) "dry-run"))
            ,@("no snapshot written", (-not (Test-Path (Join-Path $WgoHome "last_apply_snapshot.json"))))
            ,@("power scheme, synthetic GPU pref and RTSS profile unchanged", ($before -eq $after))
        )
    }

    if ($LiveGameExe) {
        $profiles.games += @{ name = "WGO Verify Live"; exe_path = $LiveGameExe }
        Write-Utf8 (Join-Path $WgoHome "profiles.json") ($profiles | ConvertTo-Json -Depth 5)
        $r = Invoke-Wgo "live-diagnose" @("diagnose", "WGO Verify Live", "--symptom", "fps-low")
        $report = Read-Report (Get-ReportPath $r.Out) $reportsDir
        Test-All "live-diagnose" "LIVE-GAME" @(
            ,@("exit 0", ($r.Code -eq 0))
            ,@("game detected running", (Has $r.Out "is running (PID"))
            ,@("live sample in report", (Has $report "Live sample"))
        )
    } else {
        Add-Result "live-diagnose" "SKIP" "LIVE-GAME" "pass -LiveGameExe <path> with the game already running"
    }

    if ($Nvidia) {
        $env:WGO_RUN_INTEGRATION = "1"
        Push-Location $TempRoot
        $ErrorActionPreference = "Continue"
        $pytest = & $Python -B -m pytest -p no:cacheprovider -o "addopts=" -q --rootdir $Source -m requires_nvidia `
            (Join-Path $Source "tests\unit\test_framecap_and_drs.py") 2>&1 | Out-String
        $nvCode = $LASTEXITCODE
        $ErrorActionPreference = "Stop"
        Pop-Location
        Remove-Item Env:WGO_RUN_INTEGRATION
        Write-Utf8 (Join-Path $Evidence "nvidia-integration.txt") "exit=$nvCode`n$pytest"
        Test-All "nvidia-drs-read" "HARDWARE" @(@("pytest exit 0", ($nvCode -eq 0)), @("1 passed", ($pytest -match '1 passed')))
    } else {
        Add-Result "nvidia-drs-read" "SKIP" "HARDWARE" "pass -Nvidia to run the read-only live DRS integration test"
    }
} catch {
    Add-Result "harness" "FAIL" "CLI" ("harness error: " + $_.Exception.Message)
} finally {
    $systemAfter = Get-SystemState
    Write-Utf8 (Join-Path $Evidence "system-after.txt") $systemAfter
    Test-All "isolation" "CLI" @(
        ,@("real ~/.wgo untouched", ($realWgoBefore -eq (Get-TreeFingerprint $RealWgoHome)))
        ,@("power scheme, synthetic GPU pref and RTSS profile unchanged over run", ($systemBefore -eq $systemAfter))
    )
    if (-not $KeepProfile -and (Test-Path -LiteralPath $TempRoot)) {
        $resolvedRoot = (Resolve-Path -LiteralPath $TempRoot).Path
        $resolvedTemp = (Resolve-Path -LiteralPath $env:TEMP).Path
        if ((Split-Path $resolvedRoot) -ne $resolvedTemp -or (Split-Path -Leaf $resolvedRoot) -ne "wgo-verify-$RunId") {
            throw "Unexpected temporary directory: $resolvedRoot"
        }
        Remove-Item -LiteralPath $resolvedRoot -Recurse -Force
    }
    Add-Result "cleanup" "INFO" "CLI" ("temp profile removed: {0}" -f (-not (Test-Path -LiteralPath $TempRoot)))
    Save-Summary
    if (@($Results | Where-Object { $_.status -eq "FAIL" }).Count -gt 0) { $exitCode = 1 }
    Write-Host "EVIDENCE: $Evidence"
    exit $exitCode
}
