"""Bounded line framing and command recognition without estimator state."""
from dataclasses import dataclass
import json


@dataclass(frozen=True)
class Request:
    name: str | None
    action: str


def route(name):
    if name.startswith("reacquire:"):
        return "reacquire"
    if name.startswith(("locate:", "verify-locate:")):
        return "locate"
    if name == "map-anchor" or name.startswith("verify-map-anchor:"):
        return "anchor"
    if name.startswith("apply-map-handoff:"):
        return "handoff"
    if name.startswith("reset:"):
        return "reset"
    return "batch"


def requests(source, limit):
    for line in iter(lambda: source.readline(limit + 1), ''):
        if len(line) > limit:
            while line and not line.endswith('\n'):
                line = source.readline(limit + 1)
            yield Request(None, "oversized")
        elif name := line.strip():
            yield Request(name, route(name))


def publish(output, result):
    print(json.dumps(result, allow_nan=False), file=output, flush=True)
