"""Execute the frozen capability card without an arbitrary shell runner."""
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

CARD = Path("engine-capability-scorecard.json")
CATEGORIES = (("Runtime architecture", 15), ("Fusion and telemetry observations", 20),
              ("Visual frontend and degradation", 20), ("Backend optimization and loop closure", 15),
              ("Mapping and geospatial alignment", 15), ("Calibration and time offset", 10),
              ("Robustness and graceful degradation", 5))
FROZEN_ROWS = (11, 7, 14, 10, 12, 8, 7)
BASELINE_SHA256 = "f9330e13a6e2e72d673c510139ee33d968fbdfc5403ce5ee68fb63b426353f0c"
ENTRY = ("-m", "aerospatial_tools.Validation.audit_gate")
SUITE = "ToolkitTests.Observation.test_consumer_observations.ConsumerObservationTests."
MUTATION_FILES = {
    "platform-fused-as-raw": (
        "platform-boundary.json", "README.md",
        "Observation/Video/VideoPacketPublisher.swift",
    ),
}
MUTATIONS = {
    "worker-stale-receipt": (
        "HostIO.visual_worker", "if self.last_stamp is not None and stamp <= self.last_stamp:",
        "if False:",
        "ToolkitTests.EngineHost.test_visual_sdk.VisualSDKTests.test_stale_admission_is_distinct_and_keeps_last_pose"),

    "platform-fused-as-raw": (
        "Governance.platform_claims",
        "or table != [list(row) for row in _ROWS]):", "or False):",
        "ToolkitTests.Governance.test_platform_claims.PlatformClaimsTests.test_a_fused_gps_value_cannot_be_claimed_as_raw_gnss"),

    "telemetry-innovation": ("consumer_fusion", "INNOVATION_SIGMA = 3",
                             'INNOVATION_SIGMA = float("inf")', "test_telemetry_delay_stale_duplicate_corrupt_and_jump"),
    "telemetry-clock": ("consumer_fusion", "effective_ns = sample.receipt_ns - round(m.delay_s * SECOND)",
                        "effective_ns = sample.receipt_ns", "test_telemetry_delay_stale_duplicate_corrupt_and_jump"),
    "telemetry-order": ("consumer_fusion", "sample.sequence <= self._sequence or",
                        "False or", "test_telemetry_delay_stale_duplicate_corrupt_and_jump"),
    "clock-excitation": ("callback_alignment", "if np.sqrt(np.mean(y*y)) <= NOISE:",
                         "if False:", "test_offset_step_flat_and_timeout"),
    "clock-confidence": ("callback_alignment", "if np.min(objectives[outer])-objectives[best] <= CHI_SQUARE:",
                          "if False:", "test_offset_step_flat_and_timeout"),
    "clock-discontinuity": ("callback_alignment",
                            "if self._last is not None and any(abs(current-prior) >= PERIOD\n"
                            "                                          for prior in (self._last, *recent)):",
                            "if False:", "test_offset_step_flat_and_timeout"),
    "mount-staleness": ("moving_mount", "if last-first > MAX_BRACKET_NS or now_ns-(first+self._delay) > MAX_AGE_NS:",
                         "if now_ns-(first+self._delay) > MAX_AGE_NS:",
                         "test_mount_delay_missing_stale_corrupt_and_epoch"),
    "mount-calibration": ("moving_mount", "body_from_camera = self._body_from_mount @ relative @ self._mount_from_camera",
                           "body_from_camera = relative", "test_moving_mount_changes_solved_body_heading"),
    "mount-uncertainty": ("moving_mount", "if sigma > self._maximum_sigma:", "if False:",
                           "test_mount_delay_missing_stale_corrupt_and_epoch"),
    "ground-reference-certification": ("ground_scale",
                            'if h.plane_certified is not True or not isinstance(h.datum, str) or not h.datum.strip():',
                            'if not isinstance(h.datum, str) or not h.datum.strip():',
                            "ToolkitTests.Observation.test_ground_scale.GroundScaleTests.test_missing_or_uncertified_ground_reference_and_orientation"),
    "rolling-scan-direction": ("rolling_shutter", "line_offsets = -line_offsets",
                               "line_offsets = line_offsets",
                               "ToolkitTests.Observation.test_rolling_shutter.RollingShutterTests.test_scan_directions_correct_projected_scene"),
    "rolling-residual-budget": ("rolling_shutter", "if not math.isfinite(bound) or bound > max_residual_px:",
                                "if not math.isfinite(bound):",
                                "ToolkitTests.Observation.test_rolling_shutter.RollingShutterTests.test_translation_bound_and_budget_refusal"),
    "loop-repetitive-appearance": (
        "VisualFrontend.place_recognition", "if first.repetitive or second.repetitive:", "if False:",
        "ToolkitTests.LoopClosure.test_place_recognition.AppearanceRecognitionTests.test_farmland_water_and_roof_aliases_have_no_false_accepts"),
    "loop-permuted-geometry": (
        "VisualFrontend.place_recognition",
        "            err = _epipolar_errors(a[train], b[train], a, b, first.intrinsics)",
        "            err = np.zeros(len(a), dtype=np.float64)",
        "ToolkitTests.LoopClosure.test_place_recognition.AppearanceRecognitionTests.test_independent_holdout_rejects_incoherent_permutation"),
    "loop-counterfeit-proof": (
        "Tracking.global_loop", "if not LoopClosureValidator().accept(measured, probe):", "if False:",
        "ToolkitTests.LoopClosure.test_global_loop.GlobalLoopTests.test_fake_and_replayed_geometry_do_not_commit"),
    "loop-retained-revocation": (
        "Tracking.global_loop", "row.update(active=False, contradiction=evidence,",
        "row.update(active=True, contradiction=evidence,",
        "ToolkitTests.LoopClosure.test_global_loop.GlobalLoopTests.test_accepted_loop_moves_trajectory_and_map_then_revokes_exactly_after_reopen"),
}
ROW = re.compile(r"\| ([a-z][a-z-]+) \| `audit-gate ([^`]+)` \| ([^|]+) \|")
SUCCESS = re.compile(r"exit 0; passed=true; run=([1-9][0-9]*); skipped=0")
MUTANT_SUCCESS = "exit 0; baseline_passed=true; mutant_red=true; failures>=1"


