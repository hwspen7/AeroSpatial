"""Identify upstream notices distributed verbatim inside the visual package."""
from email.parser import BytesParser
import hashlib

ROLES = ("numpy", "opencv_python_headless", "psutil", "scipy")


def notices(package):
    runtime = package / "python/lib/python3.11"
    site = runtime / "site-packages"
    expected = [runtime / "LICENSE.txt", package / "share/aerospatial/LICENSE"]
    for role in ROLES:
        matches = list(site.glob(role + "-*.dist-info"))
        if len(matches) != 1:
            raise ValueError(f"expected one installed notice owner for {role}")
        metadata = matches[0] / "METADATA"
        licensed = BytesParser().parsebytes(metadata.read_bytes()).get_all("License-File", [])
        if not licensed:
            # Older core metadata did not carry a License-File header.
            # Read the original top-level LICENSE shipped by that wheel.
            licensed = sorted(path.name for path in matches[0].glob("LICENSE*") if path.is_file())
            if not licensed:
                raise ValueError(f"missing original wheel license inventory for {role}")
        for relative in licensed:
            candidates = [matches[0] / relative, matches[0] / "licenses" / relative]
            files = [path for path in candidates if path.is_file()
                     and path.resolve().is_relative_to(matches[0].resolve())]
            if len(files) != 1:
                raise ValueError(f"unexpected installed notices for {role}: {relative}")
            expected.append(files[0])
        if role == "opencv_python_headless":
            third_party = matches[0] / "LICENSE-3RD-PARTY.txt"
            text = third_party.read_text(encoding="utf-8")
            if not all(term in text for term in ("Apache License", "FFmpeg", "GNU LESSER GENERAL PUBLIC LICENSE")):
                raise ValueError("OpenCV wheel's redistributed component notices are incomplete")
    return {str(path.relative_to(package)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(expected)}
