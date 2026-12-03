"""Manufacturing artifact inspection (Gerber and Pick&Place)."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any

LAYER_PATTERNS = {
    "top_copper": (".gtl",),
    "bottom_copper": (".gbl",),
    "top_silkscreen": (".gto",),
    "bottom_silkscreen": (".gbo",),
    "top_solder_mask": (".gts",),
    "bottom_solder_mask": (".gbs",),
    "board_outline": (".gko", ".gm1"),
    "drill": (".drl",),
}


def inspect_gerber(path: Path) -> dict[str, Any]:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
    lower = [name.lower() for name in names]
    found: dict[str, list[str]] = {}
    missing: list[str] = []
    for layer, suffixes in LAYER_PATTERNS.items():
        matched = [
            name for name, low in zip(names, lower) if any(low.endswith(suffix) for suffix in suffixes)
        ]
        found[layer] = matched
        if not matched:
            missing.append(layer)
    return {
        "file_count": len(names),
        "files": names,
        "layers": found,
        "missing": missing,
        "ok": not missing,
    }


def inspect_pnp(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    encoding = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    text = raw.decode(encoding, errors="replace")
    header: list[str] | None = None
    rows: list[dict[str, str]] = []
    for line in text.splitlines():
        cols = [col.strip().strip('"') for col in line.split("\t")]
        if header is None:
            if "Designator" in cols:
                header = cols
            continue
        if not cols or not cols[0]:
            continue
        rows.append(dict(zip(header, cols)))
    designators = [row.get("Designator", "") for row in rows if row.get("Designator")]
    positions = []
    for row in rows:
        try:
            positions.append(
                {
                    "designator": row.get("Designator", ""),
                    "x_mm": float(row.get("Mid X", "").replace("mm", "")),
                    "y_mm": float(row.get("Mid Y", "").replace("mm", "")),
                }
            )
        except ValueError:
            continue
    return {
        "encoding": "utf-16le" if encoding == "utf-16" else "utf-8",
        "rows": len(rows),
        "designators": designators,
        "positions": positions,
        "ok": bool(designators),
    }


def pnp_within_board(
    info: dict[str, Any], width_mil: float, height_mil: float, margin_mm: float = 1.0
) -> bool:
    width_mm = width_mil * 0.0254
    height_mm = height_mil * 0.0254
    positions = info.get("positions") or []
    if not positions:
        return False
    return all(
        -margin_mm <= item["x_mm"] <= width_mm + margin_mm
        and -margin_mm <= item["y_mm"] <= height_mm + margin_mm
        for item in positions
    )
