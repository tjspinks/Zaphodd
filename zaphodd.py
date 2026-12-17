#!/usr/bin/python3 -I
"""Zaphodd switches two displays when a Keychron K4 Ultra changes radio modes."""
import argparse
import configparser
import fcntl
import os
import re
import select
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

CONFIG = Path("/etc/zaphodd.ini")
SCREENS = {}
MODES = {
    "mac": ("Mac", "Mac"),
    "dell": ("Dell", "Dell"),
    "left": ("Dell", "Mac"),
    "right": ("Mac", "Dell"),
}
INPUTS = {0x11: "HDMI", 0x0F: "DisplayPort"}
clock = time.monotonic


def load_config(path):
    config = configparser.ConfigParser(interpolation=None)
    with path.open() as stream:
        config.read_file(stream)
    screens = {}
    for side in ("left", "right"):
        entry = config[side]
        serial = entry["serial"].strip()
        mac, dell = int(entry["mac"], 0), int(entry["dell"], 0)
        if not serial or serial.startswith("REPLACE") or len(serial.split()) != 1:
            raise ValueError(f"Set the {side} serial in {path}")
        if {mac, dell} != set(INPUTS):
            raise ValueError("Each display needs HDMI-1 and DisplayPort-1")
        screens[side] = (serial, mac, dell)
    if screens["left"][0] == screens["right"][0]:
        raise ValueError("The two EDID serial numbers must be different")
    return screens


def log(*args):
    print(time.strftime('%H:%M:%S'), *args, flush=True)


def devices():
    """Match vendor interfaces by descriptor, independent of hidraw numbering."""
    found = {}
    for p in Path('/sys/class/hidraw').glob('hidraw*'):
        d = p / 'device'
        if 'HID_ID=0003:00003434:0000D028' not in (d / 'uevent').read_text().upper():
            continue
        desc = (d / 'report_descriptor').read_bytes()
        for key, signature in [('query', '06 60 ff 09 61 a1 01 09 62'),('event', '06 c1 ff 09 01 a1 01 15 00 26 ff 00 75 08 85 b4')]:
            if desc.startswith(bytes.fromhex(signature)):
                if key in found:
                    raise OSError('Multiple Ultra-Link receivers found')
                found[key] = '/dev/' + p.name
    if len(found) != 2:
        raise OSError('Waiting for both Ultra-Link interfaces')
    return found


class Detector:
    """Emit an action on a confirmed transition, never on startup."""
    def __init__(self):
        self.state = None
        self.hits = self.misses = 0
        self.event = -999
        self.loss = None

    def update(self, reply, event, now):
        if event:
            self.event = now
            log('B6 E2 disconnect report')
        if reply:
            self.hits += 1
            self.misses = 0
            if self.hits >= 2:
                old = self.state
                self.state = True
                self.loss = None
                self.event = -999
                if old is None:
                    log('Baseline: 2.4 GHz reachable. Holding.')
                elif not old:
                    return 'dell'
        else:
            self.hits = 0
            self.misses += 1
            if self.misses == 1:
                self.loss = now
            if self.misses == 3:
                if self.state is None:
                    log('Baseline: no 2.4 GHz reply. Holding.')
                    self.loss = None
                else:
                    log('Three missed replies. Checking disconnect signal.')
                self.state = False
            if self.misses >= 3 and self.loss is not None:
                if now - self.loss > 10:
                    self.loss = None
                    log('No matching event. Holding.')
                elif self.event >= self.loss - 2:
                    self.loss = None
                    self.event = -999
                    return 'mac'


deadline = float("inf")


def ddc(*args):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise RuntimeError("DDC time budget exhausted")
    p = subprocess.run(["/usr/bin/ddcutil", *args], text=True, capture_output=True,
                       env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL":"C", "HOME":"/root"},
                       timeout=min(remaining, 10 if args[0] == "detect" else 5))
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout).strip() or "ddcutil failed")
    return p.stdout


def display_inventory(output):
    """Yield bus and optional EDID serial for each detected DDC display."""
    for block in re.split(r"(?m)^Display\s+\d+[ \t]*$", output)[1:]:
        bus = re.search(r"I2C bus:\s*/dev/i2c-(\d+)", block)
        sn = re.search(r"(?m)^\s*Serial number:[ \t]*(\S[^\r\n]*)", block)
        if bus:
            yield bus[1], sn[1].strip() if sn else None


