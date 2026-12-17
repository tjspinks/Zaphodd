"""Hardware-free tests. Run with python3 -m unittest -v."""
import itertools
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import zaphodd as kvm

PROFILE = Path(__file__).with_name("zaphodd.example.ini")
DISPLAYS = """Display 1
   I2C bus: /dev/i2c-18
   Serial number: PANEL-R
Display 2
   I2C bus: /dev/i2c-2
   Serial number: PANEL-L
"""


class KVMTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = Path(temp.name) / "local.ini"
        self.config.write_text(PROFILE.read_text().replace("REPLACE_LEFT", "PANEL-L")
                               .replace("REPLACE_RIGHT", "PANEL-R"))
        self.state = {"2": 17, "18": 15}
        self.writes = []
        self.failures = 0
        for item in (patch.object(kvm, "SCREENS", kvm.load_config(self.config)),
                     patch.object(kvm, "ddc", self.ddc), patch.object(kvm, "log"),
                     patch.object(kvm, "show"), patch.object(kvm.time, "sleep")):
            item.start()
            self.addCleanup(item.stop)

    def ddc(self, *args):
        if args == ("detect",):
            return DISPLAYS
        bus = args[1]
        if args[2] == "getvcp":
            if self.failures and self.writes and bus == "2":
                self.failures -= 1
                raise RuntimeError("DDC NULL Message")
            return f"VCP code 0x60 (sl=0x{self.state[bus]:02x})"
        self.assertEqual(args[2:5], ("--noverify", "setvcp", "60"))
        self.assertNotEqual(self.state[bus], int(args[5], 16))
        self.writes.append(bus)
        self.state[bus] = int(args[5], 16)

    def test_all_layouts(self):
        for left, right in itertools.product([15, 17], repeat=2):
            modes = dict(mac=(17, 15), dell=(15, 17), left=(15, 15), right=(17, 17),
                         status=(left, right), swap=(32-left, 32-right))
            for mode, expected in modes.items():
                with self.subTest(left=left, right=right, mode=mode):
                    self.state = {"2": left, "18": right}
                    self.assertEqual(kvm.switch(mode), 0)
                    self.assertEqual(tuple(self.state.values()), expected)

    def run_manual(self, mode):
        with (patch.object(sys, "argv", ["zaphodd", mode]),
              patch.object(kvm, "CONFIG", self.config),
              patch.object(kvm.os, "geteuid", return_value=0),
              patch.object(kvm, "watch") as watch,
              patch.object(kvm, "devices") as devices,
              patch.object(kvm.subprocess, "run") as subprocess_run,
              patch.object(kvm, "locked_switch", wraps=kvm.switch) as command):
            try:
                return kvm.main()
            finally:
                command.assert_called_once_with(mode)
                watch.assert_not_called()
                devices.assert_not_called()
                subprocess_run.assert_not_called()

    def test_manual_cli_without_receiver_or_service(self):
        for mode, expected in {
            "status": (17, 15), "mac": (17, 15), "dell": (15, 17),
            "left": (15, 15), "right": (17, 17), "swap": (15, 17),
        }.items():
            with self.subTest(mode=mode):
                self.state = {"2": 17, "18": 15}
                self.writes.clear()
                self.assertEqual(self.run_manual(mode), 0)
                self.assertEqual(tuple(self.state.values()), expected)
                if mode == "status":
                    self.assertEqual(self.writes, [])

    def test_manual_cli_missing_display_sends_no_writes(self):
        with patch.object(kvm, "ddc", return_value=DISPLAYS.split("Display 2")[0]) as ddc:
            with self.assertRaisesRegex(RuntimeError, "Could not identify both"):
                self.run_manual("dell")
        ddc.assert_called_once_with("detect")
        self.assertEqual(self.writes, [])

    def test_split_guard(self):
        self.state["2"] = 15
        kvm.switch("mac", automatic=True)
        self.assertFalse(self.writes)

    def test_failed_read_before_write(self):
        with patch.object(kvm, "read", side_effect=RuntimeError("DDC NULL Message")):
            with self.assertRaisesRegex(RuntimeError, "No writes"):
                kvm.switch("dell")
        self.assertFalse(self.writes)

    def test_transient_nulls(self):
        self.failures = 4
        self.assertEqual(kvm.switch("dell"), 0)
        self.assertEqual(self.writes, ["2", "18"])

    def test_bad_serial(self):
        with self.assertRaises(ValueError):
            kvm.load_config(PROFILE)
        with patch.object(kvm, "ddc", return_value=DISPLAYS.replace("PANEL-R", "OTHER")):
            with self.assertRaises(RuntimeError):
                kvm.switch("dell")

    def test_receiver_transitions(self):
        for sequence, expected in [
            ("00001111e0000111", ["dell", "mac", "dell"]),
            ("11110011", []), ("11100000000000000", []),
            ("1110000e000", ["mac"]), ("000e0000", []),
            ("1110000000000000000e", []),
        ]:
            detector = kvm.Detector()
            actions = [detector.update(v == "1", v == "e", t) for t, v in enumerate(sequence)]
            self.assertEqual(list(filter(None, actions)), expected)

    def test_hid_reports(self):
        q, a = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        e, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
        with q, a, e, b:
            a.settimeout(1)
            a.send(bytes([1, 0, 12]) + bytes(29))
            b.send(bytes.fromhex("b6 e2 01 00 ff ff ff ff ff") + bytes(12))
            self.assertEqual(kvm.sample(q.fileno(), e.fileno()), (True, True))
            self.assertEqual(a.recv(64), bytes([0, 1]) + bytes(31))

    def test_preview(self):
        with patch.object(kvm, "locked_switch") as switch:
            kvm.apply("mac", True)
            switch.assert_not_called()

    def test_host_alias_and_two_hdmi_inputs(self):
        with patch.dict(kvm.HOSTS), patch.dict(kvm.SCREENS):
            self.config.write_text("[hosts]\nmac=work\ndell=personal\n" +
                                   self.config.read_text().replace("0x0f", "HDMI-2"))
            self.state = {"2": 17, "18": 18}
            with patch.object(sys, "argv", ["zaphodd", "PERSONAL"]), \
                 patch.object(kvm, "CONFIG", self.config), \
                 patch.object(kvm.os, "geteuid", return_value=0), \
                 patch.object(kvm, "locked_switch", wraps=kvm.switch):
                self.assertEqual(kvm.main(), 0)
            self.assertEqual(self.state, {"2": 18, "18": 17})

    def test_code_names_and_custom_value(self):
        for token, code in [("DP-1", 15), ("DisplayPort-2", 16),
                            ("HDMI-1", 17), ("0x1b", 27), ("27", 27)]:
            self.assertEqual(kvm.input_code(token), code)

    def test_invalid_mappings(self):
        original = self.config.read_text()
        for value in ("0", "256", "-1", "HDMI-1", "bogus"):
            self.config.write_text(original.replace("0x0f", value))
            with self.assertRaises(ValueError):
                kvm.load_config(self.config)
        for aliases in ("mac=swap", "mac=dell", "mac=Work\ndell=work"):
            self.config.write_text("[hosts]\n" + aliases + "\n" + original)
            with self.assertRaises(ValueError):
                kvm.load_config(self.config)

    def test_unmapped_input_blocks_both_writes(self):
        self.state["18"] = 27
        self.assertEqual(kvm.switch("status"), 0)
        with self.assertRaisesRegex(RuntimeError, "unmapped"):
            kvm.switch("dell")
        self.assertFalse(self.writes)
