# NEXO — Enterprise Demand & Supply Chain Planning
[![Release](https://img.shields.io/badge/Release-v0.1.24-2196F3?style=flat-square)]() [![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue?style=flat-square)](LICENSE) [![Platform](https://img.shields.io/badge/Platform-Windows%20Desktop-0078D6?style=flat-square&logo=windows)]() [![Backend](https://img.shields.io/badge/Backend-FastAPI%20%2B%20DuckDB-009688?style=flat-square&logo=python)]() [![Frontend](https://img.shields.io/badge/Frontend-React%20%2B%20WebView2-2196F3?style=flat-square&logo=react)]() [![ERP](https://img.shields.io/badge/ERP-SQL%20Server%20ODBC-CC2927?style=flat-square)]()

**NEXO** is a native Windows desktop enterprise planning platform engineered for statistical demand forecasting, dynamic inventory replenishment, and multi-source ERP data integration.

<p align="center">
  <img src="docs/images/nexo-workspace.png" alt="NEXO Enterprise Demand & Supply Chain Planning" width="100%" />
</p>

---

## Core Capabilities
- **Full-DB DuckDB Analytics Engine:** High-speed backend analytics evaluating 100% of SKUs directly in DuckDB (tested at 200K+ rows across multi-branch topologies) for Planned POs, Multi-Echelon DRP rebalancing, MRP explosion, and ABC-XYZ matrices—with multi-branch isolation, automated data-quality checks, and dormant-SKU protection.
- **Statistical Demand Forecasting:** Automated model selection (Seasonal Holt-Winters, Croston SBA Intermittent, Linear OLS, Moving Average) with inline planner overrides and 95% confidence intervals.
- **Dynamic Inventory Replenishment:** Real-time Safety Stock, Reorder Point (ROP), MOQ & batch rounding, Periodic JIT vs. Min/Max policies, and ABC/XYZ portfolio classification.
- **Enterprise Pure-Python Excel Engine:** Full-dataset, filter-synced Excel (`.xlsx`) exports with native RTL/LTR layout, dark navy styling, AutoFilter, and frozen panes.
- **Unified Data Hub & Enterprise Security:** Direct Microsoft SQL Server ERP sync via ODBC, Excel/CSV ingestion with downloadable templates, local DuckDB/SQLite import with live schema previews, direct Google Sheets links, and REST API connectors—backed by Windows DPAPI credential encryption, saved project sources, and an automated Audit Log.
- **Native Bilingual Desktop Runtime:** Dedicated Windows desktop application (Arabic RTL & English LTR) powered by Edge WebView2, FastAPI, isolated `.venv` Python runtime, and persistent DuckDB storage with native Save As dialogs.
- **Over-The-Air (OTA) Auto-Updater:** Built-in GitHub updater with one-click pull, rebuild, and restart while preserving local workspace databases.
- **Current Release Version:** v0.1.24

---

## Quick Installation

### Option 1: Git Clone + One-Click Setup (Recommended — Enables 1-Click OTA Auto-Updater)
Open **PowerShell** or **Command Prompt** and clone the repository, then run `setup.bat` to create the isolated `.venv`, install Python & Node dependencies, build `dist/`, and create the Desktop shortcut:
```powershell
git clone https://github.com/Ramisharafaldin/NEXO-Enterprise-Desktop-App.git
cd NEXO-Enterprise-Desktop-App
.\setup.bat
```

### Option 2: Download ZIP (Offline / Without Git)
Open **PowerShell** and run the command below to download, extract, and provision NEXO into `%USERPROFILE%\NEXO`:
```powershell
$dest = "$env:USERPROFILE\NEXO"; New-Item -ItemType Directory -Force -Path $dest | Out-Null; Invoke-WebRequest -Uri "https://github.com/Ramisharafaldin/NEXO-Enterprise-Desktop-App/archive/refs/heads/main.zip" -OutFile "$dest\nexo.zip"; Expand-Archive -Path "$dest\nexo.zip" -DestinationPath $dest -Force; Copy-Item "$dest\NEXO-Enterprise-Desktop-App-main\*" -Destination $dest -Recurse -Force; Remove-Item "$dest\NEXO-Enterprise-Desktop-App-main","$dest\nexo.zip" -Recurse -Force; Set-Location $dest; .\setup.bat
```
> **Note:** ZIP installations work cleanly offline, but future updates must be applied by re-downloading the latest archive (1-click in-app OTA updates require a Git clone installation).

---

## Updating NEXO
- **In-App One-Click Update (Git Installs):** Whenever new commits are pushed to GitHub, NEXO displays a notification banner at the top of the workspace. Click **Update & Restart Now** to pull changes, recompile the UI, and relaunch automatically without touching local data (`backend/nexo_workspace.duckdb`).
- **Manual Terminal Update:**
```powershell
git pull
npm run build
```

---

## System Requirements
- **OS:** Windows 10 / Windows 11 (64-bit) with Microsoft Edge WebView2 Runtime
- **Runtime:** Python 3.11+ & Node.js 18+ *(automatically provisioned by `setup.ps1` if missing)*

---

## Author & Contact
- **Developer:** Rami Sharafaldin
- **Email:** [r.sharafaldin@gmail.com](mailto:r.sharafaldin@gmail.com)

## License
Licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)** — see [LICENSE](LICENSE) for full terms.
