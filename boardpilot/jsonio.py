"""Robust JSON object extraction for CLI/model output."""

from __future__ import annotations

import json
import re
from typing import Any


def extract_json_object(text: str) -> dict[str, Any] | None:
    """Return the largest decoded JSON object in a mixed log/response string.

    The CLI or model may print a log line containing braces before the real
    JSON response. Scanning every ``{`` and keeping the widest successful
    object avoids parsing an incomplete log fragment as the payload.
    """

    decoder = json.JSONDecoder()
    best: dict[str, Any] | None = None
    best_span = -1

    for match in re.finditer(r"\{", text):
        try:
            value, end = decoder.raw_decode(text[match.start() :])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and end > best_span:
            best = value
            best_span = end

    return best
