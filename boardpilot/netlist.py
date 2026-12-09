"""Protel netlist parsing and spec membership comparison."""

from __future__ import annotations

import re

_PIN_LINE = re.compile(r"^([A-Za-z0-9_]+)-([^\s]+)\s+")


def parse_protel(text: str) -> dict[str, set[str]]:
    """Return ``net name -> {ref.pinNumber}`` from a Protel 2.0 netlist."""
    lines = text.splitlines()
    nets: dict[str, set[str]] = {}
    index = 0
    while index < len(lines):
        if lines[index].strip() != "(":
            index += 1
            continue
        cursor = index + 1
        while cursor < len(lines) and not lines[cursor].strip():
            cursor += 1
        if cursor >= len(lines):
            break
        name = lines[cursor].strip()
        pins: set[str] = set()
        cursor += 1
        while cursor < len(lines) and lines[cursor].strip() != ")":
            match = _PIN_LINE.match(lines[cursor].strip())
            if match:
                pins.add(f"{match.group(1)}.{match.group(2)}")
            cursor += 1
        if name and pins:
            nets[name] = pins
        index = cursor + 1
    return nets


def parse_designator_list(text: str) -> list[str]:
    """Return component designators in file order, including duplicates.

    Each component block starts with ``[`` and its first field is
    ``DESIGNATOR``.  A component also repeats ``Designator`` later as a
    property, so only the block-level field is counted.
    """
    lines = text.splitlines()
    designators: list[str] = []
    for index, line in enumerate(lines):
        if line.strip() != "[":
            continue
        cursor = index + 1
        while cursor < len(lines) and not lines[cursor].strip():
            cursor += 1
        if cursor >= len(lines) or lines[cursor].strip().upper() != "DESIGNATOR":
            continue
        cursor += 1
        while cursor < len(lines) and not lines[cursor].strip():
            cursor += 1
        if cursor < len(lines):
            value = lines[cursor].strip()
            if value and value != "*":
                designators.append(value)
    return designators


def parse_designators(text: str) -> set[str]:
    """Return component designators from a Protel 2.0 netlist.

    Only the component blocks carry a ``DESIGNATOR`` field; net blocks start
    with the net name and then list ``REF-PIN`` lines, so this is unambiguous.
    """
    return set(parse_designator_list(text))


def pin_alias(pins: dict[str, list[dict]]) -> dict[str, str]:
    """Map both pin names and pin numbers to canonical ``ref.pinNumber``."""
    alias: dict[str, str] = {}
    for ref, items in pins.items():
        for item in items:
            number = str(item.get("pinNumber", ""))
            name = str(item.get("pinName", ""))
            if not number:
                continue
            canonical = f"{ref}.{number}"
            alias[canonical] = canonical
            if name:
                alias[f"{ref}.{name}"] = canonical
    return alias
