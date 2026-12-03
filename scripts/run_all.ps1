$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")
try {
    python -m boardpilot doctor
    python -m boardpilot run cases/01_led_series/spec.json --evidence evidence/01_led_series
    python -m boardpilot run cases/02_555_astable/spec.json --evidence evidence/02_555_astable
    python -m boardpilot run cases/03_voltage_divider/spec.json --evidence evidence/03_voltage_divider
    python -m boardpilot run cases/04_type_c_555/spec.json --evidence evidence/04_type_c_555
    python -m unittest discover -s tests -v
    python scripts/benchmark.py
    python scripts/build_report.py
    Write-Host "[BoardPilot] 全部案例完成"
} finally {
    Pop-Location
}
