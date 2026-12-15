"""Manufacturing artifact inspection (Gerber and Pick&Place)."""

from __future__ import annotations

import math
import re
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


_FS_RE = re.compile(r"%FSLAX(\d)(\d)Y(\d)(\d)\*%")
_MO_RE = re.compile(r"%MO(MM|IN)\*%")
_XY_RE = re.compile(r"X(-?\d+)|Y(-?\d+)")
_IJ_RE = re.compile(r"I(-?\d+)|J(-?\d+)")
_ARC_RE = re.compile(r"G0?([23])")


def _arc_extremes(
    cx: float, cy: float, radius: float, start: float, end: float, ccw: bool
) -> list[tuple[float, float]]:
    """Points where an arc reaches an axis extreme (the bulge a bbox misses).

    A straight-segment reader records only the arc's endpoints, so a rounded
    corner or a semicircular cap looks smaller than it is drawn.  Walking the
    four axis directions and keeping the ones the arc actually sweeps gives the
    exact extremes without sampling.
    """

    if radius <= 0:
        return []
    two_pi = 2 * math.pi
    if ccw:
        sweep = (end - start) % two_pi
    else:
        sweep = -((start - end) % two_pi)
    if abs(sweep) < 1e-12:
        sweep = two_pi if ccw else -two_pi
    points = []
    for quarter in range(4):
        angle = quarter * math.pi / 2
        offset = (angle - start) % two_pi if ccw else (start - angle) % two_pi
        if offset <= abs(sweep) + 1e-9:
            points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return points


def gerber_extents(text: str) -> dict[str, Any]:
    """Bounding box of what a Gerber file actually draws.

    Only the outline layer is read.  Straight segments, flashes and ``G02`` /
    ``G03`` arcs are all followed: an arc adds the axis extremes it sweeps
    through, so rounded corners and circular cut-outs measure at their real
    size instead of at their endpoints.  The format section (``%FSLAX45Y45*%``)
    decides the decimal count and ``%MOMM*%`` / ``%MOIN*%`` the unit, so the
    same code works for mil and mm exports.
    """

    scale = 1.0
    decimals = 5
    found_fs = False
    xs: list[float] = []
    ys: list[float] = []
    x = y = 0.0
    arcs = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not found_fs:
            match = _FS_RE.search(line)
            if match:
                decimals = int(match.group(2))
                found_fs = True
                continue
        unit = _MO_RE.search(line)
        if unit:
            scale = 25.4 if unit.group(1) == "IN" else 1.0
            continue
        if line.startswith("G04") or line.startswith("%"):
            continue
        divisor = 10**decimals
        arc = _ARC_RE.search(line)
        target_x, target_y = x, y
        moved = False
        for match in _XY_RE.finditer(line):
            value = int(match.group(1) or match.group(2)) / divisor * scale
            if match.group(1):
                target_x = value
            else:
                target_y = value
            moved = True
        if not moved:
            continue
        if arc:
            offset_x = offset_y = 0.0
            for match in _IJ_RE.finditer(line):
                value = int(match.group(1) or match.group(2)) / divisor * scale
                if match.group(1):
                    offset_x = value
                else:
                    offset_y = value
            center_x, center_y = x + offset_x, y + offset_y
            start_angle = math.atan2(y - center_y, x - center_x)
            end_angle = math.atan2(target_y - center_y, target_x - center_x)
            radius = math.hypot(offset_x, offset_y)
            for point in _arc_extremes(
                center_x, center_y, radius, start_angle, end_angle, arc.group(1) == "3"
            ):
                xs.append(point[0])
                ys.append(point[1])
            arcs += 1
        x, y = target_x, target_y
        xs.append(x)
        ys.append(y)
    if len(xs) < 2 or not found_fs:
        return {"ok": False, "error": "轮廓层没有可解析的坐标", "points": len(xs)}
    return {
        "ok": True,
        "points": len(xs),
        "arcs": arcs,
        "min_x": min(xs),
        "max_x": max(xs),
        "min_y": min(ys),
        "max_y": max(ys),
        "width_mm": max(xs) - min(xs),
        "height_mm": max(ys) - min(ys),
    }


def gerber_outline_size(path: Path) -> dict[str, Any]:
    """Read the board outline layer out of a Gerber zip and measure it."""

    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        outline = [
            name
            for name in names
            if any(name.lower().endswith(suffix) for suffix in LAYER_PATTERNS["board_outline"])
        ]
        if not outline:
            return {"ok": False, "error": "压缩包里没有板框层"}
        text = archive.read(outline[0]).decode("utf-8", errors="replace")
    result = gerber_extents(text)
    result["layer"] = outline[0]
    return result


_COPPER_SUFFIX_RE = re.compile(r"\.(gtl|gbl|g\d+|gp\d+|gl\d+)$")


def gerber_copper_layers(path: Path) -> dict[str, Any]:
    """Count the copper layers a Gerber zip actually contains.

    The declared stackup is an intention; the archive is what gets made.  JLCEDA
    writes ``.gtl``/``.gbl`` for the outer layers and ``.g1``, ``.g2`` … for the
    inner ones, so counting distinct copper suffixes answers "did the four-layer
    stack survive export" without trusting the project file.
    """

    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
    hits: dict[str, str] = {}
    for name in names:
        match = _COPPER_SUFFIX_RE.search(name.lower())
        if match:
            hits.setdefault(match.group(1), name)
    inner = sorted(key for key in hits if key not in ("gtl", "gbl"))
    outer = [key for key in ("gtl", "gbl") if key in hits]
    return {
        "count": len(outer) + len(inner),
        "outer": [hits[key] for key in outer],
        "inner": [hits[key] for key in inner],
        "files": sorted(hits.values()),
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