def discover():
    buses = {}
    for bus, detected_serial in display_inventory(ddc("detect")):
        for side, (serial, _, _) in SCREENS.items():
            if detected_serial == serial:
                if side in buses:
                    raise RuntimeError("Duplicate serial for " + side)
                buses[side] = bus
    if len(set(buses.values())) != 2:
        raise RuntimeError("Could not identify both HPs. Wake both screens and run sudo ddcutil detect.")
    return buses


def input_value(output):
    match = re.search(r"\bsl\s*=\s*0x([0-9a-f]+)", output, re.I)
    return int(match[1], 16) if match else None


def read(bus):
    out = ddc("--bus", bus, "getvcp", "60")
    value = input_value(out)
    if value not in INPUTS:
        raise RuntimeError("Unrecognized input: " + out.strip())
    return value


def access_error(exc):
    # Do not expose stderr, exception paths, EDID or HID payloads.
    return (isinstance(exc, PermissionError)
            or re.search(r"permission denied|operation not permitted|\bEACCES\b",
                         str(exc), re.I) is not None)


def diagnose(check_setup=False):
    """Read only; print a shareable report without hardware identifiers."""
    problems = False
    config = None
    if check_setup:
        try:
            config = load_config(CONFIG)
        except FileNotFoundError:
            print("Configuration: not set up. Use discover, then fill the example INI.")
        except PermissionError:
            print("Configuration: permission denied. Check file access.")
            problems = True
        except (OSError, ValueError, KeyError, configparser.Error):
            print("Configuration: invalid or unreadable. Check both display mappings.")
            problems = True

    try:
        rows = list(display_inventory(ddc("detect")))
    except FileNotFoundError:
        print("DDC: ddcutil not found. Install it before checking the displays.")
        rows, problems = [], True
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        if access_error(exc):
            print("DDC: permission denied. Check access to the Linux I2C devices.")
        else:
            print("DDC: detection failed. Wake the displays; check DDC/CI and the cable path.")
        rows, problems = [], True
    else:
        print("DDC: {} display(s) detected.".format(len(rows)))
        if len(rows) < 2:
            print("Wake both displays and check DDC/CI, cables and adapters.")
            problems = True

    for index, (bus, serial) in enumerate(rows, 1):
        if not serial:
            mapping = "no EDID text serial"
            problems = True
        elif sum(other_serial == serial for _, other_serial in rows) > 1:
            mapping = "ambiguous EDID text serial"
            problems = True
        elif config:
            side = next((side for side, item in config.items() if item[0] == serial), None)
            mapping = f"configured {side}" if side else "not in configuration"
            problems |= side is None
        else:
            mapping = "unique EDID text serial"
        try:
            value = input_value(ddc("--bus", bus, "getvcp", "60"))
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            if access_error(exc):
                source = "input permission denied; check I2C access"
            else:
                source = "input read failed; check DDC/CI on both cable paths"
            problems = True
        else:
            if value in INPUTS:
                source = f"{INPUTS[value]}-1 (0x{value:02x})"
            elif value is None:
                source = "input not reported; check DDC/CI support"
                problems = True
            else:
                source = f"input 0x{value:02x} (not supported by this configuration)"
                problems = True
        print(f"Display {index}: {mapping}; {source}.")

    if config:
        for side, (serial, _, _) in config.items():
            if not any(observed == serial for _, observed in rows):
                print(f"Configured {side} display not detected. Recheck the cable and mapping.")
                problems = True

    try:
        receiver = devices()
    except PermissionError:
        print("Receiver: permission denied while reading descriptors. Check device access.")
    except OSError:
        print("Receiver: no unique supported receiver found. Reconnect it or use manual mode.")
    else:
        if (os.access(receiver["query"], os.R_OK | os.W_OK)
                and os.access(receiver["event"], os.R_OK)):
            print("Receiver: supported interfaces found and accessible.")
        else:
            print("Receiver: supported, but permission denied. Check access to both interfaces.")
    print("Receiver is optional for manual switching. No inputs were changed.")
    return int(problems)


def show(side, value):
    source = "Mac" if value == SCREENS[side][1] else "Dell"
    print(f"{side.title():5}  {source:4}  {INPUTS[value]}", flush=True)


