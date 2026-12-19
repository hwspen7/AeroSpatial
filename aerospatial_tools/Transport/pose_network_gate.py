"""Validate the deployed UDP source/observer boundary with a real datagram fault relay."""
from __future__ import annotations

from collections import Counter
from contextlib import nullcontext
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import multiprocessing
import os
from pathlib import Path
import socket
import sys
import tarfile
import time

from aerospatial_tools.Algorithms.sdk_contract import VerifiedPose
from aerospatial_tools.Transport.pose_network import (
    MAX_PAYLOAD, REQUEST_NS, Observation, PoseObserver, PoseSource,
)

_CAPTURE_HASH = "621daebf66d40fbdffc1a0271d45906a2b4f4bb03fd6e872cd94432cbf298640"
_CAPTURE_SIZE_MAX = 500_000_000
_REFERENCE_SIZE_MAX = 1_000_000
_REPLAY_COUNT = 8
_REPLAY_FAULTED = 2
_DELAY = 3 * REQUEST_NS
_FIXTURE_CLOCK_ERROR = 1_000_000  # both endpoints read the same host UTC clock
_SOURCE_ADDRESS = "198.18.0.1"
_RELAY_ADDRESS = "198.18.0.2"
_CURRENT_NETNS = Path("/proc/self/ns/net")
_NETNS_IOCTL_TYPE = 0xb703  # Linux NS_GET_NSTYPE
_CLONE_NEWNET = 0x40000000


def _identity(stat):
    return stat.st_dev, stat.st_ino


def isolated_network(namespace):
    """Read and validate the source namespace without changing the caller."""
    if not sys.platform.startswith("linux"):
        raise ValueError("source network namespace qualification requires Linux")
    import fcntl
    try:
        with namespace.open("rb") as fd:
            identity = _identity(os.fstat(fd.fileno()))
            if fcntl.ioctl(fd, _NETNS_IOCTL_TYPE) != _CLONE_NEWNET:
                raise ValueError("source network namespace has the wrong kernel type")
            if identity == _identity(_CURRENT_NETNS.stat()):
                raise ValueError("source network namespace is the observer namespace")
            return identity
    except OSError as error:
        raise ValueError(f"source network namespace is unavailable: {error}") from error


def load_recording(path: Path):
    with path.open("rb") as archive:
        if archive.seek(0, 2) > _CAPTURE_SIZE_MAX:
            raise ValueError("recording exceeds pinned input envelope")
        archive.seek(0)
        digest = sha256()
        for block in iter(lambda: archive.read(1024 * 1024), b""):
            digest.update(block)
        if digest.hexdigest() != _CAPTURE_HASH:
            raise ValueError("TUM-VIE mocap-desk2 archive SHA-256 mismatch")
        archive.seek(0)
        with tarfile.open(fileobj=archive, mode="r|gz") as bundle:
            for entry in bundle:
                if entry.name == "mocap_data.txt":
                    if not entry.isfile() or not 0 < entry.size <= _REFERENCE_SIZE_MAX:
                        raise ValueError("invalid optical reference member")
                    with bundle.extractfile(entry) as reference:
                        data = reference.read().decode("ascii")
                    break
            else:
                raise ValueError("no optical reference in pinned capture")
    result = []
    for index, row in enumerate(data.splitlines()):
        if row.startswith("#"):
            continue
        stamp, x, y, z, qx, qy, qz, qw = row.split()
        try:
            stamp_ns = int(Decimal(stamp) * 1000)
        except InvalidOperation as exc:
            raise ValueError("invalid recorded source time") from exc
        if result and stamp_ns <= result[-1].stamp_ros_ns:
            raise ValueError("recorded source time regressed")
        result.append(VerifiedPose("tum_vie_optical", stamp_ns, tuple(map(float, (x, y, z))),
                                   tuple(map(float, (qx, qy, qz, qw))), index, True))
        if len(result) == _REPLAY_COUNT + _REPLAY_FAULTED:
            return result
    raise ValueError("pinned reference has insufficient samples")


def _listen(address="127.0.0.1"):
    channel = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        channel.bind((address, 0))
    except BaseException:
        channel.close()
        raise
    channel.settimeout(.01)
    return channel


def _source(channel, controls, recording):
    mode, seq = "live", 0
    replay = iter(recording)

    def sample():
        nonlocal seq
        if mode == "replay":
            return Observation(next(replay), "replay")
        seq += 1
        now = time.time_ns()
        if mode == "stale":
            now -= _DELAY
        return Observation(VerifiedPose("transport_fixture", now, (1., 2., 3.),
                                       (0., 0., 0., 1.), seq, True), "live")

    channel.settimeout(.01)
    with channel, controls:
        source = PoseSource(channel, sample)
        while True:
            if controls.poll():
                mode = controls.recv()
                controls.send(mode)
                if mode == "stop":
                    return
            try:
                source.receive()
            except TimeoutError:
                continue


