# Release a new version of Studio, like the desktop and mobile apps: on ybtianke.com, where installed Studios look for it.
#   npm.cmd run release                       the next version (0.8.6, 0.8.7, ...)
#   npm.cmd run release -- -Version 0.9.0     a version of your choice
#   npm.cmd run release -- -Try               only build and test this folder as it is: nothing is committed, pushed or published
#   npm.cmd run release -- -IncludeNew        also commit the new files in this folder that git does not know yet
# It raises the version, commits everything in this folder (new files only with -IncludeNew: without it, it names them and stops before
# anything is changed), builds the installer, and the tool with a Blender of its own, and runs every
# test on them (half an hour). Only then it signs the notice (release.py), pushes main, copies both files to the server and publishes them
# with the site's app-release.js. It stops at the first failure and can be run again: until a version is published (then it has a git tag)
# the same number is used. Installed Studios take the version one after another over -Hours hours (0: all at their next look), so a
# mistake can be put right, with a newer version, before everyone has it.
param([ValidatePattern('^(\d{1,4}\.\d{1,4}\.\d{1,4})?$')][string]$Version = '', [string]$NotesEn = 'Fixes and improvements', [string]$NotesZh = '',
    [ValidateRange(0, 336)][int]$Hours = 24, [switch]$Try, [switch]$IncludeNew)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

# as in ../website/release-all.ps1
$server = 'root@140.143.126.161'
$key = Join-Path (Split-Path $PSScriptRoot) 'website\scripts\vm-key'
$ssh = 'C:\Program Files\Git\usr\bin\ssh.exe'
$scp = 'C:\Program Files\Git\usr\bin\scp.exe'

function Step($text) { Write-Host "`n=== $text" -ForegroundColor Cyan }
function Check($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit $LASTEXITCODE). Nothing was published." } }
function Remote($command) { & $ssh -i $key -o BatchMode=yes -o ConnectTimeout=60 $server $command; Check 'ssh' }
function Upload($files, $to) { & $scp -i $key -o BatchMode=yes -o ConnectTimeout=60 @files "${server}:$to/"; Check 'Upload' }
function Quoted($text) { "'" + ($text -replace "'", "'\''") + "'" }
# GitHub runs only those that need no Blender (.github/workflows/check.yml); here are all of them, on what is going to be published
function Test-All {
    Step 'Build'
    if (-not (Test-Path node_modules)) { npm.cmd ci; Check 'npm ci' }
    npm.cmd run dist; Check 'Build'
    python build.py; Check 'Build with Blender' # what the tests run on; the installer uses the Blender of the PC
    Step 'Test'
    ruff check .; Check 'ruff (python -m pip install ruff)'
    ruff format --check .; Check 'ruff format'
    npm.cmd run test:app; Check 'Tests of the window and the workspace'
    npm.cmd run test:ui; Check 'Tests of the page'
    node tests/packaged.cjs; Check 'Opening the built Studio' # an installer whose window stays empty is never published
    python tests/run.py --full; Check 'Tests in Blender'
}

if ($Try) {
    Test-All
    Write-Host "`nEverything passed. Nothing was committed, pushed or published." -ForegroundColor Green
    return
}

# 'git add -A' below takes every file of this folder to GitHub, and the commit stays when a test fails later (the build names the commit it
# was made from, so it comes first). Changed files are meant to go; a new one may be here by accident, so it is named before anything is written
$new = @(git ls-files --others --exclude-standard); Check 'git ls-files'
if ($new.Count -and -not $IncludeNew) {
    Write-Host "`nNew files in this folder that git does not know yet ($($new.Count)):" -ForegroundColor Yellow
    $new | Select-Object -First 40 | ForEach-Object { Write-Host "  $_" }
    if ($new.Count -gt 40) { Write-Host "  ... and $($new.Count - 40) more: git ls-files --others --exclude-standard" }
    throw "A release commits everything in this folder and pushes it to GitHub. Nothing was changed. Remove these files or name them in .gitignore, or release with -IncludeNew to commit them too."
}

Step 'Server reachable'
if (-not (Test-Path $key)) { throw "The key of the server is not there: $key" }
Remote 'echo ok'
if ((git branch --show-current) -ne 'main') { throw 'This folder is not on the main branch.' }
git fetch --quiet --tags origin; Check 'git fetch'

$now = [string](Get-Content package.json -Raw -Encoding UTF8 | ConvertFrom-Json).version
if (-not $Version) {
    $Version = $now
    if (git tag --list "v$now") { $n = [version]$now; $Version = "$($n.Major).$($n.Minor).$($n.Build + 1)" }
}
if ([version]$Version -lt [version]$now) { throw "Version $Version is older than $now." }
if (git tag --list "v$Version") { throw "Version $Version was published before. Choose a newer one." }

Step "Studio $Version"
npm.cmd version $Version --no-git-tag-version --allow-same-version; Check 'npm version'
python guide-src/make_guide.py; Check 'Guide'
git add -A; Check 'git add'
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    git diff --cached --stat
    git commit --quiet -m "Release $Version"; Check 'git commit'
}

Test-All

Step 'Sign'
python release.py --hours $Hours; Check 'Sign'

Step 'Publish on ybtianke.com'
git push origin main; Check 'git push'
$exe = "dist/setup/Ybtianke-Studio-Setup-$Version.exe"
$notice = 'dist/setup/studio-release.json'
$dir = "$(Remote 'mktemp -d /tmp/m3d-release.XXXXXXXXXX')".Trim() # a folder of its own: not a fixed name others could make first
if ($dir -notmatch '^/tmp/m3d-release\.[A-Za-z0-9]{10}$') { throw "Unexpected folder from the server: $dir" }
$zh = if ($NotesZh) { " --zh $(Quoted $NotesZh)" } else { '' }
# as a UTF-8 file, so Chinese notes survive. app-release.js copies the installer first and the notice after it
$sh = "set -e`ntrap 'rm -rf $dir' EXIT`ncd /opt/model3d`nnode backend/scripts/app-release.js ybstudio $dir/$(Split-Path $exe -Leaf) --version $Version --also $dir/studio-release.json --en $(Quoted $NotesEn)$zh`n"
$local = Join-Path $env:TEMP 'ybstudio-publish.sh'
[IO.File]::WriteAllText($local, $sh, (New-Object Text.UTF8Encoding($false)))
Upload @($exe, $notice, $local) $dir
Remote "bash $dir/ybstudio-publish.sh"
git tag "v$Version"; Check 'git tag'
git push --quiet origin "v$Version"
if ($LASTEXITCODE -ne 0) { Write-Warning "Studio $Version is published, but its tag did not reach GitHub: git push origin v$Version" }

Step 'What installed Studios see'
$live = & $ssh -i $key -o BatchMode=yes -o ConnectTimeout=60 $server "curl -fsS -m 30 $((Get-Content package.json -Raw -Encoding UTF8 | ConvertFrom-Json).updates)"
if ("$live".Trim() -eq (Get-Content $notice -Raw).Trim()) { Write-Host "Studio $Version is out. Installed Studios fetch it within $($Hours + 6) hours (from 0.9.0 on: $($Hours + 4))." -ForegroundColor Green }
else { Write-Warning "Studio $Version was published, but the site did not show it when asked from the server. Open the address of 'updates' in package.json in a browser." }
