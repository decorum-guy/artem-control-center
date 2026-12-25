$ErrorActionPreference = "Stop"

. (Join-Path $PSScriptRoot "runtime-common.ps1")

$files = Get-ChildItem -LiteralPath $PSScriptRoot -Filter "*.ps1" -File |
    Where-Object { $_.Name -ne "test-production-scripts.ps1" }

foreach ($file in $files) {
    $tokens = $null
    $errors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile(
        $file.FullName,
        [ref]$tokens,
        [ref]$errors
    )
    if ($errors.Count -gt 0) {
        $messages = $errors | ForEach-Object {
            "$($file.Name):$($_.Extent.StartLineNumber): $($_.Message)"
        }
        throw ($messages -join [Environment]::NewLine)
    }
}

$temporary = Join-Path `
    ([IO.Path]::GetTempPath()) `
    ("artem-runtime-acl-{0}.env" -f [guid]::NewGuid())
$rolloutRoot = Join-Path `
    ([IO.Path]::GetTempPath()) `
    ("artem-avalar-rollout-{0}" -f [guid]::NewGuid())
$knowledgeContractRoot = Join-Path `
    ([IO.Path]::GetTempPath()) `
    ("artem-knowledge-contract-{0}" -f [guid]::NewGuid())
$previousLocalAppData = $env:LOCALAPPDATA

