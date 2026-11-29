<#
.SYNOPSIS
    NEXO Enterprise Supply Chain Planning - Windows Fresh-Install Setup
.DESCRIPTION
    Bootstraps an isolated Python .venv, installs Python & Node dependencies,
    builds the production Vite bundle (dist/), and configures the Desktop shortcut.
#>

$ErrorActionPreference = "Stop"
$RepoRoot = $PSScriptRoot
Set-Location $RepoRoot

Write-Host "===============================================================================" -ForegroundColor Cyan
Write-Host "   NEXO Enterprise Demand & Supply Chain Planning - Fresh Installation Setup" -ForegroundColor Cyan
Write-Host "===============================================================================" -ForegroundColor Cyan
Write-Host ""

function Find-Python311 {
    $candidates = @()
    $cmdPy = Get-Command python -ErrorAction SilentlyContinue
    if ($cmdPy) { $candidates += $cmdPy.Source }

    $cmdPyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($cmdPyLauncher) {
        try {
            $p311 = & py -3.11 -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $p311) { $candidates += $p311.Trim() }
        } catch {}
        try {
            $p3 = & py -3 -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $p3) { $candidates += $p3.Trim() }
        } catch {}
    }

    $candidates += (
        Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python*\python.exe", "C:\Python*\python.exe", "C:\Program Files\Python*\python.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending |
        Select-Object -ExpandProperty FullName
    )

    foreach ($exe in ($candidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -Unique)) {
        try {
            $verRaw = & $exe -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $verRaw) {
                $parts = $verRaw.Trim().Split('.')
                $maj = [int]$parts[0]
                $min = [int]$parts[1]
                if ($maj -eq 3 -and $min -ge 11) {
                    return $exe
                }
            }
        } catch {}
    }
    return $null
}

function Find-Node18 {
    $cmdNode = Get-Command node -ErrorAction SilentlyContinue
    if ($cmdNode) {
        try {
            $ver = (& node -v 2>$null).Trim().TrimStart('v')
            $maj = [int]($ver.Split('.')[0])
            if ($maj -ge 18) { return $cmdNode.Source }
        } catch {}
    }
    return $null
}

# 1. Verify or Provision Python 3.11+
Write-Host "[1/5] Checking Python 3.11+..." -ForegroundColor Yellow
$pythonExe = Find-Python311
if (-not $pythonExe) {
    Write-Host "Python 3.11+ not detected." -ForegroundColor DarkYellow
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "Attempting installation via winget (Python.Python.3.11)..." -ForegroundColor Cyan
        winget install -e --id Python.Python.3.11 --accept-package-agreements --accept-source-agreements
        $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
        $pythonExe = Find-Python311
    }
    if (-not $pythonExe) {
        Write-Host "Downloading official Python 3.11.9 installer (Authenticode verified)..." -ForegroundColor Cyan
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $pyInstaller = Join-Path $env:TEMP "python-3.11.9-amd64.exe"
        Invoke-WebRequest -Uri "https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe" -OutFile $pyInstaller
        $sig = Get-AuthenticodeSignature $pyInstaller
        if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "Python Software Foundation") {
            Remove-Item $pyInstaller -Force -ErrorAction SilentlyContinue
            throw "Python installer Authenticode signature verification failed! Please install Python 3.11+ manually from https://www.python.org/downloads/."
        }
        Start-Process -FilePath $pyInstaller -ArgumentList "/quiet InstallAllUsers=0 PrependPath=1 Include_test=0" -Wait
        Remove-Item $pyInstaller -Force -ErrorAction SilentlyContinue
        $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
        $pythonExe = Find-Python311
    }
}
if (-not $pythonExe) {
    throw "Python 3.11+ is required. Please install it from https://www.python.org/downloads/ and re-run setup.bat."
}
Write-Host "Using Python: $pythonExe" -ForegroundColor Green

