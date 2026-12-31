# Prepare a Windows computer to build and check this game. Safe to run again at any time.
#   powershell -ExecutionPolicy Bypass -File Tools\setup_game_computer.ps1            report only
#   powershell -ExecutionPolicy Bypass -File Tools\setup_game_computer.ps1 -Install   ask, then install
#   ... -Install -Yes git,python   install these without asking (the person has said yes)
#   ... -Runner <count> -Repository <owner/name> [-RunnerFolder <folder>]   set up GitHub runners, by
#       default in actions-runners at the root of this drive, for short paths; needs `gh auth login` first
# Works in the PowerShell that ships with Windows (5.1). It changes no global setting: what only the
# person can do is printed as steps.
param([switch]$Install, [string[]]$Yes = @(), [int]$Runner = 0, [string]$Repository = '', [string]$RunnerFolder = '')
$ErrorActionPreference = 'Stop'
$Yes = @($Yes -split ',' | ForEach-Object { $_.Trim() }) # -File passes `a,b` as one text
$project = Split-Path $PSScriptRoot
$script:left = @()

function Show($state, $name, $detail) { '{0,-12} {1,-22} {2}' -f $state, $name, $detail }
function Find-Command($name) { (Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source }
function Update-Path {
    $env:Path = @([Environment]::GetEnvironmentVariable('Path', 'Machine'), [Environment]::GetEnvironmentVariable('Path', 'User')) -join ';'
}
function Get-Version($file, $argument) {
    $ErrorActionPreference = 'Continue' # some tools print their version as an error
    ((& $file $argument 2>&1 | Out-String) -split "`n" | Where-Object { $_ -match '\d' } | Select-Object -First 1) -replace '\s+$', ''
}

# --- what an agent can install, after a yes ---
$tools = @(
    @{ key = 'git'; name = 'Git'; id = 'Git.Git'; command = 'git'; version = '--version' },
    @{ key = 'lfs'; name = 'Git LFS'; id = 'GitHub.GitLFS'; command = 'git-lfs'; version = '--version' },
    @{ key = 'gh'; name = 'GitHub command line'; id = 'GitHub.cli'; command = 'gh'; version = '--version' },
    @{ key = 'pwsh'; name = 'PowerShell 7'; id = 'Microsoft.PowerShell'; command = 'pwsh'; version = '--version' },
    @{ key = 'python'; name = 'Python 3'; id = 'Python.Python.3.13'; command = 'python'; version = '--version'; good = '^Python 3\.(9|\d\d)' },
    @{ key = 'blender'; name = 'Blender'; id = 'BlenderFoundation.Blender'; command = 'blender'; version = '--version'; folder = "$env:ProgramFiles\Blender Foundation\Blender*\blender.exe" },
    @{ key = 'ffmpeg'; name = 'FFmpeg'; id = 'Gyan.FFmpeg'; command = 'ffmpeg'; version = '-version' }
)
foreach ($tool in $tools) {
    $found = Find-Command $tool.command
    if (!$found -and $tool.folder) { $found = (Get-Item $tool.folder -ErrorAction SilentlyContinue | Select-Object -Last 1).FullName }
    $version = if ($found) { Get-Version $found $tool.version }
    if ($found -and (!$tool.good -or $version -match $tool.good)) { Show 'found' $tool.name $version; continue }
    $why = if ($found) { "$found is $version, which is too old or not Python" } else { 'missing' }
    $go = $Yes -contains $tool.key
    if ($Install -and !$go) { $go = (Read-Host "$($tool.name): $why. Install $($tool.id) with winget? [y/N]") -match '^y' }
    if (!$Install -or !$go) { Show 'recommended' $tool.name "$why; -Install -Yes $($tool.key)"; continue }
    if (!(Find-Command 'winget')) { Show 'recommended' $tool.name 'install "App Installer" from the Microsoft Store first'; continue }
    winget install --exact --id $tool.id --source winget --accept-source-agreements --accept-package-agreements --disable-interactivity | Out-Host
    if ($LASTEXITCODE) { Show 'failed' $tool.name "winget ended with $LASTEXITCODE"; continue }
    Update-Path
    $found = Find-Command $tool.command
    if ($tool.good -and (!$found -or (Get-Version $found $tool.version) -notmatch $tool.good)) {
        Show 'failed' $tool.name "$($tool.id) is installed, but ``$($tool.command)`` still starts $found"
        $script:left += "Turn off the alias for $($tool.command) in Settings, Apps, Advanced app settings, App execution aliases. It hides the installed $($tool.name)."
        continue
    }
    Show 'installed' $tool.name $tool.id
}
if (Find-Command 'git-lfs') {
    # without these filters a checkout holds small text files in place of the assets
    $on = git -C $project config --get filter.lfs.process
    $go = $Install -and !$on -and (($Yes -contains 'lfs') -or (Read-Host 'Git LFS filters: off. Turn them on for this repository? [y/N]') -match '^y')
    if ($on) { Show 'found' 'Git LFS filters' '' }
    elseif ($go) { git -C $project lfs install --local | Out-Host; Show $(if ($LASTEXITCODE) { 'failed' } else { 'installed' }) 'Git LFS filters' 'for this repository; run `git lfs pull` if its assets are small text files' }
    else { Show 'recommended' 'Git LFS filters' 'off; -Install -Yes lfs' }
}

# --- the compiler: its license is the person's to accept ---
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$compiler = if (Test-Path $vswhere) { & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property displayName }
if ($compiler) { Show 'found' 'C++ compiler' $compiler }
else {
    Show 'recommended' 'C++ compiler' 'missing'
    $script:left += 'Read the Visual Studio Build Tools license (https://visualstudio.microsoft.com/license-terms/). Once you accept it, an agent may run: winget install --exact --id Microsoft.VisualStudio.BuildTools --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"'
}

# --- the engine ---
$uproject = Get-ChildItem $project -Filter *.uproject | Select-Object -First 1
if ($uproject) {
    $wanted = (Get-Content $uproject.FullName -Raw | ConvertFrom-Json).EngineAssociation
    # the same places as `engine_of` in checks\unreal.py
    $engine = if ($env:UNREAL_ENGINE_DIR) { $env:UNREAL_ENGINE_DIR } else { (Get-ItemProperty "HKLM:\SOFTWARE\EpicGames\Unreal Engine\$wanted" -ErrorAction SilentlyContinue).InstalledDirectory }
    if (!$engine) { $engine = (Get-ItemProperty 'HKCU:\Software\Epic Games\Unreal Engine\Builds' -ErrorAction SilentlyContinue).$wanted }
    if ($engine -and (Test-Path $engine)) { Show 'found' "Unreal $wanted" $engine }
    else {
        Show 'recommended' "Unreal $wanted" 'missing'
        $script:left += "Install the Epic Games Launcher (https://store.epicgames.com/download), sign in, accept the Unreal Engine license, and install version $wanted."
    }
}
$config = Join-Path $env:APPDATA 'Unreal Engine\UnrealBuildTool\BuildConfiguration.xml'
$shared = $false
if (Test-Path $config) { $shared = (Get-Content $config -Raw) -match '<UEBuildConfiguration>[\s\S]*<bAllowHotReloadFromIDE>\s*false' }
if ($shared) { Show 'found' 'Builds beside editors' $config }
else {
    Show 'recommended' 'Builds beside editors' 'an open editor blocks every other build'
    $script:left += "In $config, put <UEBuildConfiguration><bAllowHotReloadFromIDE>false</bAllowHotReloadFromIDE></UEBuildConfiguration> inside <Configuration>. It lets one checkout build while an editor of another is open. Then never build a checkout while its own editor is open: the build would replace files that the editor uses."
}

# --- the computer itself ---
$smi = Find-Command 'nvidia-smi'
if ($smi) { Show 'found' 'GPU' ((& $smi --query-gpu=name,memory.total,driver_version --format=csv,noheader) -join '; ') }
else { Show 'recommended' 'GPU' 'no NVIDIA driver found; path tracing in real time needs a strong GPU with hardware ray tracing' }
$system = Get-CimInstance Win32_OperatingSystem
$commit = [math]::Round($system.TotalVirtualMemorySize / 1MB)
Show $(if ($commit -ge 96) { 'found' } else { 'recommended' }) 'RAM plus page file' "$commit GB"
if ($commit -lt 96) { $script:left += 'Enlarge the page file so that it and the RAM make about 128 GB or more (System, Advanced system settings, Performance, Advanced, Virtual memory). An editor, a compile and a capture together need that much.' }
$long = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -ErrorAction SilentlyContinue).LongPathsEnabled
if ($long -eq 1) { Show 'found' 'Long paths' 'on' }
else { Show 'recommended' 'Long paths' 'off'; $script:left += 'Turn on long paths (https://learn.microsoft.com/windows/win32/fileio/maximum-file-path-limitation), or keep checkouts near the root of a drive.' }