def switch(mode, automatic=False):
    global deadline
    deadline = time.monotonic()+36
    buses = discover()
    old = {}
    for s in SCREENS:
        for attempt in range(3):
            try:
                old[s] = read(buses[s])
                break
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                if attempt == 2:
                    raise RuntimeError(f"{s} HP bus {buses[s]} before switch: {exc}. No writes sent.")
                time.sleep(attempt+1)
    if automatic:
        sources = {old[s] == SCREENS[s][1] for s in SCREENS}
        if len(sources) > 1:
            log("Split layout. Holding.")
            return 0
    if mode == "status":
        for s in SCREENS:
            show(s, old[s])
        return 0
    targets = {}
    for i, (s, (_, mac, dell)) in enumerate(SCREENS.items()):
        if mode == "swap":
            targets[s] = dell if old[s] == mac else mac
        else:
            targets[s] = mac if MODES[mode][i] == "Mac" else dell
    changed = [s for s in SCREENS if targets[s] != old[s]]
    for s in changed:
        try:
            ddc("--bus", buses[s], "--noverify", "setvcp", "60", hex(targets[s]))
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError(f"{s} HP bus {buses[s]} sending input change: {exc}. Check both screens.")
    if changed:
        time.sleep(4)
    pending = dict.fromkeys(changed, "no response")
    for delay in (0, 1, 2, 3, 4, 5):
        if not pending or time.monotonic()+delay >= deadline:
            break
        time.sleep(delay)
        for s in list(pending):
            try:
                value = read(buses[s])
                if value == targets[s]:
                    del pending[s]
                else:
                    pending[s] = f"still reporting {INPUTS[value]}"
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                pending[s] = str(exc)
    for s in SCREENS:
        if s in pending:
            print(f"{s} HP bus {buses[s]}: switch sent, verification inconclusive ({pending[s]}). Run sudo /usr/local/sbin/zaphodd status.", file=sys.stderr)
        else:
            show(s, targets[s])
    return int(bool(pending))


def locked_switch(mode, automatic=False):
    with open("/run/hp-monitors.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return switch(mode, automatic)


def apply(target, preview):
    if preview:
        log("Preview: would request", target, "unless split")
        return
    try:
        log("Requested", target)
        if locked_switch(target, automatic=True):
            log("Input verification incomplete. Check status.")
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        log("Monitor error:", exc)


def sample(q, e):
    # Unnumbered 32-byte VIA protocol query. Never open keyboard input.
    if os.write(q, b'\x00\x01'+bytes(31)) != 33:
        raise OSError('Short HID write')
    reply = event = False
    end = clock()+0.8
    while clock()<end:
        for fd in select.select([q, e],[],[], max(0, end-clock()))[0]:
            data = os.read(fd, 64)
            if not data:
                raise OSError('Receiver disconnected')
            if fd == q and data == b'\x01\x00\x0c'+bytes(29):
                reply = True
            if fd == e and data == b'\xb6\xe2\x01\x00'+b'\xff'*5+bytes(12):
                event = True
    return reply, event


def watch(preview):
    # Share the lock with the original watcher during upgrades.
    lock = open('/run/keychron-kvm.lock', 'a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit('Watcher active. Stop zaphodd.service before preview.')
    last = None
    while True:
        try:
            with ExitStack() as stack:
                paths = devices()
                q = os.open(paths['query'], os.O_RDWR|os.O_NONBLOCK)
                stack.callback(os.close, q)
                e = os.open(paths['event'], os.O_RDONLY|os.O_NONBLOCK)
                stack.callback(os.close, e)
                log('Receiver ready', paths)
                last = None
                det = Detector()
                if preview:
                    log('Preview only. Keep Bluetooth on. Follow the prompts.')
                prompts = {5:'Flip to 2.4 GHz now', 20:'Flip to Bluetooth now',
                           35:'Flip to 2.4 GHz again', 50:'Leave it untouched for sleep, then wake it. Ctrl+C ends preview.'}
                i = 0
                while True:
                    if preview and i in prompts:
                        log(prompts[i])
                    i += 1
                    start = clock()
                    reply, event = sample(q, e)
                    target = det.update(reply, event, clock())
                    if target:
                        apply(target, preview)
                    time.sleep(max(0, 1-(clock()-start)))
        except OSError as err:
            if str(err) != last:
                log('Holding:', err)
                last = str(err)
            time.sleep(4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", default="preview",
                        choices=["preview", "run", "status", "discover", "doctor", "swap", *MODES])
    args = parser.parse_args()
    if args.mode in ("discover", "doctor"):
        return diagnose(check_setup=args.mode == "doctor")
    if os.geteuid() != 0:
        parser.error("Run with sudo on the Linux receiver host.")
    if args.mode != "preview":
        SCREENS.update(load_config(CONFIG))
    if args.mode in ("preview", "run"):
        watch(args.mode == "preview")
        return 0
    return locked_switch(args.mode)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("Stopped.")
    except (ValueError, KeyError, configparser.Error, OSError, RuntimeError,
            subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