try {
    Set-Content -LiteralPath $temporary -Value "PANEL_AGENT_MODE=fixtures" -Encoding ASCII
    $currentUserSid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $aclArguments = @(
        $temporary,
        "/inheritance:r",
        "/grant:r",
        "*${currentUserSid}:(F)",
        "*S-1-5-18:(F)"
    )
    & icacls.exe @aclArguments | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "icacls rejected the production runtime ACL arguments"
    }

    $acl = Get-Acl -LiteralPath $temporary
    if (-not $acl.AreAccessRulesProtected) {
        throw "runtime.env ACL inheritance was not disabled"
    }

    $rules = $acl.GetAccessRules(
        $true,
        $true,
        [System.Security.Principal.SecurityIdentifier]
    )
    $allowedFullControlSids = @(
        $rules |
            Where-Object {
                $_.AccessControlType -eq "Allow" -and
                ($_.FileSystemRights -band [System.Security.AccessControl.FileSystemRights]::FullControl)
            } |
            ForEach-Object { $_.IdentityReference.Value }
    )

    foreach ($requiredSid in @($currentUserSid, "S-1-5-18")) {
        if ($requiredSid -notin $allowedFullControlSids) {
            throw "Required SID is missing FullControl on runtime.env: $requiredSid"
        }
    }

    # Build the same Task Scheduler objects as the installer. This catches local
    # account resolution regressions such as USERDOMAIN being exposed as WORKGROUP.
    $taskTrigger = New-ScheduledTaskTrigger -AtLogOn -User $currentUserSid
    $taskPrincipal = New-ScheduledTaskPrincipal `
        -UserId $currentUserSid `
        -LogonType Interactive `
        -RunLevel Limited
    if ($null -eq $taskTrigger -or $null -eq $taskPrincipal) {
        throw "Unable to construct Scheduled Task objects for the current user SID"
    }

    $installerText = Get-Content `
        -LiteralPath (Join-Path $PSScriptRoot "install-production.ps1") `
        -Raw
    $syncHelpersText = Get-Content `
        -LiteralPath (Join-Path $PSScriptRoot "sync-desktop-helpers.ps1") `
        -Raw
    $runtimeCommonText = Get-Content `
        -LiteralPath (Join-Path $PSScriptRoot "runtime-common.ps1") `
        -Raw
    $startText = Get-Content `
        -LiteralPath (Join-Path $PSScriptRoot "start-production.ps1") `
        -Raw
    $openText = Get-Content `
        -LiteralPath (Join-Path $PSScriptRoot "open-kiosk.ps1") `
        -Raw
    $updaterText = Get-Content `
        -LiteralPath (Join-Path $PSScriptRoot "update-production.ps1") `
        -Raw
    $updaterLauncherText = Get-Content `
        -LiteralPath (Join-Path $PSScriptRoot "launch-update-production.ps1") `
        -Raw
    $kioskPresenceText = Get-Content `
        -LiteralPath (Join-Path $PSScriptRoot "kiosk-presence.ps1") `
        -Raw
    $configureHomeText = Get-Content `
        -LiteralPath (Join-Path $PSScriptRoot "configure-home-production.ps1") `
        -Raw

    if ($runtimeCommonText -notmatch 'ReadyUrl\s*=\s*"http://127\.0\.0\.1:8787/health/ready"') {
        throw "Windows production readiness must use the Panel Agent readiness endpoint"
    }
    if ($startText -notmatch 'Wait-ArtemPanelReady\s+-Paths\s+\$paths\s+-TimeoutSeconds\s+60') {
        throw "Production launcher must retain its 60-second readiness contract"
    }
    if ($startText -match 'health/live') {
        throw "Production launcher must not treat liveness as deployment readiness"
    }

    if ($installerText -notmatch 'npm\.cmd[\s\S]*?build:production') {
        throw "Production installer must use the deterministic accepted V2 build profile"
    }
    if ($updaterText -notmatch 'npm\.cmd[\s\S]*?build:production') {
        throw "Production updater must rebuild the dashboard with the deterministic accepted V2 profile"
    }
    if ($installerText -match '\$env:USERDOMAIN') {
        throw "Production installer must not derive the Scheduled Task account from USERDOMAIN"
    }
    if ($installerText -notmatch '\$userId\s*=\s*\$currentUserSid') {
        throw "Production installer must register the Scheduled Task with the resolved user SID"
    }

    if ($runtimeCommonText -notmatch 'function Get-ArtemKioskProcesses') {
        throw "Kiosk process matching must be centralized"
    }
    if ($runtimeCommonText -notmatch '\$\(\$Paths\.EdgeProfile\)') {
        throw "Kiosk process matching must require the dedicated Edge profile"
    }
    if ($runtimeCommonText -match 'CommandLine\s+-like\s+"\*--kiosk\*"') {
        throw "Kiosk shutdown must not depend on the transient --kiosk flag"
    }
    if ($runtimeCommonText -match 'Get-ArtemVisibleKioskProcesses') {
        throw "Kiosk status must not use deprecated desktop-window detection"
    }
    if ($runtimeCommonText -match '(?i)HWND|MainWindowHandle' -or $kioskPresenceText -match '(?i)HWND|MainWindowHandle') {
        throw "Kiosk ownership and visibility must not use HWND/MainWindowHandle detection"
    }
    if ($runtimeCommonText -notmatch 'WTSGetActiveConsoleSessionId' -or $runtimeCommonText -notmatch 'SessionId') {
        throw "Kiosk visibility must retain locale-independent active-console and owned Edge SessionId evidence"
    }
    if ($runtimeCommonText -match 'PsExec|CreateProcessAsUser|UIAccess') {
        throw "Kiosk session routing must reuse the installed Interactive task, not introduce a competing launcher"
    }
    if ($kioskPresenceText -notmatch '(?m)^function Ensure-ArtemKioskVisible\b') {
        throw "Visible kiosk restoration must use the canonical kiosk-presence helper"
    }
    if (([regex]::Matches($kioskPresenceText, '(?m)^function Ensure-ArtemKioskVisible\b')).Count -ne 1) {
        throw "Kiosk presence must contain exactly one canonical visibility/restoration helper"
    }
    if ($runtimeCommonText -match '(?m)^function Ensure-ArtemKioskVisible\b') {
        throw "Visible kiosk restoration must not have a second runtime-common implementation"
    }
    if ($runtimeCommonText -notmatch '\.\s+\$kioskPresenceScript') {
        throw "runtime-common must source kiosk-presence.ps1"
    }
    if ($kioskPresenceText -notmatch 'Stop-ArtemKiosk[\s\S]*?Start-Process') {
        throw "Stale/background panel Edge must be cleared before relaunching the kiosk"
    }
    if ($kioskPresenceText -notmatch 'Get-ArtemKioskSessionAlignment' -or $kioskPresenceText -notmatch 'Start-ArtemInteractiveRuntimeTask') {
        throw "Kiosk status and Session 0 recovery must require console-session alignment and use the existing Interactive task"
    }
    if ($openText -notmatch 'Ensure-ArtemKioskVisible') {
        throw "Open must prove that a visible kiosk exists"
    }
    $openManualStopIndex = $openText.IndexOf('Remove-Item -LiteralPath $paths.ManualStop')
    $openEnsureIndex = $openText.IndexOf('Ensure-ArtemKioskVisible')
    if ($openManualStopIndex -lt 0 -or $openEnsureIndex -le $openManualStopIndex) {
        throw "Explicit Open must clear a stale manual-stop marker before starting a new kiosk watcher"
    }

    foreach ($gate in @(
        'PANEL_WRITES_ENABLED = "false"',
        'PANEL_HOME_CLIMATE_ACTIONS_ENABLED = "false"',
        'PANEL_LIGHT_STRIP_ACTIONS_ENABLED = "false"',
        'PANEL_KETTLE_ACTIONS_ENABLED = "false"',
        'PANEL_ROG_G703_PSU_ACTIONS_ENABLED = "false"'
    )) {
        if ($configureHomeText -notmatch [regex]::Escape($gate)) {
            throw "Home production configurator must keep the gate disabled during verification: $gate"
        }
    }
    foreach ($gate in @(
        '"PANEL_WRITES_ENABLED"',
        '"PANEL_HOME_CLIMATE_ACTIONS_ENABLED"',
        '"PANEL_LIGHT_STRIP_ACTIONS_ENABLED"',
        '"PANEL_KETTLE_ACTIONS_ENABLED"',
        '"PANEL_ROG_G703_PSU_ACTIONS_ENABLED"'
    )) {
        if ($configureHomeText -notmatch [regex]::Escape($gate)) {
            throw "Home production configurator is missing the approved final gate: $gate"
        }
    }
    if ($configureHomeText -notmatch '\$KeepWritesDisabled') {
        throw "Home production configurator must retain the explicit writes-disabled safety switch"
    }

    if ($startText -notmatch 'Wait-ArtemPanelReady\s+-Paths\s+\$paths\s+-TimeoutSeconds\s+20') {
        throw "Existing runtime must receive a bounded readiness recovery grace window"
    }
    if ($startText -notmatch 'Test-ArtemCapabilityApplyActive') {
        throw "Open recovery must protect a legitimate capability Apply"
    }
    if ($startText -notmatch 'Get-ArtemSoftwareUpdateLock') {
        throw "Open must not compete with an active software update"
    }
    if ($startText -notmatch 'Stop-ArtemRuntime\s+-Paths\s+\$paths\s+-Manual:\$false') {
        throw "Automatic unhealthy-runtime recovery must remain non-manual"
    }
    if ($startText -notmatch '-not\s+\$UpdateRequestId') {
        throw "Updater-owned restart must bypass the Scheduled Task path so its update lock identity is preserved"
    }
    if ($startText -notmatch 'Start-ArtemInteractiveRuntimeTask') {
        throw "Normal explicit start and Session-aware recovery must share the installed Interactive task helper"
    }
    if ($updaterText -notmatch 'postUpdateInteractiveKioskRecovery' -or $updaterText -notmatch 'Invoke-ArtemPostUpdateInteractiveRecovery') {
        throw "A successful update with deferred kiosk confirmation must request the bounded post-lock handoff"
    }
    $updateLockReleaseIndex = $updaterText.LastIndexOf('Remove-ArtemUpdateLock')
    $postUpdateTaskIndex = $updaterText.LastIndexOf('Invoke-ArtemPostUpdateInteractiveRecovery')
    if ($updateLockReleaseIndex -lt 0 -or $postUpdateTaskIndex -le $updateLockReleaseIndex) {
        throw "Post-update interactive handoff must occur only after the updater lease is released"
    }
    if ($updaterText -notmatch 'function\s+Invoke-ArtemPostRuntimeJarvisVoiceRecovery' -or
        ($updaterText | Select-String -Pattern 'Invoke-ArtemPostRuntimeJarvisVoiceRecovery\s+-Paths' -AllMatches).Matches.Count -lt 3) {
        throw "Production update, same-SHA recovery, and rollback must all synchronize the optional Jarvis voice worker"
    }
    if ($runtimeCommonText -notmatch 'function\s+Invoke-ArtemJarvisVoiceRestartLifecycle') {
        throw "Jarvis voice restart must use a bounded shared task-owned lifecycle helper"
    }
    if ($runtimeCommonText -match 'Stop-ScheduledTask') {
        throw "Interactive runtime recovery must never stop a Running Scheduled Task before another start"
    }
    if ($runtimeCommonText -notmatch 'function\s+Invoke-ArtemPostUpdateInteractiveRecovery' -or
        $runtimeCommonText -notmatch 'Wait-ArtemRuntimeHandoffStopped' -or
        $runtimeCommonText -notmatch 'Wait-ArtemInteractiveRuntimeTaskAvailable') {
        throw "Post-update recovery must prove clean runtime/task handoff before a fresh Interactive task start"
    }

    $testDesktop = Join-Path $rolloutRoot "desktop"
    $testDocuments = Join-Path $rolloutRoot "documents"
    New-Item -ItemType Directory -Force -Path $testDesktop,$testDocuments | Out-Null
    $shell = New-Object -ComObject WScript.Shell
    $openLink = Join-Path $testDesktop "Open Control Center.lnk"
    $shortcut = $shell.CreateShortcut($openLink)
    $shortcut.TargetPath = Join-Path $testDocuments "Open Control Center.cmd"
    $shortcut.Description = "Owner description"
    $shortcut.Save()
    $sync = Join-Path $PSScriptRoot "sync-open-shortcut.ps1"
    & $sync -Desktop $testDesktop -Documents $testDocuments
    $shortcut = $shell.CreateShortcut($openLink)
    if ($shortcut.TargetPath -ne (Join-Path $env:SystemRoot "System32\wscript.exe") -or
        $shortcut.Arguments -ne ('//nologo "' + (Join-Path $PSScriptRoot 'open-panel.wsf') + '"') -or
        $shortcut.Description -ne "Owner description") { throw "Owned Open shortcut migration failed" }
    $stamp = (Get-Item -LiteralPath $openLink).LastWriteTimeUtc
    & $sync -Desktop $testDesktop -Documents $testDocuments
    if ((Get-Item -LiteralPath $openLink).LastWriteTimeUtc -ne $stamp) { throw "Open shortcut sync must be idempotent" }
    $shortcut.TargetPath = Join-Path $env:SystemRoot "explorer.exe"
    $shortcut.Save()
    & $sync -Desktop $testDesktop -Documents $testDocuments
    if ($shell.CreateShortcut($openLink).TargetPath -ne (Join-Path $env:SystemRoot "explorer.exe")) { throw "Custom shortcut was modified" }

    foreach ($helperText in @($installerText, $syncHelpersText)) {
        if ($helperText -notmatch 'set "exitCode=%ERRORLEVEL%"') {
            throw "Open Control Center.cmd must preserve the PowerShell exit code"
        }
        if ($helperText -notmatch 'if not "%exitCode%"=="0"') {
            throw "Open Control Center.cmd must expose non-zero failures"
        }
        if ($helperText -notmatch 'pause') {
            throw "Open Control Center.cmd must pause after a real failure"
        }
        if ($helperText -notmatch 'exit /b %exitCode%') {
            throw "Open Control Center.cmd must return the original PowerShell exit code"
        }
    }

    foreach ($parameter in @('ExpectedCurrentHead', 'ExpectedTargetHead', 'RequestId')) {
        if ($updaterText -notmatch $parameter) {
            throw "Updater is missing exact-target handoff field: $parameter"
        }
    }
    if ($updaterText -notmatch 'git\.exe[\s\S]*?fetch[\s\S]*?origin[\s\S]*?main') {
        throw "Updater must re-fetch the canonical origin/main before shutdown"
    }
    if ($updaterText -notmatch 'function\s+Assert-ArtemExpectedUpdatePreflight[\s\S]*?-not\s+\$Continuation\s+-and\s+\$HasExpected\s+-and\s+\([\s\S]*?\$Current\s+-ne\s+\$ExpectedCurrent[\s\S]*?\$Target\s+-ne\s+\$ExpectedTarget[\s\S]*?throw\s+"Update target changed since it was checked in the panel"') {
        throw "Updater must retain the exact panel preflight mismatch rejection"
    }
    $preflightIndex = $updaterText.IndexOf('$preflight = Get-ArtemUpdatePreflight')
    $preflightAssertionIndex = if ($preflightIndex -ge 0) {
        $updaterText.IndexOf('Assert-ArtemExpectedUpdatePreflight', $preflightIndex)
    }
    else { -1 }
    $durableModeIndex = $updaterText.IndexOf('Assert-ArtemDurableRuntimeMode')
    $firstShutdownAfterPreflight = $updaterText.IndexOf('Stop-ArtemRuntime', $preflightIndex)
    if ($durableModeIndex -le $preflightAssertionIndex -or $firstShutdownAfterPreflight -le $durableModeIndex) {
        throw "Updater must reject incomplete durable runtime mode before any destructive runtime stop"
    }
    $manualBindingIndex = if ($preflightAssertionIndex -ge 0) {
        $updaterText.IndexOf('Bind-ArtemUpdateLockRevisions', $preflightAssertionIndex)
    }
    else { -1 }
    $transactionIndex = if ($preflightAssertionIndex -ge 0) {
        $updaterText.IndexOf('Write-ArtemUpdateTransaction', $preflightAssertionIndex)
    }
    else { -1 }
    $shutdownIndex = if ($preflightAssertionIndex -ge 0) {
        $updaterText.IndexOf('Stop-ArtemRuntime', $preflightAssertionIndex)
    }
    else { -1 }
    $handoffIndex = if ($preflightAssertionIndex -ge 0) {
        $updaterText.IndexOf('Invoke-ArtemTargetUpdater', $preflightAssertionIndex)
    }
    else { -1 }
    if (
        $preflightIndex -lt 0 -or
        $preflightAssertionIndex -le $preflightIndex -or
        $manualBindingIndex -le $preflightAssertionIndex -or
        $transactionIndex -le $preflightAssertionIndex -or
        $shutdownIndex -le $preflightAssertionIndex -or
        $handoffIndex -le $preflightAssertionIndex
    ) {
        throw "Updater must assert panel preflight bounds before binding, transaction, shutdown, or target handoff"
    }
    if ($updaterText -notmatch '\$transactionStarted\s*=\s*\$true[\s\S]*?Stop-ArtemRuntime') {
        throw "Updater rollback ownership must begin only when the production transaction starts"
    }
    if ($updaterText -notmatch 'merge[\s\S]*?--ff-only[\s\S]*?\$targetHead') {
        throw "Updater must merge the exact checked target rather than a moving branch ref"
    }
    if (($updaterText | Select-String -Pattern 'Ensure-ArtemHealthyVisiblePanel' -AllMatches).Matches.Count -lt 4) {
        throw "No-op, success and rollback updater paths must all restore a healthy visible panel"
    }
    if ($updaterText -notmatch 'Test-ArtemCapabilityApplyActive') {
        throw "Software updater must not start during capability Apply"
    }
    if ($updaterText -notmatch 'New-ArtemUpdateLock') {
        throw "Software updater must serialize concurrent update transactions"
    }
    if ($updaterText -notmatch '\$Continuation' -or $updaterText -notmatch 'Assert-ArtemTargetUpdaterLogic') {
        throw "Updater must hand off target-dependent work to an explicit target continuation"
    }
    if ($updaterText -notmatch 'UpdateTransactionState' -or $updaterText -notmatch 'Assert-ArtemProductionBuildIdentity') {
        throw "Updater must persist incomplete state and assert production artifact identity"
    }
    if (
        $updaterLauncherText -notmatch 'Start-Process' -or
        $updaterLauncherText -notmatch '-NoProfile' -or
        $updaterLauncherText -notmatch '-NonInteractive' -or
        $updaterLauncherText -notmatch '-ExecutionPolicy[\s\S]*Bypass' -or
        $updaterLauncherText -notmatch '-WorkingDirectory\s+\$repoRoot' -or
        $updaterLauncherText -notmatch 'runtime-process-created' -or
        $updaterLauncherText -notmatch 'child-start-failed' -or
        $updaterLauncherText -notmatch 'processId'
    ) {
        throw "Windows updater launcher is missing its fixed process and receipt contract"
    }
    if ($updaterLauncherText -match 'cmd\.exe|detached\s*:') {
        throw "Windows updater launcher must not expose a generic shell or detached Node path"
    }

    $watcherText = Get-Content `
        -LiteralPath (Join-Path $PSScriptRoot "watch-kiosk.ps1") `
        -Raw
    if ($watcherText -notmatch 'Invoke-ArtemKioskWatcherLoop') {
        throw "Kiosk watcher entrypoint must delegate to the shared watcher loop"
    }
    if ($kioskPresenceText -notmatch 'ManualStop' -or $kioskPresenceText -notmatch 'Stop-ArtemKiosk') {
        throw "Kiosk watcher must close the dedicated profile after manual shutdown"
    }
    if ($kioskPresenceText -notmatch 'kiosk-watcher-owner' -or $watcherText -notmatch 'presence') {
        throw "Kiosk watcher must stay non-destructive on presence loss and honor single-owner supersession"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot "test-kiosk-watcher.ps1"))) {
        throw "Deterministic kiosk watcher regression must exist beside the watcher policy"
    }

    if ($runtimeCommonText -notmatch 'Knowledge\s*=\s*Join-Path \$runtimeRoot "knowledge"') {
        throw "Runtime path contract must expose the knowledge directory beneath RuntimeRoot"
    }

    # Exercise the knowledge path and initialization contract against an
    # isolated LOCALAPPDATA. Initialization may create the directory, but it
    # must never own or rewrite the owner-maintained file.
    $env:LOCALAPPDATA = $knowledgeContractRoot
    $knowledgePaths = Get-ArtemRuntimePaths
    $expectedKnowledgeRuntimeRoot = Join-Path $knowledgeContractRoot "ArtemControlCenter"
    $expectedKnowledgeRoot = Join-Path $expectedKnowledgeRuntimeRoot "knowledge"
    if ($knowledgePaths.RuntimeRoot -ne $expectedKnowledgeRuntimeRoot) {
        throw "RuntimeRoot no longer follows %LOCALAPPDATA%\\ArtemControlCenter"
    }
    if ($knowledgePaths.Knowledge -ne $expectedKnowledgeRoot) {
        throw "Knowledge path is not beneath RuntimeRoot"
    }
    $repoRootFull = [IO.Path]::GetFullPath($knowledgePaths.RepoRoot)
    $knowledgeRootFull = [IO.Path]::GetFullPath($knowledgePaths.Knowledge)
    if ($knowledgeRootFull.StartsWith(
            $repoRootFull + [IO.Path]::DirectorySeparatorChar,
            [StringComparison]::OrdinalIgnoreCase
        )) {
        throw "Knowledge path must remain outside RepoRoot"
    }

    Initialize-ArtemRuntimeDirectories -Paths $knowledgePaths
    if (-not (Test-Path -LiteralPath $knowledgePaths.Knowledge -PathType Container)) {
        throw "Runtime initialization did not create the knowledge directory"
    }
    $knowledgeFixture = Join-Path $knowledgePaths.Knowledge "coffee-guide.md"
    [IO.File]::WriteAllBytes(
        $knowledgeFixture,
        [Text.Encoding]::UTF8.GetBytes("# deterministic fixture`n")
    )
    $knowledgeBefore = [Convert]::ToBase64String([IO.File]::ReadAllBytes($knowledgeFixture))
    Initialize-ArtemRuntimeDirectories -Paths $knowledgePaths
    $knowledgeAfter = [Convert]::ToBase64String([IO.File]::ReadAllBytes($knowledgeFixture))
    if ($knowledgeBefore -ne $knowledgeAfter) {
        throw "Runtime directory initialization overwrote coffee-guide.md"
    }

    # The real production promotion helper only owns generated dashboard
    # paths. Prove that a promotion leaves the knowledge fixture untouched and
    # keep a source guard for both promotion and updater/rollback ownership.
    $promotionRoot = Join-Path $knowledgeContractRoot "promotion"
    $promotionDashboard = Join-Path $promotionRoot "dashboard"
    $promotionStaged = Join-Path $promotionRoot "staged"
    New-Item -ItemType Directory -Force -Path $promotionDashboard, $promotionStaged | Out-Null
    Set-Content -LiteralPath (Join-Path $promotionDashboard "index.html") -Value "old" -Encoding UTF8
    Set-Content -LiteralPath (Join-Path $promotionStaged "index.html") -Value "new" -Encoding UTF8
    $promotionPaths = [pscustomobject]@{
        DashboardDist = $promotionDashboard
        RollbackDashboard = Join-Path $promotionRoot "rollback"
    }
    Promote-ArtemProductionBuild -Paths $promotionPaths -StagedDashboard $promotionStaged
    if ([Convert]::ToBase64String([IO.File]::ReadAllBytes($knowledgeFixture)) -ne $knowledgeBefore) {
        throw "Production dashboard promotion changed coffee-guide.md"
    }
    $promotionFunction = $runtimeCommonText.Substring(
        $runtimeCommonText.IndexOf("function Promote-ArtemProductionBuild")
    )
    if ($promotionFunction -match '\$Paths\.Knowledge') {
        throw "Dashboard promotion must not own Knowledge"
    }
    if ($updaterText -match '(?im)(?:Move|Remove)-Item[^\r\n]*\$paths\.Knowledge') {
        throw "Updater and rollback must not own Knowledge"
    }

    # Exercise the real AVALAR runtime.env updater against an isolated LOCALAPPDATA.
    $env:LOCALAPPDATA = $rolloutRoot
    $runtimeRoot = Join-Path $rolloutRoot "ArtemControlCenter"
    New-Item -ItemType Directory -Force -Path $runtimeRoot | Out-Null
    $runtimeEnv = Join-Path $runtimeRoot "runtime.env"
    @(
        "PANEL_AGENT_MODE=fixtures",
        "PANEL_AVALAR_MAIN_DEPLOY_ENABLED=true",
        "PANEL_AVALAR_MAIN_DEPLOY_ENABLED=true",
        "PANEL_COFFEE_ACTIONS_ENABLED=false"
    ) | Set-Content -LiteralPath $runtimeEnv -Encoding ASCII

    $configureAvalar = Join-Path $PSScriptRoot "configure-avalar-integration.ps1"
    & $configureAvalar
    $first = Get-Content -LiteralPath $runtimeEnv
    if (($first | Where-Object { $_ -eq "PANEL_AGENT_MODE=production" }).Count -ne 1) {
        throw "AVALAR rollout did not switch the production runtime mode"
    }
    if (($first | Where-Object { $_ -like "PANEL_AVALAR_MAIN_DEPLOY_ENABLED=*" }).Count -ne 1) {
        throw "AVALAR rollout did not remove duplicate gates"
    }
    foreach ($expected in @(
        "PANEL_AVALAR_SMOKE_ENABLED=true",
        "PANEL_AVALAR_STAGE_RESTART_ENABLED=false",
        "PANEL_AVALAR_STAGE_DEPLOY_ENABLED=false",
        "PANEL_AVALAR_MAIN_RESTART_ENABLED=false",
        "PANEL_AVALAR_MAIN_DEPLOY_ENABLED=false",
        "PANEL_COFFEE_ACTIONS_ENABLED=false"
    )) {
        if ($expected -notin $first) {
            throw "Safe AVALAR rollout value missing: $expected"
        }
    }

    & $configureAvalar -EnableStageMutations -EnableMainRestart
    $second = Get-Content -LiteralPath $runtimeEnv
    foreach ($expected in @(
        "PANEL_AVALAR_STAGE_RESTART_ENABLED=true",
        "PANEL_AVALAR_STAGE_DEPLOY_ENABLED=true",
        "PANEL_AVALAR_MAIN_RESTART_ENABLED=true",
        "PANEL_AVALAR_MAIN_DEPLOY_ENABLED=false"
    )) {
        if ($expected -notin $second) {
            throw "Explicit AVALAR rollout value missing: $expected"
        }
    }

    $rolloutAcl = Get-Acl -LiteralPath $runtimeEnv
    if (-not $rolloutAcl.AreAccessRulesProtected) {
        throw "AVALAR rollout must reapply protected runtime.env ACL"
    }
}
finally {
    $env:LOCALAPPDATA = $previousLocalAppData
    Remove-Item -LiteralPath $temporary -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $rolloutRoot -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $knowledgeContractRoot -Recurse -Force -ErrorAction SilentlyContinue
}

