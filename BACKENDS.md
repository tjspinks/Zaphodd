# Display adapters

Implement the four methods in `DisplayBackend`. See `FakeDisplay` in [test_backend.py](test_backend.py) and run `python3 -m unittest test_backend -v` without hardware.

| Method | Contract |
|---|---|
| discover | Resolve configured identities to distinct session-local device IDs keyed by side. Fail on ambiguous matches. Refresh each operation. |
| read | Return an integer VCP input code. Bound waits and raise RuntimeError on an unsuccessful read. The controller retries reads. |
| inputs | Return a set of selectable codes or None when unknown. A known unsupported target blocks every write. |
| select | Send one bounded input request. Raise RuntimeError on failure. The controller verifies separately and never repeats a write just because verification failed. |

Call `switch("dell", backend=adapter)` inside the platform's exclusive transaction lock. A partial failure can leave a split. Keep manual recovery available. Use synthetic IDs and never put raw device output into shared reports.

The Linux entry point owns permissions, file locks and service startup. LinuxDDC delegates to the existing ddcutil functions. The receiver lives behind the separate [trigger interface](TRIGGERS.md). The Python file stays self-contained for isolated invocation. Native Windows and macOS entry points are future work.
