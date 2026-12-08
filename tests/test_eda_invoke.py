"""The CLI wrapper must serialize invoke arguments as JSON."""

from __future__ import annotations

import json
import unittest

from boardpilot.eda import LcedaCLI


class _RecordingCLI(LcedaCLI):
    def __init__(self) -> None:
        self.executable = "fake-cli"
        self.timeout = 120.0
        self.argv: tuple[str, ...] = ()
        self.timeout_used: float | None = None

    def _run(self, *args: str, timeout: float | None = None):
        self.argv = args
        self.timeout_used = timeout
        return {"ok": True, "value": list(args)}


class EDACLIInvokeTests(unittest.TestCase):
    def test_invoke_passes_json_encoded_args(self) -> None:
        cli = _RecordingCLI()
        cli.invoke("session-1", "return 1", {"width": 1000, "name": "板"})

        self.assertIn("--args", cli.argv)
        payload = json.loads(cli.argv[cli.argv.index("--args") + 1])
        self.assertEqual(payload, {"width": 1000, "name": "板"})

    def test_invoke_without_args_omits_flag(self) -> None:
        cli = _RecordingCLI()
        cli.invoke("session-1", "return 1")

        self.assertNotIn("--args", cli.argv)

    def test_invoke_scales_process_timeout_with_request(self) -> None:
        cli = _RecordingCLI()
        cli.invoke("session-1", "return 1", {}, timeout_ms=900_000)

        self.assertGreaterEqual(cli.timeout_used or 0, 930)


if __name__ == "__main__":
    unittest.main()
