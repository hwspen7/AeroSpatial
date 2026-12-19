# Scheduled inference wall deadline

The caller's deadline measures one synchronous request from entry through
admission, model verification, input exchange, child execution, returned
output verification, and capsule removal. A publication receipt is an
atomic caller-side action after completion, not an asynchronous worker
side effect.

A blocking read or filesystem teardown may be stuck in an OS call that
Python cannot unwind safely. Preparation and teardown run in a single
bounded-admission lane per scheduler instance. The public wait expires
on the original deadline without joining that lane. Its old request
cannot publish, and the next request is refused until pending I/O returns
and its ownership and budget are released. A deadline check follows
each potentially slow stage before another stage can start. A timeout
does not mean I/O already issued to the OS was interrupted.

The existing contained native process is still terminated and reaped on
expiry. Schedule its watchdog before the public deadline to leave a
cleanup opportunity: reserve the lesser of one fifth of the request
budget and the existing 200 ms termination grace plus a 50 ms maximum
native process waiting poll interval in Python's POSIX subprocess
implementation. This leaves at least 80% of the configured budget after
the reserve; preparation is still charged to that same budget. A single
50 ms lead did not cover ordinary cleanup on a hosted macOS test host.
The regression explicitly delays supervision of an actually stopped child
by 75 ms, then requires that its real PID and its budget reservation have
both been released when the caller observes the timeout. A process group
that appears transiently after leader reap is polled by the same owning
admission lane, with the capsule and lease retained; it does not emit a
premature terminal software error. Slower reaping still retains resources
when the independent wall deadline expires, and no late result becomes
visible. This reservation is inside, not in
addition to, the caller's original budget. As with the native watchdog,
the bound applies while the host itself is running and scheduled.

`audit-gate scheduler-wall-deadline` runs blocked model I/O, blocked
staging, stopped native execution, blocked cleanup, and rejection
controls. It checks successful exact-image retries through real ONNX and
retained resource ownership during cancellation.

Use a high-resolution monotonic performance clock in admission and translate only
the remaining duration to the native transport clock. Older Windows Python's
transport timer alone cannot reject sub-tick deadlines without beginning I/O.

On POSIX, a transport wait also checks whether the kernel has marked its
owned, unreaped child stopped. The probe reuses the existing native poll
interval and is limited to the same absolute cutoff. A confirmed stop
initiates the existing kill-and-reap path immediately, rather than spending
the rest of the execution window on a process that cannot run. Sleeping
children and unavailable process observations use the ordinary watchdog.
Reaping and process-group verification still hold the reservation, and
the public deadline and cleanup reserve stay unchanged.