$computer = if ($env:COMPUTER_HOME) { $env:COMPUTER_HOME } else { Join-Path $HOME '.factory-computer' }
$guard = "$PSScriptRoot\checks\guard.py"
if ((Test-Path $guard) -and !(Select-String -Path $guard -Pattern 'factory-computer' -Quiet)) { Show 'found' 'own job guard' 'Tools\checks\guard.py' }
elseif ((Test-Path "$computer\computer.py") -and (Test-Path "$computer\computer.json")) { Show 'found' 'computer command' $computer }
else { Show 'recommended' 'computer command' 'run `computer.py setup` from the factory plugin (its computer.md says how)' }

$gh = Find-Command 'gh'
$signedIn = $false
if ($gh) { $ErrorActionPreference = 'Continue'; & $gh api user --silent 2>$null; $signedIn = $LASTEXITCODE -eq 0; $ErrorActionPreference = 'Stop' }
if ($signedIn) { Show 'found' 'GitHub sign-in' 'gh' }
else { Show 'recommended' 'GitHub sign-in' 'needed for pushes and runners'; $script:left += 'Sign in to GitHub: run `gh auth login`, then `gh auth setup-git`.' }

# --- runners, in the person's own session: a service has no desktop, and a game needs one ---
if ($Runner -gt 0) {
    if (!$Repository) { throw 'Name the repository: -Repository owner/name' }
    if (!$signedIn) { throw 'Sign in first: gh auth login' }
    if ((& $gh api "repos/$Repository" --jq .private) -ne 'true') { throw "$Repository is not private. A runner here would run any stranger's pull request." }
    # not the repository's own `actions/runners/downloads`, which can be empty even for an admin
    # read as objects: PowerShell 5.1 drops the quotes that a filter for gh would need
    $download = (& $gh api repos/actions/runner/releases/latest | Out-String | ConvertFrom-Json).assets | Where-Object { $_.name -like 'actions-runner-win-x64-*.zip' }
    if (!$download) { throw 'Got no runner for Windows from the latest release of https://github.com/actions/runner. If gh failed, it says why above.' }
    if (!$RunnerFolder) { $RunnerFolder = Join-Path (Split-Path $project -Qualifier) '\actions-runners' }
    $base = Join-Path $RunnerFolder ($Repository -replace '/', '-')
    New-Item -ItemType Directory $base -Force | Out-Null
    $zip = Join-Path $base $download.name
    if (!(Test-Path $zip)) { $ProgressPreference = 'SilentlyContinue'; Invoke-WebRequest $download.browser_download_url -OutFile $zip -UseBasicParsing }
    if ("sha256:$((Get-FileHash $zip -Algorithm SHA256).Hash)" -ne $download.digest) { Remove-Item $zip; throw 'The runner download does not match its checksum. Run this again.' }
    foreach ($i in 1..$Runner) {
        $folder = Join-Path $base "$i"
        if (!(Test-Path "$folder\.runner")) {
            New-Item -ItemType Directory $folder -Force | Out-Null
            Expand-Archive $zip $folder -Force
            $token = & $gh api -X POST "repos/$Repository/actions/runners/registration-token" --jq .token
            if ($LASTEXITCODE) { throw "GitHub gave no token to register a runner; gh says why above. It needs admin rights on $Repository." }
            & "$folder\config.cmd" --unattended --replace --url "https://github.com/$Repository" --token $token --name "$env:COMPUTERNAME-$i" --labels unreal | Out-Host
            if ($LASTEXITCODE) { throw "Runner $i could not be registered." }
        }
        $task = "GitHub runner $($Repository -replace '/', '-') $i"
        $action = New-ScheduledTaskAction -Execute "$folder\run.cmd" -WorkingDirectory $folder
        $trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
        $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 99 -RestartInterval (New-TimeSpan -Minutes 1)
        Register-ScheduledTask -TaskName $task -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
        if ((Get-ScheduledTask -TaskName $task).State -ne 'Running') { Start-ScheduledTask -TaskName $task }
        Show 'installed' "Runner $i" $folder
    }
}

if ($script:left) {
    "`nOnly the person can do these:"
    $i = 0
    foreach ($step in $script:left) { $i++; "$i. $step" }
}
