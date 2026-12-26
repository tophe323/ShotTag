# Installs dist\ShotTag-Setup.exe on this (GitHub) computer and tries the installed app.
# Writes to out\: the self-test's answer, the list of packaged files with checksums, the installer's checksum.
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force out | Out-Null
$setup = Resolve-Path dist\ShotTag-Setup.exe
$hash = (Get-FileHash $setup).Hash
"$hash  ShotTag-Setup.exe" | Tee-Object dist\ShotTag-Setup.exe.sha256 | Tee-Object out\installer.sha256
"Installer: $((Get-Item $setup).Length) bytes" | Tee-Object out\installer.size

$p = Start-Process $setup '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait -PassThru
if ($p.ExitCode) { throw "The installer failed: $($p.ExitCode)" }
$app = "$env:LOCALAPPDATA\Programs\ShotTag"

# Every packaged file arrived unchanged
function Get-List($root) {
    Get-ChildItem $root -Recurse -File | Where-Object Name -notlike 'unins*' | ForEach-Object {
        [pscustomobject]@{ path = $_.FullName.Substring((Resolve-Path $root).Path.Length + 1); size = $_.Length
                           sha256 = (Get-FileHash $_.FullName).Hash; version = $_.VersionInfo.FileVersion } } | Sort-Object path
}
$built = Get-List dist\ShotTag
$installed = Get-List $app
$built | Export-Csv out\files.csv -NoTypeInformation
if (Compare-Object $built $installed -Property path, size, sha256) { throw 'Installed files differ from the built ones' }
"$($installed.Count) files installed, identical to the build"

# ONNX Runtime 1.32 was built with Visual C++ 14.44: an older runtime beside it can crash
foreach ($f in 'msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll') {
    $v = (Get-Item "$app\_internal\$f").VersionInfo
    if ([version]"$($v.FileMajorPart).$($v.FileMinorPart)" -lt [version]'14.44') { throw "$f is too old: $($v.FileVersion)" }
}

# The bundled parts answer
$json = "$PWD\out\selftest.json"
$p = Start-Process "$app\ShotTag.exe" "--selftest `"$json`"" -Wait -PassThru
Get-Content $json -Encoding utf8
if ($p.ExitCode) { throw "Self-test failed: $($p.ExitCode)" }

# Two normal starts. The first ever asks where to keep ShotTag's data; once that is known, the main window opens.
function Test-Start($title) {
    $p = Start-Process "$app\ShotTag.exe" -PassThru
    Start-Sleep 20
    $p.Refresh()
    if ($p.HasExited) { throw "ShotTag closed by itself: $($p.ExitCode)" }
    "Start: running after 20 s, window title '$($p.MainWindowTitle)'" | Tee-Object out\start.txt -Append
    if ($p.MainWindowTitle -notlike $title) { throw "Expected the window '$title'" }
    Stop-Process $p
    Wait-Process $p.Id -ErrorAction SilentlyContinue
}
Test-Start 'Data folder'
$env:SHOTTAG_DATA = "$env:RUNNER_TEMP\shottag-data"
New-Item -ItemType Directory -Force $env:SHOTTAG_DATA | Out-Null
Test-Start 'ORB > ShotTag 0.5.0'
