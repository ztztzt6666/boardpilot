$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")
try {
    python scripts/validate_specs.py
    python -m boardpilot doctor
    python -m boardpilot run cases/01_led_series/spec.json --evidence evidence/01_led_series
    python -m boardpilot feedback evidence/01_led_series
    python -m boardpilot run cases/02_555_astable/spec.json --evidence evidence/02_555_astable
    python -m boardpilot feedback evidence/02_555_astable
    python -m boardpilot run cases/03_voltage_divider/spec.json --evidence evidence/03_voltage_divider
    python -m boardpilot feedback evidence/03_voltage_divider
    python -m boardpilot run cases/04_type_c_555/spec.json --evidence evidence/04_type_c_555
    python -m boardpilot feedback evidence/04_type_c_555 --lock cases/04_type_c_555/constraints.lock.json
    python -m boardpilot repair `
      --evidence evidence/04_type_c_555 `
      --base cases/04_type_c_555/spec.json `
      --new cases/04_type_c_555/spec.eco.json `
      --lock cases/04_type_c_555/constraints.lock.json `
      --request "根据 feedback 形成候选改版；候选 spec 必须经过第二轮管线复验。" `
      --out evidence/eco
    foreach ($case in @("01_led_series", "02_555_astable", "03_voltage_divider", "04_type_c_555")) {
        python -m boardpilot review "evidence/$case" --matrix evidence/matrix
        python -m boardpilot accept "evidence/$case"
    }
    python -m unittest discover -s tests -v
    python scripts/benchmark.py
    python scripts/build_report.py
    Write-Host "[BoardPilot] 全部案例完成"
} finally {
    Pop-Location
}
