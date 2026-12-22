"""Offline DJI TXT intake using a separately installed, authorized decoder.

No flight data is sent by header inspection. Decryption requires owner authorization
and a DJI Open API credential. Raw bytes are preserved without assigning semantics.
"""
from __future__ import annotations

import argparse
import base64
import dataclasses
from datetime import date, datetime
from enum import Enum
from hashlib import sha256
import json
import math
import os
from pathlib import Path


def json_value(value):
    if isinstance(value, Enum):
        return {"enum": type(value).__name__, "name": value.name, "value": json_value(value.value)}
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {field.name: json_value(getattr(value, field.name)) for field in dataclasses.fields(value)}
    if isinstance(value, (bytes, bytearray)):
        return {"encoding": "base64", "data": base64.b64encode(value).decode("ascii")}
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (tuple, list)):
        return [json_value(item) for item in value]
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise ValueError("non-string mapping key")
        return {key: json_value(item) for key, item in value.items()}
    if isinstance(value, float) and not math.isfinite(value):
        return {"nonfinite_source_value": repr(value)}
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise TypeError("unsupported decoder field type: " + type(value).__name__)


def require_authorization(version, allow_request, api_key):
    if version >= 13 and (not allow_request or not api_key):
        raise PermissionError("encrypted flight record requires an authorized DJI Open API key request")


def build_payload(source, log, *, decode=False, allow_request=False, api_key=None):
    result = {
        "source_sha256": sha256(source).hexdigest(),
        "source_bytes": len(source),
        "format_version": log.version,
        "details": json_value(log.details),
        "decrypted": 0,
        "records": [],
        "frames": [],
        "timing_semantics": "decoder-reported source time; independent exposure and receipt times unavailable",
    }
    if not decode:
        return result
    require_authorization(log.version, allow_request, api_key)
    # The credential and retrieved decryption keys never form part of the export.
    keychains = log.fetch_keychains(api_key) if log.version >= 13 else None
    records = list(log.records(keychains))
    frames = list(log.frames(keychains))
    if not records or not frames:
        raise ValueError("decoder returned no usable source records or frames")
    result["records"] = [json_value(record) for record in records]
    result["frames"] = [json_value(frame) for frame in frames]
    result["decrypted"] = 1
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--decode", action="store_true")
    p.add_argument("--allow-dji-key-request", action="store_true")
    args = p.parse_args()
    # This is a research conversion tool, not an SDK runtime dependency.
    from pydjirecord import DJILog
    source = args.source.read_bytes()
    log = DJILog.from_bytes(source)
    result = build_payload(source, log, decode=args.decode,
                           allow_request=args.allow_dji_key_request,
                           api_key=os.environ.get("DJI_API_KEY"))
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(result, out, allow_nan=False)
        out.write("\n")
    print(json.dumps({"format_version": result["format_version"], "decrypted": result["decrypted"],
                      "records": len(result["records"]), "frames": len(result["frames"]),
                      "source_bytes": result["source_bytes"]}))


if __name__ == "__main__":
    main()
