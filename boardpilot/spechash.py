"""Cross-platform spec hashing.

Spec JSON is authored/checked in as LF, but Windows Git checkouts may restore
CRLF.  Normalizing line endings before hashing keeps the audit hash stable
between Linux CI and a local Windows working tree.
"""

from __future__ import annotations

import hashlib
from pathlib import Path


def normalized_spec_hash(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(data).hexdigest()
