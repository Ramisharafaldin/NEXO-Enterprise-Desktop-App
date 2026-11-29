$baseDir = $PSScriptRoot
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
$venvPyw = Join-Path $baseDir ".venv\Scripts\pythonw.exe"
if (Test-Path $venvPyw) {
    $pyw = $venvPyw
} else {
    $py = @((Get-Command python -ErrorAction SilentlyContinue).Source, (Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python*\python.exe","C:\Python*\python.exe","C:\Program Files\Python*\python.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1).FullName) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    if (-not $py) { throw "Python executable not found." }
    $pyw = Join-Path (Split-Path $py) "pythonw.exe"
    if (-not (Test-Path $pyw)) { $pyw = $py }
}
$ws = New-Object -ComObject WScript.Shell
$activeDesktop = [Environment]::GetFolderPath("Desktop")
if (Test-Path $activeDesktop) {
    $s = $ws.CreateShortcut("$activeDesktop\NEXO.lnk")
    $s.TargetPath = $pyw
    $s.Arguments = "`"$baseDir\desktop_app.py`""
    $s.WorkingDirectory = $baseDir
    $s.IconLocation = "$baseDir\public\nexo.ico,0"
    $s.Description = "NEXO Enterprise Demand & Supply Chain Planning"
    $s.Save()
}
$legacyDesktop = "$env:USERPROFILE\Desktop"
if (($legacyDesktop -ne $activeDesktop) -and (Test-Path "$legacyDesktop\NEXO.lnk")) {
    Remove-Item "$legacyDesktop\NEXO.lnk" -Force -ErrorAction SilentlyContinue
}
if (Get-Command ie4uinit.exe -ErrorAction SilentlyContinue) {
    Start-Process -FilePath "ie4uinit.exe" -ArgumentList "-show" -NoNewWindow -Wait -ErrorAction SilentlyContinue
}
Write-Host "NEXO Desktop Shortcut configured -> $pyw ($activeDesktop\NEXO.lnk)" -ForegroundColor Green
