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

## Slow displays and rapid flips

The live service polls while one worker changes the monitors. The worker keeps only the latest confirmed waiting selection and checks the layout again before writing. It never cancels an in-flight monitor command. A receiver failure clears the queue. A partial change can leave a split that needs a manual command. Preview never starts a writer.

Optional `[timing]` values in /etc/zaphodd.ini apply after service restart. Polling and debounce also apply to preview. Durations are seconds.

| Setting | Default | Range |
|---|---|---|
| poll_seconds | 1 | 0.5–2 |
| reply_count | 2 | 2–5 consecutive replies |
| miss_count | 3 | 2–5 misses plus a matching disconnect event |
| settle_seconds | 4 | 0–10 before verification in live mode |

Shorter intervals may affect battery life. Test sleep in preview before using a new setting. These controls cannot distinguish a power loss from a Bluetooth switch.
