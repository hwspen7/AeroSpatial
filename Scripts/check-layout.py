#!/usr/bin/env python3
"""Check bounded source hierarchy and portable build/path contracts."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import importlib.util
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CAP = 12
PUBLIC_ABI_CAP = 15


def tracked_files() -> list[str]:
    output = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    return [path.decode("utf-8") for path in output.split(b"\0") if path]


# Detect CJK ideographs, Kana, Hangul and Bopomofo without rejecting common
# scientific notation, mathematical symbols, or English typographic punctuation.
NON_ENGLISH_SCRIPT = re.compile(
    r"[\u1100-\u11ff\u2e80-\u2fff\u31c0-\u31ef"
    r"\u3040-\u318f\u31a0-\u31bf\u31f0-\u31ff"
    r"\u3400-\u4dbf\u4e00-\u9fff\ua960-\ua97f"
    r"\uac00-\ud7ff\uf900-\ufaff\uff66-\uff9f"
    r"\U0001aff0-\U0001b16f\U00020000-\U0002ffff"
    r"\U00030000-\U000323af]"
)


def english_language_issues(paths: list[str]) -> list[str]:
    issues: list[str] = []
    for name in paths:
        if NON_ENGLISH_SCRIPT.search(name):
            issues.append(f"Use English in tracked paths: {name!a}")
        content = (ROOT / name).read_bytes()
        encoding = "utf-8-sig"
        if content.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
            encoding = "utf-32"
        elif content.startswith((b"\xff\xfe", b"\xfe\xff")):
            encoding = "utf-16"
        elif b"\x00" in content:
            continue  # Not a Unicode text file.
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue  # Non-text assets are reviewed separately.
        for number, line in enumerate(text.splitlines(), 1):
            match = NON_ENGLISH_SCRIPT.search(line)
            if match:
                issues.append(
                    f"Use English in tracked text: {name!a}:{number} "
                    f"(U+{ord(match[0]):04X})"
                )
    return issues


def check() -> list[str]:
    paths = tracked_files()
    issues = english_language_issues(paths)
    files = set(paths)
    per_folder = Counter()
    for name in paths:
        parts = name.split("/")
        if len(parts) > 3:
            issues.append(f"Too many levels: {name}")
        per_folder["/".join(parts[:-1]) or "."] += 1

    for folder, count in sorted(per_folder.items()):
        maximum = PUBLIC_ABI_CAP if folder == "Kernel/include" else DEFAULT_CAP
        if count > maximum:
            issues.append(f"Overcrowded folder: {folder} has {count} files (limit {maximum})")

    cmake = (ROOT / "Kernel/CMakeLists.txt").read_text(encoding="utf-8")
    # Validate automatic source discovery, complete subsystem coverage,
    # duplicate test targets, and every tool without fixed file counts.
    source_dirs = set(re.findall(
        r'"\$\{NATIVE_ROOT\}/([A-Za-z]+)/\*\.cpp"', cmake))
    actual_sources = [
        path for path in paths
        if re.fullmatch(r"Kernel/[A-Za-z]+/[A-Za-z0-9_]+\.cpp", path)
        and not path.startswith("Kernel/Tools/")
    ]
    actual_dirs = {path.split("/")[1] for path in actual_sources}
    if not actual_sources or source_dirs != actual_dirs:
        issues.append(f"CMake native glob mismatch: declared {sorted(source_dirs)}, "
                      f"found {sorted(actual_dirs)}")
    if "file(GLOB NATIVE_SOURCES CONFIGURE_DEPENDS" not in cmake:
        issues.append("Native CMake must discover newly added sources")
    test_glob = '"${NATIVE_TEST_ROOT}/*/test_*.cpp"'
    if test_glob not in cmake or "file(GLOB NATIVE_TEST_SOURCES CONFIGURE_DEPENDS" not in cmake:
        issues.append("Native CMake must discover newly added tests")
    native_tests = [
        path for path in paths
        if re.fullmatch(r"NativeTests/[A-Za-z]+/test_[a-z0-9_]+\.cpp", path)
    ]
    for path in native_tests:
        if re.search(r"\bassert\s*\(", (ROOT / path).read_text(encoding="utf-8")):
            issues.append(f"Release-disabled assertion in {path}. Use REQUIRE.")
    test_names = [Path(path).stem for path in native_tests]
    if not native_tests or len(test_names) != len(set(test_names)):
        issues.append("No native tests or duplicate native test target names")
    if "NativeTests/Common/test_common.h" not in files:
        issues.append("Native test assertions header is missing")

    declared_tools = set(re.findall(
        r'aerospatial_add_tool\([\w-]+\s+([a-z_]+\.cpp)\)', cmake))
    if 'add_executable(aerospatial-fuzz "${NATIVE_ROOT}/Tools/fuzz_parsers.cpp")' in cmake:
        declared_tools.add("fuzz_parsers.cpp")
    actual_tools = {
        Path(path).name for path in paths
        if re.fullmatch(r"Kernel/Tools/[a-z_]+\.cpp", path)
    }
    if declared_tools != actual_tools:
        issues.append(f"Native tool registration mismatch: declared "
                      f"{sorted(declared_tools)}, found {sorted(actual_tools)}")

    root_package = ROOT / "aerospatial_tools"
    if not (ROOT / "pyproject.toml").is_file():
        issues.append("Root Python pyproject.toml is missing")
    if not (root_package / "__init__.py").is_file():
        issues.append("Python package initializer is missing")

    sys.path.insert(0, str(ROOT))
    for source in sorted(files):
        if not source.startswith("aerospatial_tools/") or source.count("/") != 2:
            continue
        if not source.endswith(".py") or source.endswith("/__init__.py"):
            continue
        name = Path(source).stem
        spec = importlib.util.find_spec(f"aerospatial_tools.{name}")
        if spec is None or not spec.origin or Path(spec.origin).resolve() != (ROOT / source).resolve():
            issues.append(f"Broken or shadowed compatibility import: aerospatial_tools.{name} ({source})")

    for path in paths:
        if not path.endswith(".md"):
            continue
        document = ROOT / path
        text = document.read_text(encoding="utf-8")
        for old in ("Toolkit/aerospatial_tools/", "Kernel/src/", "PYTHONPATH=Toolkit"):
            if old in text:
                issues.append(f"Stale reference in {path}: {old}")
        for ref in re.findall(r'\]\(([^)\s]+)\)', text):
            if ref.startswith(("https:", "http:", "mailto:", "data:", "#")):
                continue
            target = ref.split("#", 1)[0]
            if not target.endswith(".md"):
                continue
            resolved = (document.parent / target).resolve()
            if not resolved.is_file():
                issues.append(f"Broken local Markdown link: {path} -> {ref}")

    return issues


if __name__ == "__main__":
    findings = check()
    if findings:
        print("\n".join(f"ERROR: {finding}" for finding in findings), file=sys.stderr)
        raise SystemExit(1)
    print("Layout OK: shallow folders, dynamic C++ registration, Python imports, Markdown links and English text checks verified.")
