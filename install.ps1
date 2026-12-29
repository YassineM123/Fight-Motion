<#
Fight Motion - installer (safe to run again at any time; it only adds what is missing).

  powershell -ExecutionPolicy Bypass -File install.ps1 [-InstallWorkflows] [-SkipBlender]

What it does
  1. Python environment in .venv (Pillow, NumPy, OpenCV, PyAV, imageio-ffmpeg, MediaPipe)
  2. Blender 4.5 LTS portable in ..\tools\blender  (about 400 MB download, asks first)
  3. MPFB character add-on inside that portable Blender (46 MB)
  4. Builds the character, arena, brand textures and illustration cards
  5. Regenerates the ComfyUI workflows against your installation
  6. -InstallWorkflows : copies them into ComfyUI\user\default\workflows\FightMotion
     (existing files are never overwritten)

It does NOT download any AI model and does not touch your ComfyUI installation
unless -InstallWorkflows is given.
#>
param([switch]$InstallWorkflows, [switch]$SkipBlender, [switch]$Yes)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$tools = Join-Path (Split-Path -Parent $root) "tools"
$blender = Join-Path $tools "blender\blender.exe"
$dl = Join-Path $tools "_downloads"
$blenderUrl = "https://download.blender.org/release/Blender4.5/blender-4.5.9-windows-x64.zip"
$mpfbUrl = "https://extensions.blender.org/download/sha256:c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad/add-on-mpfb-v2.0.18.zip"

function Step($t) { Write-Host "`n== $t" -ForegroundColor Cyan }

Step "Python environment"
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    $sys = (Get-Command py -ErrorAction SilentlyContinue)
    if ($sys) { & py -3 -m venv (Join-Path $root ".venv") } else { & python -m venv (Join-Path $root ".venv") }
}
& $py -m pip install --quiet --disable-pip-version-check -r (Join-Path $root "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
Write-Host "ok: $py"

if (-not $SkipBlender) {
    Step "Blender 4.5 LTS (portable)"
    if (-not (Test-Path $blender)) {
        if (-not $Yes) {
            $a = Read-Host "Blender is not installed in $tools\blender. Download it now (about 400 MB)? [y/N]"
            if ($a -notmatch '^[yY]') { throw "Blender is required for the 3D engine. Re-run and answer y, or set its path in config\local.json." }
        }
        New-Item -ItemType Directory -Force $dl | Out-Null
        $zip = Join-Path $dl "blender-4.5.9-windows-x64.zip"
        if (-not (Test-Path $zip)) { & curl.exe -L --fail -o $zip $blenderUrl; if ($LASTEXITCODE -ne 0) { throw "download failed" } }
        Expand-Archive -Path $zip -DestinationPath $tools -Force
        $ex = Join-Path $tools "blender-4.5.9-windows-x64"
        if (Test-Path (Join-Path $tools "blender")) { Remove-Item -Recurse -Force (Join-Path $tools "blender") }
        Rename-Item $ex "blender"
        New-Item -ItemType Directory -Force (Join-Path $tools "blender\portable") | Out-Null   # keeps all settings inside this folder
    }
    Write-Host "ok: $blender"

    Step "MPFB character add-on"
    $ext = Join-Path $tools "blender\portable\extensions\user_default\mpfb"
    if (-not (Test-Path $ext)) {
        New-Item -ItemType Directory -Force $dl | Out-Null
        $zip = Join-Path $dl "mpfb-2.0.18.zip"
        if (-not (Test-Path $zip)) { & curl.exe -L --fail -o $zip $mpfbUrl; if ($LASTEXITCODE -ne 0) { throw "download failed" } }
        & $blender -b --command extension install-file -r user_default -e $zip | Out-Null
        if (-not (Test-Path $ext)) { throw "MPFB installation failed" }
    }
    Write-Host "ok: $ext"

    Step "Character, arena, brand textures, illustration cards"
    & $py (Join-Path $root "fm.py") build
    if ($LASTEXITCODE -ne 0) { throw "asset build failed" }
}

Step "ComfyUI workflows"
$wfArgs = @((Join-Path $root "comfy\build_workflows.py"))
if ($InstallWorkflows) {
    $cfg = & $py -c "import sys; sys.path.insert(0, r'$root'); from fm_core import project; print(project.load_local()['comfy_dir'])"
    $wfArgs += @("--install", $cfg)
}
& $py @wfArgs

Step "System check"
& $py (Join-Path $root "fm.py") doctor
Write-Host "`nReady. Try:  .\fm.bat make my_first_drill --prompt `"jab, cross, lead hook`" --duration 10 --preset fast" -ForegroundColor Green
