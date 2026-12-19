"""Bounded request/response pose transport on a host-authorized IPv4 network.

This transport assumes trusted peers and an independently established UTC
error bound. CRC detects accidental damage; it does not authenticate a peer.
Use a private network or a host-provided authenticated tunnel.
"""
from __future__ import annotations

from dataclasses import dataclass
import errno
import json
from secrets import token_hex
import socket
import time
from time import monotonic_ns as _monotonic_ns
from typing import Callable
import zlib

from aerospatial_tools.Algorithms.sdk_contract import VerifiedPose

MAX_PAYLOAD = 1_200
REQUEST_NS = 50_000_000
LIVE_NS = 2 * REQUEST_NS
MAX_CLOCK_ERROR_NS = LIVE_NS // 10


def _valid_nonce(value):
    return (type(value) is str and len(value) == 32
            and all(c in "0123456789abcdef" for c in value))


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate datagram field")
    return fields


def _pack(fields):
    body = json.dumps(fields, separators=(",", ":"), allow_nan=False).encode("ascii")
    frame = body + zlib.crc32(body).to_bytes(4, "big")
    if len(frame) > MAX_PAYLOAD:
        raise ValueError("oversized datagram")
    return frame


def decode_packet(frame):
    if not 4 < len(frame) <= MAX_PAYLOAD:
        raise ValueError("invalid datagram size")
    body, check = frame[:-4], frame[-4:]
    if zlib.crc32(body) != int.from_bytes(check, "big"):
        raise ValueError("damaged datagram")
    try:
        fields = json.loads(body.decode("ascii"), object_pairs_hook=_unique_fields)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("invalid datagram encoding") from exc
    if type(fields) is not dict or not _valid_nonce(fields.get("request")):
        raise ValueError("invalid request identifier")
    return fields


@dataclass(frozen=True)
class Observation:
    pose: VerifiedPose
    mode: str

    def __post_init__(self):
        if not isinstance(self.pose, VerifiedPose) or self.mode not in ("live", "replay"):
            raise ValueError("invalid calibrated observation or mode")


@dataclass(frozen=True)
class PoseResult:
    kind: str
    observation: Observation | None = None


def request_packet(nonce):
    if not _valid_nonce(nonce):
        raise ValueError("invalid request identifier")
    return _pack({"request": nonce})


def response_packet(nonce, observation: Observation):
    if not _valid_nonce(nonce):
        raise ValueError("invalid request identifier")
    pose = observation.pose
    return _pack(dict(request=nonce, mode=observation.mode, frame=pose.frame_id,
                      acquisition_ns=pose.stamp_ros_ns, trace=pose.source_trace_id,
                      xyz=pose.position_xyz_m, xyzw=pose.quaternion_xyzw))


class PoseSource:
    """Bounded single-datagram server; source callback supplies acquisition time."""

    def __init__(self, channel: socket.socket, sample: Callable[[], Observation | None]):
        self.channel = channel
        self.sample = sample

    def receive(self):
        """Handle at most one request. No pose is sent for invalid input."""
        try:
            request, address = self.channel.recvfrom(MAX_PAYLOAD + 1)
        except OSError as exc:
            if exc.errno == errno.EMSGSIZE or getattr(exc, "winerror", None) == 10040:
                return False
            raise
        try:
            value = decode_packet(request)
        except ValueError:
            return False
        if set(value) != {"request"}:
            return False
        result = self.sample()
        if result is None:
            return False
        self.channel.sendto(response_packet(value["request"], result), address)
        return True


class PoseObserver:
    """No pose survives timeout/error, replay mode or expiration as current."""

    def __init__(self, endpoint, *, clock_error_ns=None):
        if (clock_error_ns is not None and (type(clock_error_ns) is not int
                                           or not 0 <= clock_error_ns <= MAX_CLOCK_ERROR_NS)):
            raise ValueError("invalid pairwise clock-error bound")
        self._clock_error_ns = clock_error_ns
        self._channel = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self._channel.connect(endpoint)
        except BaseException:
            self._channel.close()
            raise
        self._last_stamp = -1
        self._current = None
        self._expires_monotonic = 0
        self.discarded_old_datagrams = 0

    def close(self):
        self.invalidate()
        self._channel.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def invalidate(self):
        self._current = None
        self._expires_monotonic = 0

    def current(self, now_ns=None):
        if self._current is not None:
            now_ns = time.time_ns() if now_ns is None else now_ns
            stamp = self._current.pose.stamp_ros_ns
            if (_monotonic_ns() > self._expires_monotonic
                or not -self._clock_error_ns <= now_ns - stamp <= LIVE_NS - self._clock_error_ns):
                self.invalidate()
        return self._current

    def accept(self, data, nonce, now_ns):
        received = _monotonic_ns()
        self.invalidate()
        try:
            fields = decode_packet(data)
            if fields["request"] != nonce:
                self.discarded_old_datagrams += 1
                return PoseResult("mismatched-response")
            if set(fields) != {"request", "mode", "frame", "acquisition_ns", "trace", "xyz", "xyzw"}:
                raise ValueError("invalid pose fields")
            for key in ("xyz", "xyzw"):
                if type(fields[key]) is not list or any(type(x) not in (int, float) for x in fields[key]):
                    raise ValueError("invalid pose coordinate encoding")
            observation = Observation(VerifiedPose(
                fields["frame"], fields["acquisition_ns"], tuple(fields["xyz"]), tuple(fields["xyzw"]),
                fields["trace"], True), fields["mode"])
        except (ValueError, TypeError, OverflowError):
            return PoseResult("invalid-packet")
        if observation.mode == "replay":
            return PoseResult("replay", observation)
        if self._clock_error_ns is None:
            return PoseResult("unverified-clock")
        stamp = observation.pose.stamp_ros_ns
        delay = now_ns - stamp
        if not -self._clock_error_ns <= delay <= LIVE_NS - self._clock_error_ns:
            return PoseResult("stale-pose")
        if stamp <= self._last_stamp:
            return PoseResult("old-pose")
        expires = received + (LIVE_NS - self._clock_error_ns - delay)
        if _monotonic_ns() > expires:
            return PoseResult("stale-pose")
        self._last_stamp = stamp
        self._current = observation
        self._expires_monotonic = expires
        return PoseResult("live", observation)

    def observe(self):
        nonce = token_hex(16)
        deadline = _monotonic_ns() + REQUEST_NS
        try:
            self._channel.settimeout(REQUEST_NS / 1e9)
            self._channel.send(request_packet(nonce))
            while (remaining := deadline - _monotonic_ns()) > 0:
                self._channel.settimeout(remaining / 1e9)
                data = self._channel.recv(MAX_PAYLOAD + 1)
                if _monotonic_ns() > deadline:
                    break
                result = self.accept(data, nonce, time.time_ns())
                if result.kind != "mismatched-response":
                    return result
        except TimeoutError:
            pass
        except OSError as exc:
            self.invalidate()
            if exc.errno == errno.EMSGSIZE or getattr(exc, "winerror", None) == 10040:
                return PoseResult("invalid-packet")
            return PoseResult("disconnected")
        self.invalidate()
        return PoseResult("timeout")