# 2. Verify or Provision Node.js 18+
Write-Host "[2/5] Checking Node.js 18+..." -ForegroundColor Yellow
$nodeExe = Find-Node18
if (-not $nodeExe) {
    Write-Host "Node.js 18+ not detected." -ForegroundColor DarkYellow
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "Attempting installation via winget (OpenJS.NodeJS.LTS)..." -ForegroundColor Cyan
        winget install -e --id OpenJS.NodeJS.LTS --accept-package-agreements --accept-source-agreements
        $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
        $nodeExe = Find-Node18
    }
    if (-not $nodeExe) {
        Write-Host "Downloading Node.js v20.18.0 portable ZIP (SHA-256 verified)..." -ForegroundColor Cyan
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $nodeZip = Join-Path $env:TEMP "node-v20.18.0-win-x64.zip"
        Invoke-WebRequest -Uri "https://nodejs.org/dist/v20.18.0/node-v20.18.0-win-x64.zip" -OutFile $nodeZip
        $sums = (Invoke-RestMethod -Uri "https://nodejs.org/dist/v20.18.0/SHASUMS256.txt") -split "`n"
        $expectedHash = ($sums | Where-Object { $_ -match "node-v20\.18\.0-win-x64\.zip" } | Select-Object -First 1).Split(" ", [System.StringSplitOptions]::RemoveEmptyEntries)[0].Trim().ToLower()
        $actualHash = (Get-FileHash $nodeZip -Algorithm SHA256).Hash.ToLower()
        if (-not $expectedHash -or $actualHash -ne $expectedHash) {
            Remove-Item $nodeZip -Force -ErrorAction SilentlyContinue
            throw "Node.js SHA-256 verification failed! Please install Node.js 18+ manually from https://nodejs.org/."
        }
        $nodeInstallRoot = Join-Path $env:LOCALAPPDATA "Programs"
        New-Item -ItemType Directory -Path $nodeInstallRoot -Force | Out-Null
        Expand-Archive -Path $nodeZip -DestinationPath $nodeInstallRoot -Force
        Remove-Item $nodeZip -Force -ErrorAction SilentlyContinue
        $nodeDir = Join-Path $nodeInstallRoot "node-v20.18.0-win-x64"
        $env:Path = "$nodeDir;$env:Path"
        $nodeExe = Find-Node18
    }
}
if (-not $nodeExe) {
    throw "Node.js 18+ is required to build the desktop frontend. Please install it from https://nodejs.org/ and re-run setup.bat."
}
Write-Host "Using Node.js: $nodeExe" -ForegroundColor Green

# 3. Create isolated virtual environment (.venv)
Write-Host "[3/5] Provisioning isolated Python environment (.venv)..." -ForegroundColor Yellow
$venvDir = Join-Path $RepoRoot ".venv"
$venvPy = Join-Path $venvDir "Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
    & $pythonExe -m venv $venvDir
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPy)) {
        throw "Failed to create Python virtual environment at $venvDir."
    }
}

# 4. Upgrade pip & install Python dependencies strictly inside .venv
Write-Host "[4/5] Installing Python dependencies into .venv..." -ForegroundColor Yellow
& $venvPy -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Failed to upgrade pip inside .venv." }
& $venvPy -m pip install -r (Join-Path $RepoRoot "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Failed to install requirements.txt into .venv." }

# 5. Install Node packages, build dist/, and configure Desktop shortcut
Write-Host "[5/5] Installing Node dependencies, building dist/, and creating Desktop shortcut..." -ForegroundColor Yellow
& npm install
if ($LASTEXITCODE -ne 0) { throw "npm install failed." }
& npm run build
if ($LASTEXITCODE -ne 0) { throw "npm run build failed." }

& (Join-Path $RepoRoot "install_desktop.ps1")
if ($LASTEXITCODE -ne 0) { throw "install_desktop.ps1 failed." }

Write-Host ""
Write-Host "===============================================================================" -ForegroundColor Green
Write-Host "  Setup complete! Double-click 'NEXO' on your Desktop to launch the app." -ForegroundColor Green
Write-Host "===============================================================================" -ForegroundColor Green
