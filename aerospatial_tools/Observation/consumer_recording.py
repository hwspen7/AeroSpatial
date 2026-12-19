"""Capture manifests and replay qualification for passive host observations."""
import argparse
from contextlib import contextmanager
from dataclasses import asdict
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile

from aerospatial_tools.video_source import VideoFileSource
from aerospatial_tools.bus_events import MAX_LINE
from aerospatial_tools.Geometry.site_geodesy import GeodeticPoint, LocalSite
from .consumer_camera import PassiveCameraEngine
from .consumer_fusion import ConsumerFusion, ObservationModel, SECOND, Telemetry, _clock, _real
from .moving_mount import MovingMount

_FIELDS = {
    "telemetry": ({"epoch", "sequence", "receipt_ns"}, {"horizontal_m", "altitude_m", "heading_rad", "velocity_mps"}),
    "mount": ({"epoch", "receipt_ns", "angles_rad"}, set()),
    "frame": ({"index", "receipt_ns"}, set()),
    "disconnect": ({"epoch", "receipt_ns"}, set()),
    "anchor": ({"world_from_camera", "receipt_ns"}, set()),
}


def _pairs(pairs):
    output = {}
    for key, value in pairs:
        if key in output:
            raise ValueError("duplicate observation field")
        output[key] = value
    return output


def _parse(data):
    def bad(_):
        raise ValueError("invalid observation number")
    return json.loads(data, object_pairs_hook=_pairs, parse_constant=bad)


def _emit(obj):
    return json.dumps(obj, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n"


def _digest(path):
    h = hashlib.sha256()
    with path.open("rb") as file:
        while (block := file.read(1024*1024)):
            h.update(block)
    return h.hexdigest()


@contextmanager
def _new_file(path):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, encoding="utf-8", mode="w",
                                      newline="\n", delete=False) as temp:
        staged = Path(temp.name)
        try:
            yield temp
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            os.link(staged, path)
        finally:
            if not temp.closed:
                temp.close()
            staged.unlink(missing_ok=True)


def _events(source):
    count = 0
    frame = 0
    frontier = 0
    for line in iter(lambda: source.readline(MAX_LINE+1), ""):
        count += 1
        if len(line) > MAX_LINE or not line.endswith("\n"):
            raise ValueError(f"invalid record boundary at line {count}")
        item = _parse(line)
        if not isinstance(item, dict) or item.get("kind") not in _FIELDS:
            raise ValueError(f"unknown observation kind at line {count}")
        kind = item["kind"]
        needed, extra = _FIELDS[kind]
        fields = set(item)-{"kind"}
        if not needed <= fields <= needed | extra or not _clock(item["receipt_ns"]):
            raise ValueError(f"invalid observation fields at line {count}")
        if kind != "mount":
            if item["receipt_ns"] < frontier:
                raise ValueError(f"callback clock regressed at line {count}")
            frontier = item["receipt_ns"]
        if kind == "frame":
            if type(item["index"]) is not int or item["index"] != frame:
                raise ValueError(f"invalid decoded frame order at line {count}")
            frame += 1
        yield kind, {k:v for k,v in item.items() if k != "kind"}
    if frame == 0:
        raise ValueError("capture contains no decoded frame receipt records")


class DJIInput:
    """Convert a passive SDK snapshot to ENU without treating height as GNSS altitude."""

    def __init__(self, *, latitude=None, longitude=None, altitude_offset_m=None, mount_signs,
                 site=None, takeoff=None):
        if (not isinstance(mount_signs, (list, tuple)) or len(mount_signs) != 3
                or any(type(s) is not int or s not in (-1, 1) for s in mount_signs)):
            raise ValueError("explicit mount signs are required")
        self.geographic_site = None
        if site is None and takeoff is None:
            if (not _real(latitude) or not _real(longitude) or not -90 < latitude < 90
                    or not -180 <= longitude <= 180 or not _real(altitude_offset_m)):
                raise ValueError("legacy ENU origin and takeoff height offset are required")
            # Preserve the legacy horizontal shell and independent local
            # offset, which do not establish a surveyed geographic site.
            self._site = LocalSite(GeodeticPoint(latitude, longitude, 0.), "legacy-telemetry-site")
            self._altitude_offset = altitude_offset_m
        else:
            if (not isinstance(site, LocalSite) or not isinstance(takeoff, GeodeticPoint)
                    or any(x is not None for x in (latitude, longitude, altitude_offset_m))):
                raise ValueError("surveyed mode requires an explicit site and takeoff point only")
            self.geographic_site = self._site = site
            self._altitude_offset = site.to_enu(takeoff)[2]
        self._mount_signs = tuple(mount_signs)
        self._mount_frontier = None

    def convert(self, value, *, epoch, sequence):
        if (not isinstance(value, dict) or value.get("source") != "dji" or value.get("connected") is not True
                or type(epoch) is not int or epoch < 0 or type(sequence) is not int or sequence < 0
                or not _real(value.get("uptime"))):
            raise ValueError("invalid connected DJI fused snapshot")
        stamp = round(value["uptime"]*SECOND)
        if not _clock(stamp):
            raise ValueError("invalid DJI fused receipt clock")
        telemetry = dict(kind="telemetry", epoch=epoch, sequence=sequence, receipt_ns=stamp)
        altitude = value.get("altitudeMeters")
        if altitude is not None:
            if not _real(altitude) or not _real(altitude + self._altitude_offset):
                raise ValueError("invalid relative altitude")
            telemetry["altitude_m"] = altitude + self._altitude_offset
        position = value.get("position")
        if position is not None:
            if not isinstance(position, dict):
                raise ValueError("invalid geodetic telemetry")
            local_up = telemetry.get("altitude_m") if self.geographic_site is not None else None
            telemetry["horizontal_m"] = list(self._site.horizontal_enu(
                position.get("latitude"), position.get("longitude"), up_m=local_up))
        if value.get("headingDegrees") is not None:
            angle = value["headingDegrees"]
            if not _real(angle):
                raise ValueError("invalid compass heading")
            telemetry["heading_rad"] = math.remainder(math.pi/2-math.radians(angle),2*math.pi)
        if value.get("velocityENU") is not None:
            v = [value["velocityENU"].get(axis) for axis in ("east","north","up")]
            if not all(map(_real,v)):
                raise ValueError("invalid fused ENU velocity")
            telemetry["velocity_mps"] = v
        mount = None
        if _real(value.get("gimbalUptime")) and value.get("gimbalAttitudeDegrees") is not None:
            angle_stamp = round(value["gimbalUptime"]*SECOND)
            angles = [value["gimbalAttitudeDegrees"].get(axis) for axis in ("roll","pitch","yaw")]
            if not _clock(angle_stamp) or angle_stamp > stamp or not all(_real(a) and abs(a) <= 180 for a in angles):
                raise ValueError("invalid mount callback")
            old = self._mount_frontier
            if old is not None and (epoch < old[0] or (epoch == old[0] and angle_stamp < old[1])):
                raise ValueError("stale mount callback")
            if old != (epoch, angle_stamp):
                mount = dict(kind="mount", epoch=epoch, receipt_ns=angle_stamp,
                             angles_rad=[math.radians(a*sign) for a,sign in zip(angles,self._mount_signs)])
                self._mount_frontier = (epoch, angle_stamp)
        return telemetry, mount


