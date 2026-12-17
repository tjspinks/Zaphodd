#!/usr/bin/python3 -I
"""Zaphodd switches two displays when a Keychron K4 Ultra changes radio modes."""
import argparse
import configparser
import os
import re
import select
import subprocess
import sys
import time
from dataclasses import dataclass
from threading import Condition, Thread
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Protocol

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
            if self.hits >= TIMING.reply_count:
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
            if self.misses == TIMING.miss_count:
                if self.state is None:
                    log('Baseline: no 2.4 GHz reply. Holding.')
                    self.loss = None
                else:
                    log('Miss threshold reached. Checking disconnect signal.')
                self.state = False
            if self.misses >= TIMING.miss_count and self.loss is not None:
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


def discover():
    buses = {}
    output = ddc("detect")
    for block in re.split(r"(?m)^Display\s+\d+[ \t]*$", output)[1:]:
        bus = re.search(r"I2C bus:\s*/dev/i2c-(\d+)", block)
        sn = re.search(r"(?m)^\s*Serial number:\s*(\S+)", block)
        if not bus or not sn:
            continue
        for side, (serial, _, _) in SCREENS.items():
            if sn[1] == serial:
                if side in buses:
                    raise RuntimeError("Duplicate serial for " + side)
                buses[side] = bus[1]
    if len(set(buses.values())) != 2:
        raise RuntimeError("Could not identify both HPs. Wake both screens and run sudo ddcutil detect.")
    return buses


def read(bus):
    out = ddc("--bus", bus, "getvcp", "60")
    m = re.search(r"\bsl\s*=\s*0x([0-9a-f]+)", out, re.I)
    if not m or int(m[1], 16) not in INPUTS:
        raise RuntimeError("Unrecognized input: " + out.strip())
    return int(m[1], 16)


def show(side, value):
    source = "Mac" if value == SCREENS[side][1] else "Dell"
    print(f"{side.title():5}  {source:4}  {INPUTS[value]}", flush=True)


class DisplayBackend(Protocol):
    """Session-local IDs, current input code, selectable codes and one write."""

    def discover(self) -> dict[str, str]: ...
    def read(self, device: str) -> int: ...
    def inputs(self, device: str) -> set[int] | None: ...
    def select(self, device: str, value: int) -> None: ...


class LinuxDDC:
    """Linux transport. Keep the installed CLI a single isolated Python file."""

    def discover(self):
        return discover()

    def read(self, device):
        return read(device)

    def inputs(self, device):
        # Capabilities strings are optional and sometimes incomplete.
        return None

    def select(self, device, value):
        ddc("--bus", device, "--noverify", "setvcp", "60", hex(value))


def switch(mode, automatic=False, *, backend: DisplayBackend | None = None):
    global deadline
    deadline = time.monotonic() + 36
    backend = LinuxDDC() if backend is None else backend
    buses = backend.discover()
    if set(buses) != set(SCREENS) or len(set(buses.values())) != len(SCREENS):
        raise RuntimeError("Missing or ambiguous display identity. No writes sent.")
    old = {}
    for s in SCREENS:
        for attempt in range(3):
            try:
                old[s] = backend.read(buses[s])
                break
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                if attempt == 2:
                    raise RuntimeError(f"{s} display {buses[s]} before switch: {exc}. No writes sent.")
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
        supported = backend.inputs(buses[s])
        if supported is not None and targets[s] not in supported:
            raise RuntimeError(f"{s}: unsupported target. No writes sent.")
    for s in changed:
        try:
            backend.select(buses[s], targets[s])
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError(f"{s} display {buses[s]} sending input change: {exc}. Check both screens.")
    if changed:
        time.sleep(TIMING.settle_seconds)
    pending = dict.fromkeys(changed, "no response")
    for delay in (0, 1, 2, 3, 4, 5):
        if not pending or time.monotonic()+delay >= deadline:
            break
        time.sleep(delay)
        for s in list(pending):
            try:
                value = backend.read(buses[s])
                if value == targets[s]:
                    del pending[s]
                else:
                    pending[s] = f"still reporting {INPUTS[value]}"
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                pending[s] = str(exc)
    for s in SCREENS:
        if s in pending:
            print(f"{s} display {buses[s]}: switch sent, verification inconclusive ({pending[s]}). Run sudo /usr/local/sbin/zaphodd status.", file=sys.stderr)
        else:
            show(s, targets[s])
    return int(bool(pending))