@dataclass(frozen=True)
class Gate:
    name: str
    command: tuple
    mutation: bool
    count: int


@dataclass(frozen=True)
class Category:
    name: str
    weight: int
    gates: tuple[Gate, ...]


def _card_lines(path):
    card = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(card, dict) or set(card) != {"schema", "categories"}
            or card["schema"] != "aerospatial.capability-scorecard/1"
            or not isinstance(card["categories"], list) or len(card["categories"]) != len(CATEGORIES)):
        raise ValueError("invalid capability card schema")
    for category in card["categories"]:
        if (not isinstance(category, dict) or set(category) != {"name", "weight", "gates"}
                or type(category["name"]) is not str or type(category["weight"]) is not int
                or not isinstance(category["gates"], list)):
            raise ValueError("invalid capability category")
        yield f"## {category['name']} ({category['weight']})"
        for gate in category["gates"]:
            if (not isinstance(gate, dict) or set(gate) != {"name", "command", "expected"}
                    or any(type(value) is not str or "\n" in value or "\r" in value for value in gate.values())):
                raise ValueError("invalid capability gate")
            # Preserve the exact historical row identity used by the frozen digest.
            line = f"| {gate['name']} | `audit-gate {gate['command']}` | {gate['expected']} |"
            if not ROW.fullmatch(line):
                raise ValueError("invalid capability gate")
            yield line


def load_card(path):
    categories = []
    first_rows = []
    known = set()
    for name, weight in CATEGORIES:
        categories.append((name, weight, []))
    active = None
    entered = 0
    for line in _card_lines(path):
        if line.startswith("## "):
            if entered < len(categories):
                name, weight, _ = categories[entered]
                if line != f"## {name} ({weight})":
                    raise ValueError("category or weighting changed")
                active = entered
                entered += 1
            else:
                active = None
            continue
        match = ROW.fullmatch(line)
        if not match or active is None:
            continue
        name, command, output = match.groups()
        if name in known:
            raise ValueError("duplicate capability gate")
        known.add(name)
        argv = tuple(shlex.split(command))
        if argv[:1] == ("capability-mutation",):
            if len(argv) != 2 or argv[1] not in MUTATIONS or output != MUTANT_SUCCESS:
                raise ValueError("invalid controlled mutation")
            gate = Gate(name, argv, True, 1)
        else:
            result = SUCCESS.fullmatch(output)
            if not result or not argv or argv[0] in ("capability-score", "capability-mutation"):
                raise ValueError("invalid scored suite")
            from aerospatial_tools.Validation.audit_gate import _CONTRACTS
            count = int(result.group(1))
            if (argv[0] == "strict-tests" and
                (len(argv) != 4 or argv[1:3] != ("--expected-count", str(count))
                 or not re.fullmatch(r"ToolkitTests(?:\.[A-Za-z_][A-Za-z0-9_]*)+", argv[3]))):
                raise ValueError("invalid strict suite invocation")
            named = (*_CONTRACTS, "aerial-video-robustness", "installed-visual-sdk")
            if argv[0] != "strict-tests" and (len(argv) != 1 or argv[0] not in named):
                raise ValueError("capability command is outside the allowed test runners")
            gate = Gate(name, argv, False, count)
        slots = categories[active][2]
        if len(slots) < FROZEN_ROWS[active]:
            first_rows.append(line)
        slots.append(gate)
    if len(first_rows) != sum(FROZEN_ROWS) or hashlib.sha256("\n".join(first_rows).encode()).hexdigest() != BASELINE_SHA256:
        raise ValueError("frozen baseline rows changed")
    total = sum(len(c[2]) for c in categories)
    if 5*sum(g.mutation for _, _, gates in categories for g in gates) < total:
        raise ValueError("source faults must cover at least one fifth of the capability gates")
    return tuple(Category(n, w, tuple(g)) for n, w, g in categories)


