# Developer helper: rebuild the base scene and/or render a pose review sheet.
#   .\tools\devloop.ps1 -Build -Ids guard,jab -Views front,side -Size 400 -Out C:\temp\sheet
param(
  [switch]$Build,
  [string]$Ids = "guard,jab,cross",
  [string]$Views = "front,side",
  [int]$Size = 400,
  [string]$Out = "$env:TEMP\fm_sheet",
  [string]$Phases = "",
  [string]$Az = "-35"
)
$root = Split-Path -Parent $PSScriptRoot
$blender = Join-Path (Split-Path -Parent $root) 'tools\blender\blender.exe'
$py = Join-Path $root '.venv\Scripts\python.exe'
$ff = & $py -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
$filter = 'Error|Traceback|File "|FM_|line \d+|Exception'
if ($Build) {
  Push-Location $root; & $py -m fm_core.brand_assets | Out-Null; Pop-Location
  Copy-Item (Join-Path $root 'config\brand.json') (Join-Path $root 'assets\_brand_resolved.json') -Force
  & $blender -b --python (Join-Path $root 'blender\build_base.py') -- --out (Join-Path $root 'assets\fm_base.blend') --brand (Join-Path $root 'assets\_brand_resolved.json') 2>&1 | Where-Object { $_ -match $filter }
}
if (Test-Path $Out) { Remove-Item "$Out\*.png","$Out\*.jpg" -Force -ErrorAction SilentlyContinue }
$extra = @()
if ($Phases) { $extra += @('--phases', $Phases) }
& $blender -b (Join-Path $root 'assets\fm_base.blend') --python (Join-Path $root 'blender\pose_sheet.py') -- --out $Out --ids $Ids --size $Size --views $Views --az $Az @extra 2>&1 | Where-Object { $_ -match $filter }
$files = Get-ChildItem "$Out\*.png" | Sort-Object Name
if ($files.Count -gt 0) {
  $cols = [Math]::Min(6, $files.Count)
  $rows = [Math]::Ceiling($files.Count / $cols)
  $inputs = @(); foreach ($f in $files) { $inputs += @('-i', $f.FullName) }
  $layout = @(); for ($i = 0; $i -lt $files.Count; $i++) { $c = $i % $cols; $r = [Math]::Floor($i / $cols); $layout += "$($c*$Size)_$($r*[int]($Size*1.25))" }
  if ($files.Count -eq 1) { Copy-Item $files[0].FullName "$Out\_sheet.png" -Force; & $ff -hide_banner -loglevel error -y -i $files[0].FullName "$Out\_sheet.jpg" }
  else { & $ff -hide_banner -loglevel error -y @inputs -filter_complex "xstack=inputs=$($files.Count):layout=$($layout -join '|'):fill=black" -frames:v 1 "$Out\_sheet.jpg" }
  "sheet: $Out\_sheet.jpg ($($files.Count) tiles: $(($files | ForEach-Object { $_.BaseName }) -join ', '))"
}
