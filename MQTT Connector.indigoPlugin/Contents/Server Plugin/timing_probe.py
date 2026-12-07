"""Optional timing of message handling steps, for performance testing.

Turned on with the "Log message handling timing" plugin preference. While on, each timed step
records how long it took. `log_and_reset()` (the "Log Message Timing Summary" menu item) logs the
count, mean, max and total time per step since the last summary and starts a new one, so a summary
can cover exactly one test run. If `interval` is set, a summary is also logged when a step finishes
more than `interval` seconds after the last one. While off, `phase()` returns a shared no-op context
manager, so the instrumented code pays almost nothing.

Doesn't import indigo, so it can be used from any module.
"""

import time
from contextlib import nullcontext
from threading import Lock

_NO_OP = nullcontext()


class TimingProbe:
    def __init__(self, logger, interval=None):
        self.logger = logger
        self.interval = interval
        self.enabled = False
        self._lock = Lock()
        self._reset(time.monotonic())

    def set_enabled(self, enabled):
        with self._lock:
            if enabled and not self.enabled:
                self._reset(time.monotonic())
            self.enabled = enabled

    def phase(self, name):
        """Context manager that times one step under `name`."""
        if not self.enabled:
            return _NO_OP
        return _Phase(self, name)

    def log_and_reset(self):
        """Log the summary since the last one, and start a new one."""
        now = time.monotonic()
        with self._lock:
            elapsed = now - self._started
            summary = self._stats
            self._reset(now)
        if not self.enabled:
            self.logger.info("Message handling timing is off. Turn on \"Log message handling timing\" in the plugin's settings.")
        elif not summary:
            self.logger.info(f"Message handling timing over {elapsed:.1f} s: nothing timed.")
        else:
            self._log(elapsed, summary)

    def _reset(self, now):
        self._started = now
        self._stats = {}  # name -> [count, total seconds, max seconds]

    def _record(self, name, seconds):
        now = time.monotonic()
        with self._lock:
            stats = self._stats.setdefault(name, [0, 0.0, 0.0])
            stats[0] += 1
            stats[1] += seconds
            stats[2] = max(stats[2], seconds)
            elapsed = now - self._started
            if self.interval is None or elapsed < self.interval:
                return
            summary = self._stats
            self._reset(now)
        self._log(elapsed, summary)

    def _log(self, elapsed, summary):
        lines = [f"Message handling timing over {elapsed:.1f} s (count, mean ms, max ms, total ms):"]
        for name, (count, total, longest) in sorted(summary.items(), key=lambda item: -item[1][1]):
            lines.append(
                f"    {name:<24} {count:>7} {total / count * 1000:>9.3f} {longest * 1000:>9.3f} {total * 1000:>10.1f}"
            )
        self.logger.info("\n".join(lines))


class _Phase:
    __slots__ = ("probe", "name", "start")

    def __init__(self, probe, name):
        self.probe = probe
        self.name = name

    def __enter__(self):
        self.start = time.perf_counter()
        return self

    def __exit__(self, *exc_info):
        self.probe._record(self.name, time.perf_counter() - self.start)
        return False
