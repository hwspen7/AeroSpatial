"""Bounded ordered SQLite writer for the minimum-device qualification."""
from collections import deque
import sqlite3
from threading import Condition, Thread
from time import perf_counter_ns

from aerospatial_tools.Performance.minimum_device_workload import MAX_POSE_LATENCY_NS, PERIOD_NS

_PENDING_LIMIT = MAX_POSE_LATENCY_NS // PERIOD_NS
_CREATE = "CREATE TABLE pose (serial INTEGER PRIMARY KEY, exposure INTEGER NOT NULL UNIQUE, matrix BLOB NOT NULL)"
_INSERT = "INSERT INTO pose VALUES (?, ?, ?)"


class DurablePoseStore:
    def __init__(self, path, finished, *, before_commit=None, observe_transaction=None):
        self._path = path
        self._finished = finished
        self._before_commit = before_commit
        self._observe_transaction = observe_transaction
        self._flush_waiters = 0
        self._condition = Condition()
        self._pending = deque()
        self._inflight = False
        self._ready = False
        self._closing = False
        self._error = None
        self._thread = Thread(target=self._write, name="minimum-pose-durability", daemon=True)

    def __enter__(self):
        self._thread.start()
        with self._condition:
            self._condition.wait_for(lambda: self._ready or self._error is not None)
            self._require_writer()
        return self

    def _require_writer(self):
        if self._error is not None:
            raise self._error

    def submit(self, row, *, coalesce_until_ns=None):
        with self._condition:
            self._condition.wait_for(
                lambda: len(self._pending) < _PENDING_LIMIT or self._error is not None or self._closing)
            self._require_writer()
            if self._closing or not self._ready:
                raise RuntimeError("durable writer is not open")
            cutoff = (None if coalesce_until_ns is None else
                      min(coalesce_until_ns, perf_counter_ns() + PERIOD_NS))
            self._pending.append((row, cutoff))
            self._condition.notify_all()

    def flush(self):
        """Wait for queued durable acknowledgements, not the close checkpoint."""
        with self._condition:
            self._flush_waiters += 1
            self._condition.notify_all()
            try:
                self._condition.wait_for(
                    lambda: not (self._pending or self._inflight) or self._error is not None)
                self._require_writer()
            finally:
                self._flush_waiters -= 1

    def __exit__(self, kind, *_):
        with self._condition:
            self._closing = True
            if kind is not None:
                self._pending.clear()
            self._condition.notify_all()
        self._thread.join()
        if kind is None:
            self._require_writer()

    def _await_companion(self):
        """Keep one transaction in flight and never coalesce past the oldest budget."""
        while len(self._pending) == 1 and not (self._closing or self._flush_waiters):
            _, cutoff = self._pending[0]
            if cutoff is None:
                return
            remaining = min(PERIOD_NS, cutoff - perf_counter_ns())
            if remaining <= 0:
                return
            self._condition.wait(remaining / 1e9)

    def _write(self):
        try:
            db = sqlite3.connect(self._path)
            try:
                if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                    raise RuntimeError("durable pose database did not enter WAL mode")
                db.execute("PRAGMA synchronous=FULL")
                if db.execute("PRAGMA synchronous").fetchone() != (2,):
                    raise RuntimeError("durable pose database did not enter FULL mode")
                db.execute(_CREATE)
                db.commit()
                with self._condition:
                    self._ready = True
                    self._condition.notify_all()
                while True:
                    with self._condition:
                        self._condition.wait_for(lambda: self._pending or self._closing)
                        if not self._pending:
                            break
                        self._await_companion()
                        if not self._pending:
                            break
                        rows = tuple(row for row, _ in self._pending)
                        self._pending.clear()
                        self._inflight = True
                        self._condition.notify_all()
                    started = perf_counter_ns() if self._observe_transaction else None
                    with db:
                        db.executemany(_INSERT, rows)
                        if self._before_commit is not None:
                            self._before_commit(rows)
                    if self._observe_transaction:
                        self._observe_transaction(len(rows), started, perf_counter_ns())
                    for index, _, _ in rows:
                        self._finished(index, perf_counter_ns())
                    with self._condition:
                        self._inflight = False
                        self._condition.notify_all()
            finally:
                db.close()
        except BaseException as exc:
            with self._condition:
                self._error = exc
                self._condition.notify_all()
