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
cleanup opportunity: reserve the lesser of one tenth of the request
budget and 50 ms. The absolute cap is one maximum native process waiting
poll interval in Python's POSIX subprocess implementation, and the
fractional cap leaves at least 90% of the budget available when child
execution dominates. Slower reaping still retains outstanding resources;
no late result becomes visible. This reservation is inside, not in
addition to, the caller's original budget. As with the native watchdog,
the bound applies while the host itself is running and scheduled.

`audit-gate scheduler-wall-deadline` runs blocked model I/O, blocked
staging, stopped native execution, blocked cleanup, and rejection
controls. It checks successful exact-image retries through real ONNX and
retained resource ownership during cancellation.
