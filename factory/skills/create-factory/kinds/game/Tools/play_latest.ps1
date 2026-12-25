# Start the newest package of the game, and say which commit it is.
#   powershell -File Tools\play_latest.ps1            play it
#   powershell -File Tools\play_latest.ps1 -Shortcut  put "Play latest" on the desktop
# When the default branch has moved on, it offers to package that first. Packages come from the night
# run (Tools\checks\night.py) and live in a folder of this game's in GAME_BUILDS, or in GameBuilds in
# the home folder.
param([switch]$Shortcut)
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot
$name = [IO.Path]::GetFileNameWithoutExtension((Get-ChildItem $project -Filter *.uproject | Select-Object -First 1).Name)
$builds = Join-Path $(if ($env:GAME_BUILDS) { $env:GAME_BUILDS } else { Join-Path $HOME 'GameBuilds' }) $name

if ($Shortcut) {
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) "Play latest $name.lnk"))
    $link.TargetPath = 'powershell.exe'
    $link.Arguments = "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    $link.WorkingDirectory = $project
    $link.Save()
    "Made $($link.FullName)"
    return
}

$latestFile = Join-Path $builds 'latest.txt'
$commit = if (Test-Path $latestFile) { (Get-Content $latestFile -Raw).Trim() }
if ($commit -and !(Test-Path (Join-Path $builds "$commit\built.json"))) { $commit = $null }  # its package is gone
git -C $project fetch --quiet origin
if ($LASTEXITCODE) { 'Could not reach the server, so there may be newer changes than this knows of.' }
$newest = git -C $project rev-parse origin/HEAD
if ($LASTEXITCODE) { throw 'Could not read the newest commit. Run: git remote set-head origin --auto' }

if ($newest -ne $commit) {
    $behind = if ($commit) { "The newest package is $(git -C $project rev-list --count "$commit..$newest") changes behind." } else { 'There is no package yet.' }
    if ((Read-Host "$behind Make a fresh one first? [y/N]") -match '^y') {
        # its own checkout, so the one someone works in stays as it is
        New-Item -ItemType Directory $builds -Force | Out-Null
        $fresh = Join-Path $builds 'source'
        if (!(Test-Path $fresh)) { git -C $project worktree add --detach $fresh $newest }
        git -C $fresh checkout --quiet --detach --force $newest
        if ($LASTEXITCODE) { throw "Could not check out $newest in $fresh" }
        $keep = @(Get-Content (Join-Path $fresh 'Tools\checks\keep.txt') | Where-Object { $_ -match '^[^#]' } | ForEach-Object { '-e', $_.Trim() })
        git -C $fresh clean -ffdx --quiet @keep # the last package's leftovers
        if ($LASTEXITCODE) { throw "Could not clean $fresh" }
        python (Join-Path $fresh 'Tools\checks\night.py') --package-only --project $fresh --builds (Split-Path $builds) --out (Join-Path $builds 'log')
        if ($LASTEXITCODE) { throw "The package failed: see $builds\log\package.log" }
        $commit = $newest
    }
}
if (!$commit) { return }
$game = Get-ChildItem (Join-Path $builds "$commit\Windows*\*.exe") | Select-Object -First 1
if (!$game) { throw "No game in $(Join-Path $builds $commit)" }
"Playing $($commit.Substring(0, 9)): $(git -C $project log -1 --format='%s, %cr' $commit)"
"Say what you think in the project chat, with $($commit.Substring(0, 9))."
Start-Process $game.FullName -WorkingDirectory $game.DirectoryName