def _run(root, argv, timeout=180):
    try:
        result = subprocess.run([sys.executable, *ENTRY, *argv], cwd=root,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
                                errors="replace", timeout=timeout,
                                env=dict(os.environ, PYTHONPATH=str(root), PYTHONDONTWRITEBYTECODE="1"))
    except (OSError, subprocess.TimeoutExpired) as error:
        return -1, {}, str(error)
    if result.stderr:
        sys.stderr.write(result.stderr)
    for line in reversed(result.stdout.splitlines()):
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                return result.returncode, obj, ""
        except ValueError:
            pass
    return result.returncode, {}, "no JSON result"


def _passes(status, result, count):
    return (status == 0 and result.get("passed") is True
            and result.get("run") == result.get("discovered") == result.get("expected") == count
            and all(result.get(k) == 0 for k in ("failures", "errors", "skipped", "expected_failures")))


def rejects_mutant(status, result):
    return (status == 1 and result.get("passed") is False
            and result.get("run") == result.get("discovered") == result.get("expected") == 1
            and result.get("failures", 0) >= 1
            and all(result.get(k) == 0 for k in ("errors", "skipped", "expected_failures")))


def mutation_source(root, module):
    package, dot, filename = module.partition(".")
    return root/"aerospatial_tools"/(package if dot else "Observation")/((filename if dot else package)+".py")


def mutate(root, name):
    module, original, changed, test = MUTATIONS[name]
    test_name = test if test.startswith("ToolkitTests.") else SUITE+test
    argv = ("strict-tests", "--expected-count", "1", test_name)
    status, baseline, error = _run(root, argv)
    green = _passes(status, baseline, 1)
    evidence = dict(mutation=name, module=module, injection={"from": original, "to": changed},
                    baseline_passed=green, mutant_red=False, failures=0, baseline=baseline)
    if not green:
        return {**evidence, "error": error or "baseline failed"}
    with tempfile.TemporaryDirectory(prefix="aero-engine-fault-") as workspace:
        clone = Path(workspace)
        # Only the source packages needed by the exact assertion are copied.
        for folder in ("aerospatial_tools", "ToolkitTests", "Kernel", "Fixtures"):
            shutil.copytree(root/folder, clone/folder, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for relative in MUTATION_FILES.get(name, ()):
            destination = clone / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / relative, destination)
        file = mutation_source(clone, module)
        source = file.read_text(encoding="utf-8")
        if source.count(original) != 1:
            return {**evidence, "error": "fault no longer selects exactly one statement"}
        file.write_text(source.replace(original, changed), encoding="utf-8")
        status, results, error = _run(clone, argv)
        red = rejects_mutant(status, results)
        return {**evidence, "mutant_red": red, "failures": results.get("failures", 0),
                "mutant": results, "error": error or None}


def score(root):
    categories = []
    total = Fraction(0)
    for category in load_card(root/CARD):
        gates = []
        for gate in category.gates:
            if gate.mutation:
                outcome = mutate(root, gate.command[1])
                passed = outcome["baseline_passed"] and outcome["mutant_red"]
            else:
                status, outcome, error = _run(root, gate.command,
                                               timeout=420 if gate.command == ("installed-visual-sdk",) else 180)
                passed = _passes(status, outcome, gate.count)
                outcome = dict(exit_code=status, result=outcome, error=error or None)
            gates.append(dict(gate=gate.name, status=int(passed), evidence=outcome))
        earned = sum(g["status"] for g in gates)
        subtotal = Fraction(category.weight*earned, len(gates))
        total += subtotal
        categories.append(dict(category=category.name, weight=category.weight,
                               passed=earned, total=len(gates), score=round(float(subtotal), 6), gates=gates))
    return dict(total_score=round(float(total), 6), maximum=100,
                passed=total == 100, categories=categories)