def _isolated_source(namespace, identity, controls, recording):
    import ctypes

    with namespace.open("rb") as fd:
        if _identity(os.fstat(fd.fileno())) != identity:
            raise RuntimeError("source network namespace changed before joining")
        setns = ctypes.CDLL(None, use_errno=True).setns
        setns.argtypes = (ctypes.c_int, ctypes.c_int)
        setns.restype = ctypes.c_int
        if setns(fd.fileno(), _CLONE_NEWNET):
            error = ctypes.get_errno()
            controls.send(("error", f"cannot enter source network namespace: {os.strerror(error)}"))
            return
    actual = _identity(_CURRENT_NETNS.stat())
    if actual != identity:
        raise RuntimeError("source did not enter its distinct network namespace")
    with _listen(_SOURCE_ADDRESS) as channel:
        controls.send(("ready", (channel.getsockname(), actual)))
        _source(channel, controls, recording)


def _relay(channel, source, controls):
    mode, pending, observer = "forward", None, None
    totals = Counter()
    channel.settimeout(.01)
    with channel, controls:
        while True:
            if controls.poll():
                mode = controls.recv()
                # Release only when routing has resumed, after both the
                # configured delay and the observer's confirmed timeout.
                if mode == "forward" and pending is not None:
                    if time.monotonic_ns() < pending[0]:
                        raise RuntimeError("test attempted to reconnect before the injected delay")
                    channel.sendto(pending[1], pending[2])
                    totals["delayed_datagrams_forwarded"] += 1
                    pending = None
                controls.send(dict(totals))
                if mode == "stop":
                    return
            try:
                payload, sender = channel.recvfrom(MAX_PAYLOAD + 1)
            except TimeoutError:
                continue
            if sender != source:
                observer = sender
                if mode == "disconnected":
                    totals["disconnected_requests"] += 1
                else:
                    channel.sendto(payload, source)
                continue
            if observer is None:
                continue
            if mode == "drop":
                totals["dropped_datagrams"] += 1
            elif mode == "delay" and pending is None:
                pending = (time.monotonic_ns() + _DELAY, payload, observer)
                totals["held_datagrams"] += 1
            elif mode == "corrupt":
                channel.sendto(payload[:-1] + bytes([payload[-1] ^ 1]), observer)
                totals["corrupted_datagrams"] += 1
            elif mode == "oversize":
                channel.sendto(payload + b"x" * MAX_PAYLOAD, observer)
                totals["oversized_datagrams"] += 1
            else:
                channel.sendto(payload, observer)


def _control(pipe, command):
    pipe.send(command)
    if not pipe.poll(3):
        raise RuntimeError(f"fault fixture did not acknowledge {command}")
    return pipe.recv()


