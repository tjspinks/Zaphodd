# Zaphodd

**Switch two monitors between two computers from Linux.** Switch manually
with any keyboard, or let a supported Keychron receiver trigger the switch.

[Quick start](#quick-start) · [Manual-only setup](#manual-only-setup) · [Preview automatic switching](#preview-automatic-switching) · [Reference desk](examples/macbook-startech-dell.md) · [Roadmap](#roadmap) · [MIT license](LICENSE)

**Trying another setup?** See [hardware reports](HARDWARE.md) or [contribute a result or test](CONTRIBUTING.md). A failed check helps too. You can contribute without a Keychron.

## Quick start

- **Receiver host:** The Linux computer running Zaphodd. It needs direct or
  compatible DDC/CI access to both monitors even while they show the other host.
  Only the automatic path needs the keyboard's USB receiver attached here.
- **Bluetooth host:** The other computer, paired to the keyboard in automatic
  mode. It only supplies video and keyboard input; it does not run Zaphodd.
  The `mac` and `dell` commands name input sets, not required computer brands.
- **Two monitors:** Enable DDC/CI in their menus. Each needs a distinct EDID
  text serial and two distinct, selectable input codes. Some docks or displays
  block DDC/CI when their input is inactive, so test this in both directions.
- **Keyboard and pointer:** Manual mode works without a receiver. Automatic
  mode currently targets the Keychron K4 Ultra 8K with Ultra-Link 8K receiver
  (`3434:d028`) and matching HID descriptors; a brand or USB ID alone does not
  establish support. Keep a pointer paired with each host. Zaphodd does not
  switch USB peripherals or share a clipboard.

Start with [manual mode](#manual-only-setup). For an automatic setup, try
[preview](#preview-automatic-switching) before enabling a service. Native
Windows and macOS controllers, other receivers, and additional monitor layouts
are [planned](#roadmap), not part of current support. See the
[original MacBook, StarTech and Dell desk](examples/macbook-startech-dell.md)
for the verified wiring and a redacted configuration example.

[Tried other hardware? Report what worked](https://github.com/tjspinks/Zaphodd/issues/new?template=hardware.md).
Omit serials, network addresses and raw device dumps.

## Manual-only setup

**Any keyboard works.** You can leave the receiver unplugged and skip the watcher. Run these steps on the Linux
computer connected to both displays. It must be able to read both monitors over
DDC/CI even when they show the other computer. Enable DDC/CI in each monitor menu.

Start in the [downloaded project](https://github.com/tjspinks/Zaphodd/archive/refs/heads/main.zip) directory. Review the script before running it with sudo.

1. Install Python 3 and `ddcutil`, load `i2c-dev` if needed, and run
   `sudo ddcutil detect`. Note each display's **text** serial.
2. Copy `zaphodd.example.ini` to `/etc/zaphodd.ini` if no configuration exists.
   In [the config template](zaphodd.example.ini), replace both serials. For each
   monitor, set the inputs according to your cables (see [input mapping](#input-mapping)). The
   names `mac` and `dell` identify the two input sets, not required brands.
3. From the checkout, run `sudo python3 -I zaphodd.py status`. It should show
   both inputs. Try `dell` and `mac` one at a time, checking `status` after
   each. Try `left` or `right` for a split and `swap` to invert the layout.
   Skip all watcher and service installation steps.

If status cannot identify both monitors, wake them and check the serials,
cables and input settings before retrying. A missing monitor at discovery
prevents both writes. A display can still fail after a write starts. Use its
physical input menu if needed, then use `status` and a known working `mac` or
`dell` command to recover.

### Read-only diagnostics

- Before configuring, run `python3 -I zaphodd.py discover` to check display
  discovery, reported inputs and optional receiver access. With an INI in
  place, run `python3 -I zaphodd.py doctor` to compare the detected displays
  with its left/right mapping. Both reports omit serial numbers and raw device
  output. For the local serials needed in the INI, use `sudo ddcutil detect`;
  don't paste its full output into reports.
- First run a diagnostic while the monitors show the Linux receiver host. Use
  the monitors' own controls to select the other host, then run it again from
  Linux. Try direct cables before repeating with each dock or adapter. Both
  reads should work without either command changing the active input.
- A permission result describes access for the user who ran the command. After
  reviewing the script, repeat with `sudo` if this is how you'll run Zaphodd.
  An unsupported or absent receiver doesn't prevent manual switching. The
  commands do not run preview or verify automatic switching.

**Optional shortcut.** Install the script in a root-owned location.

```bash
sudo install -o root -g root -m 755 zaphodd.py /usr/local/sbin/zaphodd
```

Configure your desktop's shortcut to launch a terminal running
`sudo /usr/local/sbin/zaphodd swap` so it can ask for your password. Do not
make the script user-writable, add a passwordless sudo rule, or bind the
shortcut to an editable script in a home directory.

### Input mapping

The original keys and commands still work. Add an optional `[hosts]` section to give each side a command alias. For example, `sudo /usr/local/sbin/zaphodd work` below selects HDMI-1 on the left and DP-2 on the right. The second computer uses HDMI-2 and DP-1. This illustrates the configuration only.

```ini
[hosts]
mac = work
dell = personal

[left]
serial = REPLACE_LEFT
mac = HDMI-1
dell = HDMI-2

[right]
serial = REPLACE_RIGHT
mac = DP-2
dell = DP-1
```

Use HDMI-1, HDMI-2, DP-1, DP-2, DisplayPort-1, DisplayPort-2, or a monitor-specific numeric code from 1 to 255 (decimal or hex). Check `sudo ddcutil --display 1 capabilities` and confirm with `getvcp 60` while each input is selected. USB-C codes vary. An unmapped current input is visible in status and blocks switching until you correct the mapping or select a known input manually. Alias names are case-insensitive and must be distinct from other commands. Restart the service after editing.

## Roadmap

Host aliases and per-display input codes are implemented. [#5](https://github.com/tjspinks/Zaphodd/issues/5) still needs a verified setup with another Bluetooth host. [Send a hardware report](https://github.com/tjspinks/Zaphodd/issues/new?template=hardware.md) if you can test one.

Checked items are complete. The checklist lives in the README so you can track progress in your own fork. Each link opens the upstream issue with acceptance criteria.

**New here?** Start with the [quick start](#quick-start) and pick an unchecked task. Fork the repo, create a branch and run `python3 -m unittest -v`. You can keep the change in your fork or open a PR linking the issue. Include your test results and redact hardware identifiers.

### P0 · Make a second desk easy to configure

- [x] [#7 · Lead the README with a general setup guide and move the original desk to examples](https://github.com/tjspinks/Zaphodd/issues/7)
- [x] [#4 · Add zaphodd discover and doctor for display and receiver checks](https://github.com/tjspinks/Zaphodd/issues/4)
- [ ] [#5 · Make host names and per-display input codes configurable](https://github.com/tjspinks/Zaphodd/issues/5)

### P1 · Support more layouts and separate the hardware interfaces

- [x] [#8 · Make manual switching usable with any keyboard](https://github.com/tjspinks/Zaphodd/issues/8)
- [ ] [#1 · Test sleep and wake without moving displays](https://github.com/tjspinks/Zaphodd/issues/1)
- [x] [#6 · Handle rapid flips, slow DDC responses and configurable timing](https://github.com/tjspinks/Zaphodd/issues/6)
- [x] [#9 · Separate switch triggers from monitor actions](https://github.com/tjspinks/Zaphodd/issues/9)
- [x] [#10 · Isolate Linux DDC and platform-specific device access](https://github.com/tjspinks/Zaphodd/issues/10)
- [ ] [#3 · Support one or more monitors and named display layouts](https://github.com/tjspinks/Zaphodd/issues/3) — After #5.
- [ ] [#11 · Guide first-time setup with zaphodd init](https://github.com/tjspinks/Zaphodd/issues/11) — After #3, #4 and #5.

### P2 · Add devices, triggers and controller platforms

- [ ] [#2 · Support additional keyboard and receiver profiles](https://github.com/tjspinks/Zaphodd/issues/2) — Driver work follows #9. Hardware reports welcome now.
- [ ] [#14 · Add opt-in triggers for hotkeys, USB events and local automation](https://github.com/tjspinks/Zaphodd/issues/14) — After #9.
- [ ] [#12 · Add a native Windows controller](https://github.com/tjspinks/Zaphodd/issues/12) — After #9 and #10.
- [ ] [#13 · Add a native macOS controller](https://github.com/tjspinks/Zaphodd/issues/13) — After #9 and #10.

## Upgrading from Keychron KVM

The repo rename leaves your running installation unchanged. You can keep using it. To migrate, stop the old watcher with `sudo systemctl disable --now keychron-kvm.service` before previewing Zaphodd. Keep the old files for rollback. If you have `/etc/keychron-kvm.ini`, copy it to `/etc/zaphodd.ini` with `sudo cp -n /etc/keychron-kvm.ini /etc/zaphodd.ini` and check the mappings. The earlier two-script prototype stored serials in code, so start with the example configuration instead. Update any local shortcuts to the new executable after testing.

To roll back, stop and disable `zaphodd.service` before enabling the old watcher. Both versions share a watcher lock to prevent simultaneous polling.

## Preview automatic switching

On the Linux receiver host, complete the manual checks first. Stop any running
Zaphodd or legacy watcher; see [upgrading](#upgrading-from-keychron-kvm) if
migrating. From the project directory, review the script and run:

```bash
sudo python3 -I zaphodd.py preview
```

Start on Bluetooth and follow the prompts. Try both directions, then leave
the keyboard idle and wake it. Preview sends receiver queries but does not
change display inputs. Press Ctrl+C to exit. A receiver disconnect can mean
power loss, sleep or a different Bluetooth device; it does not confirm that
the other host is awake or paired. Battery impact is unverified. If preview
would trigger an unwanted switch, leave the watcher disabled and use manual
mode. Use the monitor's physical input menu if a manual switch goes wrong.

## Install and test

```bash
sudo install -m 755 zaphodd.py /usr/local/sbin/zaphodd
sudo /usr/local/sbin/zaphodd dell
sudo /usr/local/sbin/zaphodd mac
```

Once manual switching and preview work, enable the watcher.

```bash
echo i2c-dev | sudo tee /etc/modules-load.d/zaphodd.conf
sudo install -m 644 zaphodd.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now zaphodd.service
sudo journalctl -fu zaphodd.service
```

Startup records the current radio state without moving the screens. Flip the switch after the baseline appears. Give the monitors time to settle between flips. Ctrl+C exits the log view. The service keeps running.

### Manual controls

Run `sudo /usr/local/sbin/zaphodd MODE` on Linux. From a Mac with SSH access, use `ssh -t user@your-dell sudo /usr/local/sbin/zaphodd status` and replace the destination and mode.

| Mode | Effect |
|---|---|
| `status` | Read both inputs |
| `mac` / `dell` | Put both screens on one computer |
| `left` / `right` | Show the Dell on that side and the Mac on the other |
| `swap` | Invert both screens |
| `preview` | Watch radio state without switching, the default |
| `run` | Run the live watcher in the foreground |

The watcher preserves split layouts. Use `mac` or `dell` to leave split mode. Stop the service before previewing again. Restart it after editing the config.

## How it works

For driver examples, see the [trigger contract and optional timing settings](TRIGGERS.md) and [display adapter guide](BACKENDS.md).

1. Find the receiver by USB ID and HID descriptor signatures, independent of device numbering. Open the two vendor interfaces only. The program never reads the keyboard's typing interface.
2. Send the VIA protocol version query on usage page `0xFF60` about once per second. Two consecutive replies beginning `01 00 0c` after an offline baseline select the Dell.
3. Three missed replies plus a matching `b6 e2 01 00` disconnect report on `0xFFC1` near the loss select the Mac. Silence alone never requests the Mac. After a sustained outage, renewed replies can select the Dell.
4. Identify displays by EDID serial, read both inputs and check for a split under one lock. Set VCP feature `0x60` only on displays that need to change. Wait four seconds and retry reads if a monitor returns a DDC NULL message. A partial switch can leave a split. Use a manual command to recover.

Protocol references include the [Linux hidraw API](https://docs.kernel.org/hid/hidraw.html), [community notes on the Ultra launcher protocol](https://github.com/mukaschultze/keychron-v5-ultra-openrgb/blob/master/protocol.md) and [ddcutil setvcp](https://www.ddcutil.com/command_setvcp/). The packet signatures here come from my receiver. This is an independent hobby project.

## Tests and removal

Run `python3 -m unittest -v` without sudo. The tests simulate HID reports and display responses, including transient read failures. To stop automatic switching and return to the Mac, run the first two commands below. The remaining commands uninstall this version and leave your config in place.

```bash
sudo systemctl disable --now zaphodd.service
sudo /usr/local/sbin/zaphodd mac
sudo rm /etc/systemd/system/zaphodd.service /usr/local/sbin/zaphodd
sudo rm /etc/modules-load.d/zaphodd.conf
sudo systemctl daemon-reload
```