@contextmanager
def linux_lock(path):
    import fcntl

    with open(path, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def locked_switch(mode, automatic=False):
    with linux_lock("/run/hp-monitors.lock"):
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


@dataclass(frozen=True)
class Timing:
    poll_seconds: float = 1.0
    reply_count: int = 2
    miss_count: int = 3
    settle_seconds: float = 4.0


TIMING = Timing()


def load_timing(path):
    config = configparser.ConfigParser(interpolation=None)
    with path.open() as stream:
        config.read_file(stream)
    if "timing" not in config:
        return Timing()
    section = config["timing"]
    limits = {
        "poll_seconds": (float, 0.5, 2.0),
        "reply_count": (int, 2, 5),
        "miss_count": (int, 2, 5),
        "settle_seconds": (float, 0, 10),
    }
    values = {}
    for name, raw in section.items():
        if name not in limits:
            raise ValueError(f"Unknown timing option {name}")
        kind, minimum, maximum = limits[name]
        value = kind(raw)
        if not minimum <= value <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
        values[name] = value
    return Timing(**values)


def sample(q, e):
    # Unnumbered 32-byte VIA protocol query. Never open keyboard input.
    if os.write(q, b'\x00\x01'+bytes(31)) != 33:
        raise OSError('Short HID write')
    reply = event = False
    end = clock() + min(0.8, TIMING.poll_seconds * 0.8)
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


@contextmanager
def keychron_trigger():
    """Open only the two recognized vendor interfaces. Each session starts fresh."""
    with ExitStack() as stack:
        paths = devices()
        query = os.open(paths['query'], os.O_RDWR | os.O_NONBLOCK)
        stack.callback(os.close, query)
        events = os.open(paths['event'], os.O_RDONLY | os.O_NONBLOCK)
        stack.callback(os.close, events)
        detector = Detector()

        def poll():
            reply, event = sample(query, events)
            return detector.update(reply, event, clock())

        yield poll


def follow(poll, preview, emit):
    """None means hold, including startup and ambiguous samples. EOF ends a session."""
    prompts = {
        5: 'Flip to 2.4 GHz now',
        20: 'Flip to Bluetooth now',
        35: 'Flip to 2.4 GHz again',
        50: 'Leave it untouched for sleep, then wake it. Ctrl+C ends preview.',
    }
    if preview:
        log('Preview only. Keep Bluetooth on. Follow the prompts.')
    started = clock()
    last = None
    while True:
        start = clock()
        while preview and prompts and start - started >= min(prompts):
            log(prompts.pop(min(prompts)))
        try:
            target = poll()
        except StopIteration:
            return
        if target in ("mac", "dell") and target != last:
            emit(target, preview)
            last = target
        time.sleep(max(0, TIMING.poll_seconds - (clock() - start)))


def watch(preview, trigger=keychron_trigger):
    # Share the lock with the original watcher during upgrades.
    with ExitStack() as stack:
        try:
            stack.enter_context(linux_lock("/run/keychron-kvm.lock"))
        except BlockingIOError:
            sys.exit("Watcher active. Stop zaphodd.service before preview.")
        watch_sessions(preview, trigger)


class LatestSelection:
    """One writer, at most one waiting target. Keep polling while DDC settles."""

    def __init__(self, action):
        self.action = action
        self.condition = Condition()
        self.pending = None
        self.stopping = False
        self.worker = Thread(target=self._work, name="monitor-writer")

    def __enter__(self):
        self.worker.start()
        return self

    def __exit__(self, kind, exc, traceback):
        with self.condition:
            self.stopping = True
            if kind is not None:
                # Transport loss invalidates any queued choice. Rebaseline on reconnect.
                self.pending = None
            self.condition.notify()
        self.worker.join()

    def submit(self, target, preview):
        if preview:
            raise ValueError("Preview must bypass the writer")
        with self.condition:
            self.pending = target
            self.condition.notify()

    def _work(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.stopping or self.pending is not None)
                if self.pending is None:
                    return
                target, self.pending = self.pending, None
            try:
                self.action(target, False)
            except Exception as error:
                log("Monitor action failed. Check status.", error)


def watch_sessions(preview, trigger):
    last = None
    while True:
        try:
            with trigger() as poll:
                log('Receiver ready')
                last = None
                if preview:
                    follow(poll, True, apply)
                else:
                    with LatestSelection(apply) as writer:
                        follow(poll, False, writer.submit)
                return
        except OSError as err:
            if str(err) != last:
                log('Holding:', err)
                last = str(err)
            time.sleep(4)


def main():
    global TIMING
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", default="preview",
                        choices=["preview", "run", "status", "swap", *MODES])
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Run with sudo on the Linux receiver host.")
    if args.mode in ("preview", "run"):
        TIMING = load_timing(CONFIG) if CONFIG.exists() else Timing()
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
