# Trigger contract

A trigger is a context manager yielding a zero-argument polling function. Open only known vendor interfaces. Keep each session independent and release every handle on exit, including partial opens. Never read a typing interface.

- Return `None` for startup, an unchanged state or an ambiguous sample. Do not move screens at startup.
- Emit `dell` for a confirmed transition to the receiver host and `mac` for the other configured input set. These are stable role IDs. The controller handles preview, duplicate targets, locking and split protection.
- Raise `OSError` on transport loss to release handles and rebaseline on reconnect. Raise `StopIteration` for a clean end. Bound each poll so shutdown can proceed.
- A lost radio link alone does not establish Bluetooth connectivity. Keep device-specific evidence and debounce in the trigger.

A hardware-free replay from the repository root:

```python
from zaphodd import follow

events = iter([None, "dell", "dell", None, "mac"])
follow(events.__next__, True, print)
```

Expected selections are dell and mac, each once with preview enabled. See the fake trigger tests in test_zaphodd.py. No plugin discovery or untrusted code loading is required.