$stateRegressionRoot = Join-Path `
    ([IO.Path]::GetTempPath()) `
    ("artem-update-state-write-{0}" -f [guid]::NewGuid())
$stateRegressionPaths = $null
try {
    # Load the production function bodies without executing the updater's main
    # entrypoint. This keeps the regression on the exact Windows code that
    # publishes update-lock, update-state and update-transaction files.
    $ArtemUpdateActivityMax = 32
    $ArtemUpdateActivityCodes = @(
        "started",
        "preparing",
        "installing",
        "stopping",
        "checkout",
        "handoff",
        "target-authoritative",
        "validating",
        "building",
        "artifact-ready",
        "restarting",
        "verifying",
        "rollback",
        "completed"
    )
    $updaterPath = Join-Path $PSScriptRoot "update-production.ps1"
    $updaterTokens = $null
    $updaterErrors = $null
    $updaterAst = [System.Management.Automation.Language.Parser]::ParseFile(
        $updaterPath,
        [ref]$updaterTokens,
        [ref]$updaterErrors
    )
    if ($updaterErrors.Count -gt 0) {
        throw "Updater AST parsing failed during state-write regression"
    }
    foreach ($functionName in @(
        "Write-ArtemUpdateJson",
        "Get-ArtemUpdateActivityHistory",
        "Add-ArtemUpdateActivity",
        "Write-ArtemUpdateState",
        "New-ArtemUpdateLock",
        "Claim-ArtemUpdateLock",
        "Refresh-ArtemUpdateLock",
        "Bind-ArtemUpdateLockRevisions",
        "Assert-ArtemExpectedUpdatePreflight",
        "Write-ArtemUpdateTransaction"
    )) {
        $functionAst = $updaterAst.Find({
            param($node)
            $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
                $node.Name -eq $functionName
        }, $true)
        if ($null -eq $functionAst) {
            throw "Production updater function was not found: $functionName"
        }
        . ([scriptblock]::Create($functionAst.Extent.Text))
    }

    New-Item -ItemType Directory -Force -Path $stateRegressionRoot | Out-Null
    $stateRegressionPaths = [pscustomobject]@{
        RuntimeRoot = $stateRegressionRoot
        UpdateLock = Join-Path $stateRegressionRoot "update-lock.json"
        UpdateState = Join-Path $stateRegressionRoot "update-state.json"
        UpdateTransactionState = Join-Path $stateRegressionRoot "update-transaction.json"
    }
    foreach ($component in @("runtime", "connectivity")) {
        $held = Enter-ArtemStartupGuard -Paths $stateRegressionPaths -Component $component
        if ($null -eq $held) { throw "First boot owner could not acquire $component" }
        try {
            $duplicate = Enter-ArtemStartupGuard -Paths $stateRegressionPaths -Component $component
            if ($null -ne $duplicate) {
                $duplicate.Dispose()
                throw "Concurrent logon could start a second $component"
            }
        }
        finally { $held.Dispose() }
        $next = Enter-ArtemStartupGuard -Paths $stateRegressionPaths -Component $component
        if ($null -eq $next) { throw "Stale file blocked $component recovery" }
        $next.Dispose()
    }
    & {
        # Isolated CIM stubs. The first read still reflects the old level.
        $calls = @{ reads = 0; writes = 0; result = 0 }
        function Get-CimInstance {
            param($Namespace, $ClassName)
            if ($ClassName -eq "WmiMonitorBrightnessMethods") { return [pscustomobject]@{ Active = $true } }
            if ($ClassName -ne "WmiMonitorBrightness") { throw "Unexpected CIM class" }
            $calls.reads++
            return [pscustomobject]@{ Active = $true; CurrentBrightness = if ($calls.reads -eq 1) { 80 } else { 10 } }
        }
        function Invoke-CimMethod {
            param($InputObject, $MethodName, $Arguments)
            if ($MethodName -ne "WmiSetBrightness" -or $Arguments.Brightness -ne 10) { throw "Unexpected write" }
            $calls.writes++
            if ($null -eq $calls.result) { return [pscustomobject]@{ PSComputerName = $null } }
            return [pscustomobject]@{ ReturnValue = $calls.result }
        }
        $helper = Join-Path $PSScriptRoot "system-controls.ps1"
        $result = & $helper -Action set-brightness -Value 10 | ConvertFrom-Json
        if ($calls.writes -ne 1 -or $calls.reads -ne 2 -or $result.brightness.value -ne 10) {
            throw "Brightness must be confirmed by readback after a single write"
        }
        $calls.result = 1
        $result = & $helper -Action set-brightness -Value 10 | ConvertFrom-Json
        if ($calls.writes -ne 2 -or $result.brightness.available) { throw "WMI error treated as success" }
        $calls.result = $null
        $result = & $helper -Action set-brightness -Value 10 | ConvertFrom-Json
        if ($calls.writes -ne 3 -or $calls.reads -ne 3 -or $result.brightness.value -ne 10) {
            throw "A void WMI setter must still be verified through actual brightness"
        }
    }
    $currentHead = "a" * 40
    $targetHead = "b" * 40
    $requestId = "0" * 24
    $directWritePath = Join-Path $stateRegressionRoot "direct.json"

    # The first write must publish by Move because the destination is absent;
    # the second must publish by File.Replace because it already exists.
    Write-ArtemUpdateJson -Path $directWritePath -Payload @{ value = "first" }
    Write-ArtemUpdateJson -Path $directWritePath -Payload @{ value = "second" }
    $directPayload = Get-ArtemJsonPayload -Path $directWritePath
    if ($null -eq $directPayload -or $directPayload.value -ne "second") {
        throw "Windows 5.1 atomic JSON second-write regression failed"
    }

    # Modern manual updater: it owns a lease before preflight, with neither
    # expected revision supplied. Preflight must bind the discovered pair.
    New-ArtemUpdateLock `
        -Paths $stateRegressionPaths `
        -LockRequestId $requestId
    Claim-ArtemUpdateLock `
        -Paths $stateRegressionPaths `
        -LockRequestId $requestId
    Assert-ArtemExpectedUpdatePreflight -HasExpected:$false -Current $currentHead -Target $targetHead
    Bind-ArtemUpdateLockRevisions `
        -Paths $stateRegressionPaths `
        -LockRequestId $requestId `
        -Current $currentHead `
        -Target $targetHead
    $manualLease = Get-ArtemJsonPayload -Path $stateRegressionPaths.UpdateLock
    if (
        [string]$manualLease.expectedCurrentHead -ne $currentHead -or
        [string]$manualLease.expectedTargetHead -ne $targetHead -or
        [int]$manualLease.ownerPid -ne $PID
    ) {
        throw "Manual preflight did not bind the owned lease to its discovered revisions"
    }

    # A panel request owns the externally accepted A/B pair. If preflight sees
    # A/C, it must fail before any mutation can replace B with C or start a handoff.
    $panelStateRoot = Join-Path $stateRegressionRoot "panel-bounds"
    New-Item -ItemType Directory -Force -Path $panelStateRoot | Out-Null
    $panelPaths = [pscustomobject]@{
        RuntimeRoot = $panelStateRoot
        UpdateLock = Join-Path $panelStateRoot "update-lock.json"
        UpdateState = Join-Path $panelStateRoot "update-state.json"
        UpdateTransactionState = Join-Path $panelStateRoot "update-transaction.json"
    }
    $panelTarget = "c" * 40
    New-ArtemUpdateLock -Paths $panelPaths -LockRequestId $requestId -Current $currentHead -Target $targetHead
    Claim-ArtemUpdateLock -Paths $panelPaths -LockRequestId $requestId -Current $currentHead -Target $targetHead
    $targetChanged = $false
    try {
        Assert-ArtemExpectedUpdatePreflight `
            -HasExpected:$true `
            -Current $currentHead `
            -Target $panelTarget `
            -ExpectedCurrent $currentHead `
            -ExpectedTarget $targetHead
    }
    catch {
        $targetChanged = $_.Exception.Message -eq "Update target changed since it was checked in the panel"
    }
    if (-not $targetChanged) { throw "Panel target change did not reject before lease binding" }
    $panelLease = Get-ArtemJsonPayload -Path $panelPaths.UpdateLock
    if (
        [string]$panelLease.expectedCurrentHead -ne $currentHead -or
        [string]$panelLease.expectedTargetHead -ne $targetHead -or
        [int]$panelLease.ownerPid -ne $PID -or
        (Test-Path -LiteralPath $panelPaths.UpdateTransactionState)
    ) {
        throw "Panel target change rewrote the accepted lease or reached handoff"
    }
    Refresh-ArtemUpdateLock -Paths $stateRegressionPaths -LockRequestId $requestId
    Write-ArtemUpdateState -Paths $stateRegressionPaths -Status "checking"
    Write-ArtemUpdateTransaction `
        -Paths $stateRegressionPaths `
        -Phase "started" `
        -PreviousHead $currentHead `
        -TargetHead $targetHead `
        -LockRequestId $requestId
    Write-ArtemUpdateTransaction `
        -Paths $stateRegressionPaths `
        -Phase "building" `
        -PreviousHead $currentHead `
        -TargetHead $targetHead `
        -LockRequestId $requestId
    Write-ArtemUpdateState `
        -Paths $stateRegressionPaths `
        -Status "success" `
        -Result "updated" `
        -CurrentHead $currentHead `
        -TargetHead $targetHead `
        -RequestId $requestId `
        -ServedRevision $targetHead

    $statePayload = Get-ArtemJsonPayload -Path $stateRegressionPaths.UpdateState
    $transactionPayload = Get-ArtemJsonPayload -Path $stateRegressionPaths.UpdateTransactionState
    if ($null -eq $statePayload -or $statePayload.status -ne "success") {
        throw "Update state writer did not publish a terminal state"
    }
    if ($null -eq $transactionPayload -or $transactionPayload.phase -ne "building") {
        throw "Update transaction writer did not replace the existing destination"
    }
    if ($statePayload.events.Count -gt $ArtemUpdateActivityMax) {
        throw "Update activity history exceeded its bounded limit"
    }
    if ($statePayload.events[-1].code -ne "completed") {
        throw "Terminal update state did not retain the completed activity event"
    }
    # A new request is an identity boundary: it may not display phase/history
    # from the previous incomplete transaction while its preflight is failing.
    $newRequestId = "1" * 24
    Write-ArtemUpdateState `
        -Paths $stateRegressionPaths `
        -Status "checking" `
        -CurrentHead $currentHead `
        -TargetHead $targetHead `
        -RequestId $newRequestId `
        -StartedAt ([DateTime]::UtcNow.ToString("o"))
    $freshState = Get-ArtemJsonPayload -Path $stateRegressionPaths.UpdateState
    if (
        [string]$freshState.requestId -ne $newRequestId -or
        $null -ne $freshState.phase -or
        $freshState.events.Count -ne 0
    ) {
        throw "New update request inherited phase or activity from an unrelated transaction"
    }
}
finally {
    Remove-Item -LiteralPath $stateRegressionRoot -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Host "Validated $($files.Count) Windows PowerShell scripts, runtime ACLs, knowledge path/init/promotion isolation, visible kiosk/open recovery, exact-target updater, Scheduled Task SID, AVALAR rollout configuration and Windows 5.1 atomic update state writes."
