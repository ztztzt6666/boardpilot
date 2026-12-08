"""Router log parsing: wire length must survive the free-text job log."""

from __future__ import annotations

import unittest

from boardpilot.pipeline import _attach_route_length


class RouteLengthTests(unittest.TestCase):
    def test_reads_length_from_tail(self) -> None:
        step = {
            "route": {
                "log": {"tail": "net round 0 open - segs 255 vias 16 len 14684 violations 0 open -"}
            }
        }
        _attach_route_length(step)
        self.assertEqual(step["route"]["length"], 14684)

    def test_ignores_log_without_length(self) -> None:
        step = {"route": {"log": {"tail": "布线完成"}}, "routeRetry": {"log": {"tail": "len 99"}}}
        _attach_route_length(step)
        self.assertNotIn("length", step["route"])
        self.assertEqual(step["routeRetry"]["length"], 99)


if __name__ == "__main__":
    unittest.main()
