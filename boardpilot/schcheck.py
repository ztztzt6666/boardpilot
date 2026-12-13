"""Whether the schematic label placement is physically sane, checked offline.

The router in ``labels`` mode drops a net label exactly on each pin. Two labels
sitting on top of each other are not a cosmetic problem: the EDA backend merges
them into one net, so the label add fails mid-run with ``网络名冲突`` after the
project has already been built. This module answers that question *before* the
run touches the EDA, using only pin geometry plus the spec.

Clearance is tiered because the two anchor kinds are different sizes: a net
label carries text that spills ~30 units sideways, a no-connect cross does not.
"""

from __future__ import annotations

import math
from typing import Any, Iterable

#: label ~ label, label ~ no-connect cross, no-connect ~ no-connect
CLEARANCE = {"label": 45.0, "no_connect": 25.0}

NO_CONNECT_NODE = "NC"


def _kind(node: str) -> str:
    return "no_connect" if node == NO_CONNECT_NODE else "label"


def _threshold(left: str, right: str) -> float:
    kinds = {_kind(left), _kind(right)}
    if kinds == {"label"}:
        return CLEARANCE["label"]
    if kinds == {"no_connect"}:
        return CLEARANCE["no_connect"]
    # text next to a cross: the text still needs room, the cross does not
    return max(CLEARANCE["no_connect"], 25.0)


def label_stub_end(pin: dict[str, Any], length: float) -> tuple[float, float]:
    """Point ``length`` away from a pin, along the side its label grows from."""

    side = pin.get("side") or "right"
    x, y = float(pin["x"]), float(pin["y"])
    if side == "left":
        return x - length, y
    if side == "top":
        return x, y + length
    if side == "bottom":
        return x, y - length
    return x + length, y


def resolve_pin(pins: dict[str, list[dict[str, Any]]], ref: str, key: str) -> dict[str, Any] | None:
    """Find a geometry pin by pin number or pin name, mirroring ``Router._pin``."""
    for pin in pins.get(ref, []):
        if str(pin.get("pinNumber")) == str(key) or str(pin.get("pinName")) == str(key):
            return pin
    return None


def anchors(
    nets: Iterable[Any],
    pins: dict[str, list[dict[str, Any]]],
    no_connect: Iterable[str] = (),
    exclude: Iterable[str] = (),
    stub: float = 0.0,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Absolute label anchors the router would create, plus unresolved pin refs."""

    excluded = {str(ref).strip() for ref in exclude}
    out: list[dict[str, Any]] = []
    unresolved: list[str] = []

    def add(node: str, ref: str, key: str, offset: float = 0.0) -> None:
        pin = resolve_pin(pins, ref, key)
        if pin is None:
            unresolved.append(f"{ref}.{key}")
            return
        x, y = label_stub_end(pin, offset) if offset else (float(pin["x"]), float(pin["y"]))
        out.append({"node": node, "ref": ref, "key": f"{ref}.{key}", "x": x, "y": y})

    for net in nets:
        for pin_ref in net.pins:
            ref, key = str(pin_ref).split(".", 1)
            add(net.name, ref, key, stub)
    for pin_ref in no_connect:
        ref, key = str(pin_ref).split(".", 1)
        if str(ref) in excluded:
            continue
        add(NO_CONNECT_NODE, ref, key, 0.0)
    return out, unresolved


def label_collisions(
    nets: Iterable[Any],
    pins: dict[str, list[dict[str, Any]]],
    no_connect: Iterable[str] = (),
    exclude: Iterable[str] = (),
    stub: float = 0.0,
) -> list[dict[str, Any]]:
    """Return cross-net anchors that are too close for both to be labelled."""

    items, unresolved = anchors(nets, pins, no_connect, exclude, stub)
    collisions: list[dict[str, Any]] = []
    for index, left in enumerate(items):
        for right in items[index + 1 :]:
            if left["ref"] == right["ref"]:
                continue
            if left["node"] == right["node"]:
                continue
            distance = math.dist((left["x"], left["y"]), (right["x"], right["y"]))
            limit = _threshold(left["node"], right["node"])
            if distance < limit:
                collisions.append(
                    {
                        "a": left["key"],
                        "a_net": left["node"],
                        "b": right["key"],
                        "b_net": right["node"],
                        "distance": round(distance, 2),
                        "limit": limit,
                    }
                )
    collisions.sort(key=lambda item: item["distance"])
    for pin_ref in unresolved:
        collisions.append(
            {
                "a": pin_ref,
                "a_net": "?",
                "b": pin_ref,
                "b_net": "?",
                "distance": 0.0,
                "limit": 0.0,
                "error": "pin not found in geometry",
            }
        )
    return collisions


def describe(collisions: list[dict[str, Any]], limit: int = 6) -> str:
    """One-line summary suitable for an exception message."""

    parts = []
    for item in collisions[:limit]:
        parts.append(
            f"{item['a']}({item['a_net']}) ~ {item['b']}({item['b_net']}) "
            f"@{item['distance']} < {item['limit']:g}"
        )
    extra = "" if len(collisions) <= limit else f" ... 共 {len(collisions)} 处"
    return "; ".join(parts) + extra
