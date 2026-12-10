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


_PNP_DESIGNATOR_ALIASES = ("designator", "refdes", "ref des", "refdes.", "reference", "ref", "位号")
_PNP_X_ALIASES = ("mid x", "midx", "center x", "centre x", "posx", "pos x", "locationx", "x")
_PNP_Y_ALIASES = ("mid y", "midy", "center y", "centre y", "posy", "pos y", "locationy", "y")


def _pnp_column(header: list[str], aliases: tuple[str, ...]) -> str | None:
    lowered = {col.strip().lower(): col for col in header}
    for alias in aliases:
        if alias in lowered:
            return lowered[alias]
    return None


def _pnp_mm(value: str) -> float:
    # Fabs export ``12.5mm``, ``12.5 mm``, ``12,5`` and plain numbers.
    text = value.strip().strip('"').lower().replace("mm", "").replace(" ", "")
    return float(text.replace(",", "."))


def inspect_pnp(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    encoding = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    text = raw.decode(encoding, errors="replace")
    header: list[str] | None = None
    des_col = x_col = y_col = None
    rows: list[dict[str, str]] = []
    unparsed = 0
    for line in text.splitlines():
        cols = [col.strip().strip('"') for col in line.split("\t")]
        if header is None:
            des_col = _pnp_column(cols, _PNP_DESIGNATOR_ALIASES)
            if des_col:
                header = cols
                x_col = _pnp_column(cols, _PNP_X_ALIASES)
                y_col = _pnp_column(cols, _PNP_Y_ALIASES)
            continue
        if not cols or not cols[0]:
            continue
        rows.append(dict(zip(header, cols)))
    designators = [row.get(des_col, "") for row in rows if row.get(des_col)] if des_col else []
    positions = []
    for row in rows:
        try:
            positions.append(
                {
                    "designator": row.get(des_col, "") if des_col else "",
                    "x_mm": _pnp_mm(row.get(x_col, "")) if x_col else 0.0,
                    "y_mm": _pnp_mm(row.get(y_col, "")) if y_col else 0.0,
                }
            )
        except ValueError:
            unparsed += 1
            continue
    return {
        "encoding": "utf-16le" if encoding == "utf-16" else "utf-8",
        "rows": len(rows),
        "designators": designators,
        "positions": positions,
        "columns": {"designator": des_col, "x": x_col, "y": y_col},
        "unparsed_rows": unparsed,
        "ok": bool(designators) and bool(x_col) and bool(y_col),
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