def capture_manifest(source, events_path, video):
    video = Path(video)
    manifest = dict(video_sha256=_digest(video), records=0, frames=0)
    with _new_file(events_path) as out:
        for kind, row in _events(source):
            out.write(_emit(dict(kind=kind, **row)))
            manifest["records"] += 1
            manifest["frames"] += kind == "frame"
    manifest["events_sha256"] = _digest(Path(events_path))
    return manifest


def qualify(config, events, video, output, manifest):
    if (_digest(Path(events)) != manifest.get("events_sha256")
            or _digest(Path(video)) != manifest.get("video_sha256")):
        raise ValueError("recording bytes do not match manifest")
    with Path(config).open(encoding="utf-8") as file:
        cfg = _parse(file.read(MAX_LINE+1))
    epoch = cfg["epoch"]
    model = ObservationModel(**cfg.get("observation_model", {}))
    fusion = ConsumerFusion(cfg["first_receipt_ns"], epoch=epoch, model=model)
    mount = MovingMount(epoch=epoch, body_from_mount=cfg["body_from_mount"],
                        mount_from_camera=cfg["mount_from_camera"], fixed=cfg["fixed_mount"],
                        **cfg.get("mount_model", {}))
    place_config = {name: cfg[name] for name in ("place_calibration_id", "place_keyframe_interval_ns")
                    if name in cfg}
    engine = PassiveCameraEngine(cfg["intrinsics"], fusion, mount, cfg["world_from_camera"],
                                 **place_config)
    report = dict(frames=0, records=0, exposure_verified_frames=0, hardware_attested=False,
                  evidence_kind="passive-host-replay", dispositions={})
    frames = VideoFileSource(video).frames()
    try:
        with Path(events).open(encoding="utf-8") as source, _new_file(output) as out:
            for kind,row in _events(source):
                if kind == "mount":
                    disposition = "mount-accepted" if mount.push(**row) else "mount-refused"
                elif kind == "telemetry":
                    disposition = engine.telemetry(Telemetry(**row), row["receipt_ns"]).reason
                elif kind == "disconnect":
                    engine.disconnect(row["epoch"], row["receipt_ns"])
                    disposition = "disconnected"
                elif kind == "anchor":
                    engine.enroll_visual_anchor(row["world_from_camera"])
                    disposition = "anchor-enrolled"
                else:
                    f = next(frames, None)
                    if not f or f.index != row["index"]:
                        raise ValueError("decoded video and callback frame receipts differ")
                    observed = engine.frame(f.image, row["receipt_ns"])
                    record = asdict(observed)
                    if observed.place is None:
                        record.pop("place")
                    else:
                        places = report.setdefault("place_dispositions", {})
                        place_status = observed.place["status"]
                        places[place_status] = places.get(place_status, 0)+1
                    out.write(_emit(record))
                    report["frames"] += 1
                    report["exposure_verified_frames"] += observed.hardware_exposure_verified
                    disposition = observed.visual
                report["records"] += 1
                counts = report["dispositions"]
                counts[disposition] = counts.get(disposition, 0) + 1
            if (next(frames, None) is not None or report["frames"] != manifest.get("frames")
                    or report["records"] != manifest.get("records")):
                raise ValueError("decoded data and recording manifest differ")
    finally:
        frames.close()
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="command", required=True)
    for name in ("capture","qualify"):
        sub = cli.add_parser(name)
        for arg in ("events","video","manifest"):
            sub.add_argument("--"+arg, type=Path, required=True)
        if name == "qualify":
            sub.add_argument("--config",type=Path,required=True)
            sub.add_argument("--output",type=Path,required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "capture":
            if args.manifest.exists():
                raise FileExistsError(args.manifest)
            report = capture_manifest(sys.stdin,args.events,args.video)
            with _new_file(args.manifest) as file:
                file.write(_emit(report))
        else:
            report = qualify(args.config,args.events,args.video,args.output,
                             _parse(args.manifest.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, OverflowError) as error:
        print(f"Capture or replay rejected: {error}",file=sys.stderr)
        return 1
    print(_emit(report),end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
