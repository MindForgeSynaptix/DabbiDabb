# Instalace programu DabbiDabb do této složky. Spuštění: dvojklik na Instalovat.cmd, nebo
#   powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 [-Yes] [-NoClaude] [-NoModel]
# -Yes      na nic se neptá a použije výchozí odpovědi; modely nestáhne, ty se vždy potvrzují ručně
# -NoClaude nezapojí program do Claude Code
# -NoModel  nenabídne stažení enginu a modelů
param([switch]$Yes, [switch]$NoClaude, [switch]$NoModel)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONUTF8 = "1"

function Write-Step($text) { Write-Host "`n== $text ==" -ForegroundColor Cyan }
function Test-Program($name) { [bool](Get-Command $name -ErrorAction SilentlyContinue) }
function Confirm-Step($question) {
    if ($Yes) { return $true }
    return (Read-Host "$question [A/n]") -notmatch '^\s*n'
}
function Update-Path {
    $env:Path = @([Environment]::GetEnvironmentVariable("Path", "Machine"),
        [Environment]::GetEnvironmentVariable("Path", "User"), "$env:USERPROFILE\.local\bin", $env:Path) -join ";"
}
function Install-Program($command, $id, $name) {
    if (Test-Program $command) { Write-Host "$name je připravené."; return }
    if (-not (Test-Program "winget")) { throw "Chybí $name a není tu ani winget. Nainstalujte $name ručně a spusťte instalaci znovu." }
    winget install --id $id -e --accept-source-agreements --accept-package-agreements
    Update-Path
    if (-not (Test-Program $command)) { throw "$name se nenašlo ani po instalaci. Otevřete nové okno a spusťte instalaci znovu." }
}
function Invoke-Uv {
    & uv @args
    if ($LASTEXITCODE -ne 0) { throw "Příkaz uv $($args -join ' ') skončil chybou $LASTEXITCODE." }
}

try {
    Set-Location -LiteralPath $root

    Write-Step "Potřebné programy"
    Install-Program "uv" "astral-sh.uv" "uv"
    Install-Program "ffmpeg" "Gyan.FFmpeg" "ffmpeg"

    Write-Step "Knihovny"
    Invoke-Uv sync --no-dev

    Write-Step "Nastavení"
    if (Test-Path "config.toml") {
        Write-Host "config.toml už existuje, nechávám ho beze změny."
    } else {
        Copy-Item "config.example.toml" "config.toml"
        Write-Host "Vytvořeno config.toml."
    }
    if (-not (Test-Program "nvidia-smi")) {
        Write-Host "Grafika NVIDIA nenalezena. Rozbor nahrávky a plán intonace fungují, čtení a dabing ji potřebují." -ForegroundColor Yellow
    }

    if (-not $NoModel -and -not $Yes) {
        Write-Step "Engine a modely"
        Write-Host "Program teď vypíše velikost, zdroj a licenci. Stahovat začne, až napíšete ano."
        & uv run --no-sync dabbidabb stahni engine rychly
        if ($LASTEXITCODE -ne 0) {
            Write-Host "Stažení se nedokončilo. Naváže příkazem: uv run --no-dev dabbidabb stahni engine rychly" -ForegroundColor Yellow
        }
    }

    if (-not $NoClaude -and (Test-Program "claude") -and (Confirm-Step "Zapojit program do Claude Code?")) {
        Write-Step "Claude Code"
        # claude píše i běžné zprávy na stderr, to nesmí instalaci zastavit
        $ErrorActionPreference = "Continue"
        claude mcp add dabbidabb --scope user -e PYTHONUTF8=1 -- uv --directory "$root" run --no-dev dabbidabb-mcp
        $ErrorActionPreference = "Stop"
        foreach ($name in "dabbidabb-hlas", "dabbidabb-dabing") {
            $skill = "$env:USERPROFILE\.claude\skills\$name"
            if (Test-Path $skill) { Write-Host "Dovednost $name už je zapojená."; continue }
            New-Item -ItemType Directory -Force (Split-Path -Parent $skill) | Out-Null
            New-Item -ItemType Junction -Path $skill -Target "$root\skills\$name" | Out-Null
            Write-Host "Dovednost $name je zapojená. Projeví se v nové relaci."
        }
    }

    Write-Step "Hotovo"
    Write-Host "Vyzkoušejte ve složce $root`:" -ForegroundColor Green
    Write-Host '  uv run --no-dev dabbidabb plan --druh pohadka --text "Vlk zaklepal. Kdo je tam?"'
    Write-Host "Jak založit první hlas, popisuje docs\07-navod.md."
} catch {
    Write-Host "`nInstalace se nepovedla: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