def exercise_network(recording, *, source_namespace=None):
    if len(recording) < _REPLAY_COUNT + _REPLAY_FAULTED:
        raise ValueError("insufficient recorded poses")
    context = multiprocessing.get_context("spawn")
    identity = isolated_network(source_namespace) if source_namespace is not None else None
    source_binding = nullcontext() if identity is not None else _listen()
    with source_binding as source_socket, _listen(_RELAY_ADDRESS if identity is not None else "127.0.0.1") as relay_socket:
        controller, source_control = context.Pipe()
        relay_controller, relay_control = context.Pipe()
        if identity is not None:
            source = context.Process(target=_isolated_source,
                                     args=(source_namespace, identity, source_control, tuple(recording)))
        else:
            source = context.Process(target=_source, args=(source_socket, source_control, tuple(recording)))
        children = [source]
        try:
            source.start()
            if identity is not None:
                if not controller.poll(3):
                    raise RuntimeError("source network namespace did not acknowledge binding")
                status, detail = controller.recv()
                if status == "error":
                    raise RuntimeError(detail)
                if status != "ready" or detail[1] != identity or detail[0][0] != _SOURCE_ADDRESS:
                    raise RuntimeError("unexpected source namespace or route proof")
                endpoint = detail[0]
            else:
                endpoint = source_socket.getsockname()
            relay = context.Process(target=_relay, args=(relay_socket, endpoint, relay_control))
            children.append(relay)
            relay.start()
            source_control.close()
            relay_control.close()
            _control(controller, "live")
            _control(relay_controller, "forward")
            with PoseObserver(relay_socket.getsockname(), clock_error_ns=_FIXTURE_CLOCK_ERROR) as observer:
                outcomes = {}
                empty = {}

                def exchange(name):
                    start = time.monotonic_ns()
                    outcome = observer.observe()
                    outcomes[name] = {"kind": outcome.kind,
                                      "duration_ms": (time.monotonic_ns() - start) / 1e6}
                    empty[name] = observer.current() is None
                    return outcome

                exchange("initial")
                _control(relay_controller, "drop")
                exchange("drop")
                _control(relay_controller, "delay")
                exchange("delay")
                _control(relay_controller, "disconnected")
                exchange("disconnect_first")
                exchange("disconnect_second")
                # Wait until the delayed pre-disconnect response has actually
                # been released. It will be read before the fresh response.
                time.sleep(_DELAY / 1e9)
                stats = _control(relay_controller, "forward")
                exchange("recover")
                _control(controller, "stale")
                exchange("old_acquisition")
                _control(controller, "live")
                _control(relay_controller, "corrupt")
                exchange("corruption")
                _control(relay_controller, "oversize")
                exchange("resource_limit")
                _control(controller, "replay")
                _control(relay_controller, "drop")
                exchange("recorded_drop")
                _control(relay_controller, "delay")
                exchange("recorded_delay")
                time.sleep(_DELAY / 1e9)
                stats = _control(relay_controller, "forward")
                delivered, replay_labeled_live = [], 0
                for name in range(_REPLAY_COUNT):
                    result = exchange(f"recorded_{name}")
                    if result.kind == "replay":
                        delivered.append(result.observation.pose)
                    replay_labeled_live += result.kind == "live" or not empty[f"recorded_{name}"]
                _control(controller, "live")
                exchange("recover_after_replay")
                expected = dict(initial="live", drop="timeout", delay="timeout",
                                disconnect_first="timeout", disconnect_second="timeout",
                                recover="live", old_acquisition="stale-pose", corruption="invalid-packet",
                                resource_limit="invalid-packet", recover_after_replay="live",
                                recorded_drop="timeout", recorded_delay="timeout")
                checks = dict(
                    fault_counts=stats == dict(dropped_datagrams=2, held_datagrams=2,
                        disconnected_requests=2, delayed_datagrams_forwarded=2,
                        corrupted_datagrams=1, oversized_datagrams=1),
                    expected_outcomes=all(outcomes[k]["kind"] == v for k, v in expected.items()),
                    no_old_live=all(empty[k] for k, v in expected.items() if v != "live"),
                    old_response_rejected=observer.discarded_old_datagrams >= 2,
                    exact_recorded_values=delivered == list(recording[_REPLAY_FAULTED:_REPLAY_FAULTED + _REPLAY_COUNT]),
                    replay_not_live=replay_labeled_live == 0,
                )
                report = dict(passed=all(checks.values()), checks=checks, fault_datagrams=stats,
                    outcomes=outcomes, request_deadline_ms=REQUEST_NS / 1e6,
                    actual_transport="udp-ipv4-loopback", injected_delay_ms=_DELAY / 1e6,
                    process_ids=dict(observer=multiprocessing.current_process().pid,
                                     source=source.pid, relay=relay.pid),
                    timed_out_requests=sum(x["kind"] == "timeout" for x in outcomes.values()),
                    discarded_old_datagrams=observer.discarded_old_datagrams,
                    replay_poses_received=len(delivered), replay_marked_live=replay_labeled_live)
            if identity is not None:
                report.update(actual_transport="udp-ipv4-private-veth",
                              source_address=endpoint[0], relay_address=relay_socket.getsockname()[0],
                              source_network_namespace=identity,
                              observer_network_namespace=_identity(_CURRENT_NETNS.stat()),
                              independently_clocked_hosts=False)
            _control(controller, "stop")
            _control(relay_controller, "stop")
            for child in children:
                child.join(3)
                if child.exitcode != 0:
                    raise RuntimeError("network test subprocess did not close normally")
            return report
        finally:
            for child in children:
                if child.pid is not None:
                    if child.is_alive():
                        child.kill()
                    child.join(3)
            for connection in (controller, relay_controller, source_control, relay_control):
                connection.close()


def qualify(archive, *, source_namespace=None):
    return dict(exercise_network(load_recording(archive), source_namespace=source_namespace), input_archive_sha256=_CAPTURE_HASH,
                source="TUM-VIE mocap-desk2 publisher optical samples",
                live_control="synthetic host-clock samples; not captured hardware evidence")
