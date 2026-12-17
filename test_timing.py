"""Exercise event timing and the single-writer handoff without a real desk."""
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

import zaphodd as z
from test_backend import FakeDisplay


class TimingTests(unittest.TestCase):
    def test_timing_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "local.ini"
            p.write_text("[left]\n")
            self.assertEqual(z.load_timing(p), z.Timing())
            for bad in ("poll_seconds=0", "miss_count=6", "settle_seconds=nan",
                        "reply_count=1", "miss_count=2.1", "bogus=5"):
                p.write_text("[timing]\n" + bad)
                with self.assertRaises(ValueError):
                    z.load_timing(p)
            p.write_text("[timing]\nreply_count=3\nmiss_count=2")
            with patch.object(z, "TIMING", z.load_timing(p)), patch.object(z, "log"):
                d = z.Detector()
                actual = [d.update(v == "1", v == "e", t)
                          for t, v in enumerate("00111e0")]
                self.assertEqual(actual, [None, None, None, None, "dell", None, "mac"])

    def test_rapid_flips_during_verification(self):
        desk = FakeDisplay()
        busy, release = Event(), Event()
        now = [0]
        calls = []
        failures = []

        def settle(seconds):
            if not busy.is_set():
                busy.set()
                if not release.wait(3):
                    failures.append("writer stalled")
            now[0] += seconds

        def action(target, preview):
            calls.append(target)
            try:
                z.switch(target, automatic=True, backend=desk)
            except Exception as exc:
                failures.append(str(exc))

        with patch.object(z, "SCREENS", {"left": ("L", 17, 15), "right": ("R", 15, 17)}), \
             patch.object(z, "show"), patch.object(z.time, "sleep", settle), \
             patch.object(z.time, "monotonic", lambda: now[0]):
            with z.LatestSelection(action) as writer:
                writer.submit("dell", False)
                try:
                    self.assertTrue(busy.wait(3))
                    for target in ("mac", "dell", "mac", "mac"):
                        writer.submit(target, False)
                finally:
                    release.set()
        self.assertFalse(failures)
        self.assertEqual(calls, ["dell", "mac"])
        self.assertEqual(desk.values, {"A": 17, "B": 15})
        self.assertEqual(len(desk.writes), 4)
        self.assertEqual(now[0], 8)

    def test_preview_never_starts_writer(self):
        from contextlib import nullcontext
        with patch.object(z, "LatestSelection") as writer, patch.object(z, "log"), \
             patch.object(z.time, "sleep"), patch.object(z, "locked_switch") as switch:
            z.watch_sessions(True, lambda: nullcontext(iter(["mac", "dell"]).__next__))
            writer.assert_not_called()
            switch.assert_not_called()

    def test_one_monitor_drops_after_write(self):
        desk = FakeDisplay()
        desk.failures = 0
        original = desk.read

        def read(device):
            if desk.writes and device == "B":
                raise RuntimeError("unreachable")
            return original(device)

        desk.read = read
        with patch.object(z, "SCREENS", {"left": ("L", 17, 15), "right": ("R", 15, 17)}), \
             patch.object(z.time, "sleep"), patch.object(z, "show"), patch("sys.stderr") as err:
            self.assertEqual(z.switch("dell", backend=desk), 1)
            self.assertIn("right display B", str(err.write.call_args_list))
            self.assertEqual(desk.writes, [("A", 15), ("B", 17)])
