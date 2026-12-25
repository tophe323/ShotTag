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
                           sha256 = (Get-FileHash $_.FullName).Hash } } | Sort-Object path
}
$built = Get-List dist\ShotTag
$installed = Get-List $app
$built | Export-Csv out\files.csv -NoTypeInformation
if (Compare-Object $built $installed -Property path, size, sha256) { throw 'Installed files differ from the built ones' }
"$($installed.Count) files installed, identical to the build"

# The bundled parts answer
$json = "$PWD\out\selftest.json"
$p = Start-Process "$app\ShotTag.exe" "--selftest `"$json`"" -Wait -PassThru
Get-Content $json -Encoding utf8
if ($p.ExitCode) { throw "Self-test failed: $($p.ExitCode)" }

# A normal start: its window opens and it is still running 20 seconds later
$p = Start-Process "$app\ShotTag.exe" -PassThru
Start-Sleep 20
$p.Refresh()
if ($p.HasExited) { throw "ShotTag closed by itself: $($p.ExitCode)" }
"Normal start: running after 20 s, window title '$($p.MainWindowTitle)'" | Tee-Object out\start.txt
if ($p.MainWindowTitle -notlike '*ShotTag*') { throw 'No ShotTag window' }
Stop-Process $p
