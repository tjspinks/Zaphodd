# Help another desk work with Zaphodd

Can your Linux host read a display's input while another computer is on screen? That single observation can save someone with the same dock an afternoon.

## Bring a desk

Start with the [manual check](README.md#manual-only-setup). Keep a way to reach the monitor controls. You can stop after a read. Only try receiver preview if your device matches the [quick start](README.md#quick-start). Share one row for the [hardware matrix](HARDWARE.md) or [file a report](https://github.com/tjspinks/Zaphodd/issues/new?template=hardware.md). A failure is useful. Include versions and the signal path. Omit serials, hostnames, network details, raw HID data and identifying screenshots.

## Bring a test or a small change

1. Check [open issues](https://github.com/tjspinks/Zaphodd/issues) and [active PRs](https://github.com/tjspinks/Zaphodd/pulls). Comment with your scope before taking on a larger change so we can avoid duplicate work.
2. Fork the project. Clone your fork and create a branch with `git switch -c my-change`.
3. Run the checks below from the repository root on Linux with Python 3.10 or newer. No keyboard, monitor, elevated privileges or Python packages are needed.
4. Make one focused change. Repeat the checks. Open a pull request against upstream main, or document the result in your fork. Link the issue and describe your setup, expected result, observed result and anything still untested. Distinguish simulated results from hardware runs.

```bash
python3 -m unittest -v
python3 -I zaphodd.py --help
python3 -c 'from pathlib import Path; import zaphodd; zaphodd.load_config(Path("examples/macbook-startech-dell.ini"))'
git diff --check
```

Small tasks you can take independently include documenting a different cable path, reproducing an inactive-input error with synthetic monitor data, and checking the quick-start links from a fresh fork. Use invented IDs in examples.

## Keep control of the desk

- Test both switch directions, held state after startup, and intentional split layouts. Never open a keyboard typing interface.
- A failed discovery or ambiguous mapping must stop before the first display write. Preview can query the receiver but must leave the monitors alone.
- For a demo, show the switch, both screens changing, then a manual split. Use blank desktops and crop device labels and personal information. Only submit footage you can share.

## Thanks

[@atom2558](https://github.com/atom2558) contributed the [manual path and tests](https://github.com/tjspinks/Zaphodd/pull/15), the [general quick start and reference desk](https://github.com/tjspinks/Zaphodd/pull/16) and the [read-only desk diagnostics](https://github.com/tjspinks/Zaphodd/pull/18).
