# Passive pose transport

Use `PoseSource` with a bound IPv4 UDP socket and a callback that returns an
`Observation` from the host's accepted calibrated pose pipeline, or `None`
while tracking is invalid. The callback supplies the original acquisition
time. On replay, pass the original timestamp and the `replay` mode.

Use `PoseObserver((address, port), clock_error_ns=...)` on the observer host.
Only pass a clock bound if the host has independently measured a trusted
pairwise UTC mapping whose error remains within that bound. If it cannot
maintain a bound, close or recreate the observer without a clock authority.
Read `observe().kind` to distinguish timeout, disconnect, malformed input,
unverified time, late acquisition and replay. `current()` returns only a live
pose valid now; after any failed request, use the next live acquisition,
not previously cached data. A live position is an observation, not a control
signal. The portable ROS example remains a separate compatibility path.

The protocol is intended for two trusted peers on a private network or
with host-provided authenticated transport. It does not provide access
control, confidentiality or clock synchronization. The observer ignores
datagrams from IP/port pairs other than its connected endpoint; request
identifiers prevent late datagrams from being mistaken for a new reply.
The source emits at most one bounded datagram per accepted request. On a
shared network, the host must apply its own access policy and rate limiting.

Run from the source checkout using the exact pinned TUM-VIE mocap-desk2
publisher archive in [the data guide](../ReleaseEngineering/tumvie-public-sequence.md):

```sh
audit-gate external-network --recorded-archive /path/to/mocap-desk2-vi_gt_data.tar.gz
```

The test launches independent source and fault-relay processes, sends real
IPv4 datagrams over loopback, and observes from a third process. It injects
datagram loss, delay, a temporary break in routing, corruption, and oversized
input. It compares publisher optical samples and timestamps end to end and
checks that none become live. Synthetic fresh samples exercise live recovery
independently. This is reproducible process-boundary evidence, not a public
internet or physical sensor result.
