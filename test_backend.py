"""No Linux device files or ddcutil calls in this adapter contract."""
import unittest
from unittest.mock import patch

import zaphodd


class FakeDisplay:
    def __init__(self):
        self.ids = {"left": "A", "right": "B"}
        self.values = {"A": 17, "B": 15}
        self.supported = {"A": {15, 17}, "B": None}
        self.writes = []
        self.failures = 0

    def discover(self):
        return self.ids.copy()

    def inputs(self, device):
        return self.supported[device]

    def read(self, device):
        if self.failures:
            self.failures -= 1
            raise RuntimeError("simulated timeout")
        return self.values[device]

    def select(self, device, value):
        self.writes.append((device, value))
        self.values[device] = value


class BackendTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeDisplay()
        for item in (patch.object(zaphodd, "SCREENS", {"left": ("L", 17, 15), "right": ("R", 15, 17)}),
                     patch.object(zaphodd.time, "sleep"), patch.object(zaphodd, "show"),
                     patch.object(zaphodd, "ddc", side_effect=AssertionError("Linux transport called"))):
            item.start()
            self.addCleanup(item.stop)

    def test_retries_then_selects(self):
        self.fake.failures = 2
        self.assertEqual(zaphodd.switch("dell", backend=self.fake), 0)
        self.assertEqual(self.fake.writes, [("A", 15), ("B", 17)])

    def test_refuse_missing_or_duplicate(self):
        for ids in ({"left": "A"}, {"left": "A", "right": "A"}):
            self.fake.ids = ids
            with self.assertRaises(RuntimeError):
                zaphodd.switch("dell", backend=self.fake)
        self.assertEqual(self.fake.writes, [])

    def test_unsupported_second_target_blocks_first_write(self):
        self.fake.supported["B"] = {15}
        with self.assertRaisesRegex(RuntimeError, "unsupported"):
            zaphodd.switch("dell", backend=self.fake)
        self.assertEqual(self.fake.writes, [])

    def test_automatic_split_hold(self):
        self.fake.values["A"] = 15
        zaphodd.switch("dell", automatic=True, backend=self.fake)
        self.assertEqual(self.fake.writes, [])
