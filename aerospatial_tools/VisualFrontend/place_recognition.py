"""Passive appearance retrieval with independent image and metric verification.

Input images are rectified. Optional depth is independently scaled camera-z
in metres; neither mono appearance nor callback receipt supplies that scale.
This index stores bounded, compact features, never raw frames.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import json
import math
from threading import RLock
from time import perf_counter_ns

import cv2
import numpy as np

from aerospatial_tools.Mapping.metric_slam import _register
from aerospatial_tools.Observation.consumer_fusion import MAX_AGE_NS, _clock
from aerospatial_tools.VisualFrontend.aerial_frontend import (
    COLUMNS, MAX_FEATURES, MAX_PIXELS, MIN_CELLS, MIN_INLIERS, PLANAR_SUPPORT, REPROJECTION_PX,
    _cells, _gray, _spatial_count,
)
from aerospatial_tools.visual_geometry import _camera_matrix

MAX_RECORDS = 1000
MAX_CANDIDATES = 8
SLOT_BITS = (MAX_RECORDS - 1).bit_length()
SLOT_MASK = (1 << SLOT_BITS) - 1
MIN_HOLDOUT = 8
MIN_RATIO = .65
RATIO = .72
MIN_SEPARATION = 10
MAX_TIMING_MS = 25.
METRIC_TOLERANCE_M = .03


@dataclass(frozen=True)
class PlaceFrame:
    frame_id: str
    sequence: int
    epoch: int
    receipt_ns: int
    calibration_id: str
    image: object
    intrinsics: object
    depth_m: object | None = None
    capture_time_uncertainty_ms: float | None = None
    position_std_m: float | None = None
    angle_std_rad: float | None = None


@dataclass(frozen=True)
class PlaceEvidence:
    first_frame: str
    second_frame: str
    first_sequence: int
    second_sequence: int
    epoch: int
    calibration_id: str
    first_digest: str
    second_digest: str
    correspondences: tuple
    geometric_inliers: int
    geometric_inlier_ratio: float
    holdout_inliers: int
    grid_cells: int
    reprojection_p95_px: float
    model: str
    # p_first = R_first_from_second @ p_second + translation_first_m.
    translation_first_m: tuple | None = None
    rotation_first_to_second: tuple | None = None
    position_std_m: float | None = None
    angle_std_rad: float | None = None
    capture_time_uncertainty_ms: float | None = None
    trace_id: str = ""
    first_image_sha256: str = ""
    second_image_sha256: str = ""
    associations_sha256: str = ""
    fit_matches: int = 0
    fit_inliers: int = 0
    holdout_matches: int = 0


@dataclass(frozen=True)
class PlaceResult:
    status: str
    reason: str
    candidates: int = 0
    evidence: PlaceEvidence | None = None

    @property
    def accepted(self):
        return self.evidence is not None


@dataclass(frozen=True, eq=False)
class _Entry:
    frame_id: str
    sequence: int
    epoch: int
    receipt_ns: int
    calibration_id: str
    shape: tuple
    intrinsics: np.ndarray
    digest: str
    image_sha256: str
    descriptors: np.ndarray
    points: np.ndarray
    words: np.ndarray
    aliases: np.ndarray
    repetitive: bool
    xyz: np.ndarray | None
    timing_ms: float | None
    position_std_m: float | None
    angle_std_rad: float | None


@dataclass(frozen=True)
class PlaceProposal:
    result: PlaceResult
    _owner: object
    _generation: int
    _entry: _Entry | None
    _deadline_ns: int | None


def _index(value):
    return type(value) is int and 0 <= value < 2**63


def _identity(value):
    return type(value) is str and 0 < len(value) <= 64 and value.isprintable()


def _real(value, lower, upper):
    return (isinstance(value, (int, float, np.integer, np.floating))
            and not isinstance(value, (bool, np.bool_))
            and lower <= value <= upper and math.isfinite(value))


def _immutable(value):
    value.setflags(write=False)
    return value


def _expired(deadline):
    return deadline is not None and perf_counter_ns() >= deadline


def _words(desc):
    # Eight 12-bit slices form four 24-bit paired words with independent tags.
    groups = desc[:, :12].reshape(-1, 4, 3).astype(np.uint32)
    words = groups[..., 0] | (groups[..., 1] << 8) | (groups[..., 2] << 16)
    words |= np.arange(4, dtype=np.uint32) << 24
    return np.unique(words)


def _add_postings(runs, slot, words, deadline):
    """Build logarithmically many immutable sorted inverted runs off-state."""
    new = list(runs)
    carried = (np.asarray(words, dtype=np.uint64) << SLOT_BITS) | np.uint64(slot)
    level = 0
    while level < len(new) and new[level] is not None:
        if _expired(deadline):
            raise TimeoutError("deadline-during-posting-merge")
        carried = np.concatenate((new[level], carried))
        carried.sort(kind="stable")
        new[level] = None
        level += 1
    if level == len(new):
        new.append(_immutable(carried))
    else:
        new[level] = _immutable(carried)
    return tuple(new)


def _candidate_votes(runs, words, size, deadline):
    """Only visit posting ranges for exact query words, counted by pair band."""
    counts = np.zeros((4, size), dtype=np.int64)
    packed = np.asarray(words, dtype=np.uint64)
    for band in range(4):
        part = packed[(packed >> 24) == band]
        if not len(part):
            continue
        first = part << SLOT_BITS
        following = (part + 1) << SLOT_BITS
        for run in runs:
            if run is None:
                continue
            if _expired(deadline):
                raise TimeoutError("deadline-during-candidate-retrieval")
            starts = np.searchsorted(run, first)
            ends = np.searchsorted(run, following)
            selected = starts < ends
            if selected.any():
                hits = np.concatenate([run[a:b] for a, b in zip(starts[selected], ends[selected])])
                slots = (hits & SLOT_MASK).astype(np.intp)
                counts[band] += np.bincount(slots, minlength=size)
    totals = counts.sum(axis=0)
    bands = (counts > 0).sum(axis=0)
    return [(int(s), int(totals[s]), int(bands[s])) for s in np.flatnonzero(totals)]


def _alias_distances(points, descriptors, shape):
    def matches():
        # Associate each descriptor with its closest spatially distinct alias.
        matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
        return matcher.knnMatch(descriptors, descriptors, k=min(MAX_CANDIDATES, len(descriptors)))
    y, x = _cells(points, shape)
    boxes = y * COLUMNS + x
    out = np.full(len(points), np.inf)
    for candidates in matches():
        for m in candidates:
            if boxes[m.queryIdx] != boxes[m.trainIdx]:
                out[m.queryIdx] = m.distance
                break
    return out


class _RepeatedAppearance(ValueError):
    pass


def _repeated_scene(gray):
    h, w = gray.shape
    shrink = min(1., 640/w, 360/h)
    if shrink < 1.:
        gray = cv2.resize(gray, (max(1, round(w*shrink)), max(1, round(h*shrink))),
                          interpolation=cv2.INTER_AREA)
    h, w = gray.shape
    y, x = h//4, w//4
    interior = gray[y:h-y, x:w-x]
    corr = cv2.matchTemplate(gray, interior, cv2.TM_CCOEFF_NORMED)
    dy, dx = np.ogrid[:corr.shape[0], :corr.shape[1]]
    support = corr >= PLANAR_SUPPORT
    _, region = cv2.connectedComponents(support.astype(np.uint8))
    independent_peak = support & (region != region[y, x])
    return bool(np.any(independent_peak & ((dy-y)**2 + (dx-x)**2 >= (6*shrink)**2)))


def _extract(frame, deadline):
    pixels = np.asarray(frame.image)
    if (pixels.dtype != np.uint8 or pixels.ndim not in (2, 3)
            or (pixels.ndim == 3 and pixels.shape[2] not in (3, 4))
            or min(pixels.shape[:2]) < 16):
        raise ValueError("invalid-decoded-image")
    if math.prod(pixels.shape[:2]) > MAX_PIXELS:
        raise OverflowError("decoded-pixel-budget")
    k = _camera_matrix(frame.intrinsics).copy()
    if not np.isfinite(np.linalg.inv(k)).all():
        raise ValueError("invalid-camera-calibration")
    depth = None
    if frame.depth_m is not None:
        depth = np.asarray(frame.depth_m)
        if (depth.shape != pixels.shape[:2] or depth.dtype.kind not in "iuf" or np.isinf(depth).any()
                or np.any(depth < 0)):
            raise ValueError("invalid-calibrated-depth")
        if (not _real(frame.capture_time_uncertainty_ms, 0., 1000.)
                or not _real(frame.position_std_m, np.finfo(float).tiny, 100.)
                or not _real(frame.angle_std_rad, np.finfo(float).tiny, 3.)):
            raise ValueError("invalid-metric-provenance")
    if _expired(deadline):
        raise TimeoutError("deadline-before-feature-extraction")
    gray = _gray(pixels)
    orb = cv2.ORB_create(nfeatures=MAX_FEATURES)
    keypoints, descriptors = orb.detectAndCompute(gray, None)
    if _expired(deadline):
        raise TimeoutError("deadline-after-feature-extraction")
    if descriptors is None or len(keypoints) < MIN_HOLDOUT:
        return None
    descriptors = np.ascontiguousarray(descriptors[:MAX_FEATURES])
    points = np.asarray([key.pt for key in keypoints[:MAX_FEATURES]], dtype=np.float64)
    xyz = None
    if depth is not None:
        ix = np.rint(points[:, 0]).astype(int).clip(0, depth.shape[1]-1)
        iy = np.rint(points[:, 1]).astype(int).clip(0, depth.shape[0]-1)
        z = np.where(depth[iy, ix] > 0, depth[iy, ix], np.nan)
        with np.errstate(over="ignore", invalid="ignore"):
            xyz = _immutable((np.c_[points, np.ones(len(points))] @ np.linalg.inv(k).T) * z[:, None])
    image_sha = sha256(memoryview(np.ascontiguousarray(pixels)).cast("B")).hexdigest()
    fingerprint = sha256(image_sha.encode("ascii"))
    for arr in (gray, k.astype("<f8"), None if xyz is None else xyz.astype("<f8")):
        if arr is not None:
            fingerprint.update(str(arr.shape).encode("ascii"))
            fingerprint.update(memoryview(np.ascontiguousarray(arr)).cast("B"))
    aliases = _alias_distances(points, descriptors, gray.shape)
    return _Entry(
        frame.frame_id, frame.sequence, frame.epoch, frame.receipt_ns, frame.calibration_id,
        gray.shape, _immutable(k), fingerprint.hexdigest(), image_sha, _immutable(descriptors),
        _immutable(points), _immutable(_words(descriptors)), _immutable(aliases), _repeated_scene(gray), xyz,
        frame.capture_time_uncertainty_ms, frame.position_std_m, frame.angle_std_rad,
    )


def _reciprocal(first, second):
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
    def paths(a, b):
        good = {}
        for pair in matcher.knnMatch(a.descriptors, b.descriptors, k=2):
            if len(pair) == 2:
                top, alternative = pair
                if top.distance < RATIO * alternative.distance:
                    good[top.queryIdx] = top
        return good
    forward, reverse = paths(first, second), paths(second, first)
    for i, m in sorted(forward.items()):
        j = m.trainIdx
        if j not in reverse or reverse[j].trainIdx != i:
            continue
        if m.distance >= min(first.aliases[i], second.aliases[j]):
            continue
        yield i, j


def _plane_errors(train_a, train_b, a, b):
    matrix, _ = cv2.findHomography(train_a, train_b, cv2.RANSAC, REPROJECTION_PX)
    if matrix is None or not np.isfinite(matrix).all():
        return np.full(len(a), np.inf)
    inverse = np.linalg.inv(matrix)
    def project(points, transform):
        h = np.c_[points, np.ones(len(points))] @ transform.T
        with np.errstate(divide="ignore", invalid="ignore"):
            return h[:, :2] / h[:, 2, None]
    return np.maximum(np.linalg.norm(project(a, matrix)-b, axis=1),
                      np.linalg.norm(project(b, inverse)-a, axis=1))


def _epipolar_errors(train_a, train_b, a, b, k):
    e, mask = cv2.findEssentialMat(train_a, train_b, k, method=cv2.RANSAC, threshold=REPROJECTION_PX)
    if e is None or e.shape != (3, 3) or mask is None:
        return np.full(len(a), np.inf)
    count, _, _, _ = cv2.recoverPose(e, train_a, train_b, k, mask=mask)
    if count < MIN_HOLDOUT:
        return np.full(len(a), np.inf)
    k_inv = np.linalg.inv(k)
    f = k_inv.T @ e @ k_inv
    a_h, b_h = np.c_[a, np.ones(len(a))], np.c_[b, np.ones(len(b))]
    lines_b, lines_a = a_h @ f.T, b_h @ f
    numer = np.abs(np.sum(lines_b * b_h, axis=1))
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.maximum(numer / np.linalg.norm(lines_a[:, :2], axis=1),
                          numer / np.linalg.norm(lines_b[:, :2], axis=1))


def _support(first, second, a, b, mask, holdout):
    n = int(mask.sum())
    h = int((mask & holdout).sum())
    cells = min(_spatial_count(a[mask], first.shape), _spatial_count(b[mask], second.shape))
    return (n >= MIN_INLIERS and n >= MIN_RATIO * len(mask)
            and h >= max(MIN_HOLDOUT, MIN_RATIO * holdout.sum())
            and n-h >= max(MIN_HOLDOUT, MIN_RATIO * (~holdout).sum()) and cells >= MIN_CELLS)


def _project(points, intrinsics):
    h = points @ intrinsics.T
    with np.errstate(divide="ignore", invalid="ignore"):
        return h[:, :2] / h[:, 2, None]


def _verify(first, second, deadline):
    if first.repetitive or second.repetitive:
        raise _RepeatedAppearance("repetitive-image-domain")
    matches = tuple(_reciprocal(first, second))
    if _expired(deadline):
        raise TimeoutError("deadline-after-descriptor-verification")
    if len(matches) < MIN_INLIERS:
        return None
    indices = np.asarray(matches)
    a, b = first.points[indices[:, 0]], second.points[indices[:, 1]]
    holdout = np.arange(len(matches)) % 2 == 1
    train = ~holdout
    metric_fields = ()
    valid_depth = first.xyz is not None and second.xyz is not None
    if valid_depth:
        time_bound = math.hypot(first.timing_ms, second.timing_ms)
        if time_bound > MAX_TIMING_MS:
            return None
        x, y = first.xyz[indices[:, 0]], second.xyz[indices[:, 1]]
        valid = np.isfinite(x).all(axis=1) & np.isfinite(y).all(axis=1)
        if (valid & train).sum() < MIN_HOLDOUT:
            return None
        r, t, _, _ = _register(y[valid & train], x[valid & train], METRIC_TOLERANCE_M)
        projected_x = y @ r.T + t
        projected_y = (x-t) @ r
        metric_error = np.linalg.norm(projected_x-x, axis=1)
        err = np.maximum(np.linalg.norm(_project(projected_x, first.intrinsics)-a, axis=1),
                         np.linalg.norm(_project(projected_y, second.intrinsics)-b, axis=1))
        geometric = (valid & (projected_x[:, 2] > 0) & (projected_y[:, 2] > 0)
                     & (metric_error <= METRIC_TOLERANCE_M))
        inliers = geometric & (err <= REPROJECTION_PX)
        if not _support(first, second, a, b, inliers, holdout):
            return None
        rotvec, _ = cv2.Rodrigues(r)
        sigma = max(math.hypot(first.position_std_m, second.position_std_m),
                    float(np.sqrt(np.mean(metric_error[inliers & holdout]**2))))
        alpha = max(math.hypot(first.angle_std_rad, second.angle_std_rad),
                    float(np.max(err[inliers & holdout])) / min(first.intrinsics[0, 0], first.intrinsics[1, 1]))
        if not _real(sigma, np.finfo(float).tiny, 100.) or not _real(alpha, np.finfo(float).tiny, 3.):
            return None
        metric_fields = (tuple(map(float, t)), tuple(map(float, rotvec.ravel())), sigma, alpha, time_bound)
    else:
        err = _plane_errors(a[train], b[train], a, b)
        inliers = err <= REPROJECTION_PX
        if not _support(first, second, a, b, inliers, holdout):
            if _expired(deadline):
                raise TimeoutError("deadline-before-epipolar-verification")
            err = _epipolar_errors(a[train], b[train], a, b, first.intrinsics)
            inliers = err <= REPROJECTION_PX
    if _expired(deadline):
        raise TimeoutError("deadline-after-geometric-verification")
    if not _support(first, second, a, b, inliers, holdout):
        return None
    count = int(inliers.sum())
    cells = min(_spatial_count(a[inliers], first.shape), _spatial_count(b[inliers], second.shape))
    correspondences = tuple(
        (int(i), int(j), tuple(map(float, xy)), tuple(map(float, uv)), bool(held))
        for (i, j), xy, uv, held in zip(indices[inliers], a[inliers], b[inliers], holdout[inliers]))
    result = PlaceEvidence(
        first.frame_id, second.frame_id, first.sequence, second.sequence, second.epoch,
        second.calibration_id, first.digest, second.digest, correspondences, count, count / len(matches),
        int((inliers & holdout).sum()), cells, float(np.quantile(err[inliers], .95)),
        "rigid" if valid_depth else "projective", *metric_fields,
        first_image_sha256=first.image_sha256, second_image_sha256=second.image_sha256,
        associations_sha256=sha256(json.dumps(correspondences, allow_nan=False,
                                               separators=(",", ":")).encode("ascii")).hexdigest(),
        fit_matches=int(train.sum()), fit_inliers=int((inliers & train).sum()),
        holdout_matches=int(holdout.sum()))
    encoded = json.dumps(asdict(result), allow_nan=False, sort_keys=True, separators=(",", ":"))
    return replace(result, trace_id=sha256(encoded.encode("utf-8")).hexdigest())


class PlaceRecognizer:
    """Bounded passive place index with prepare/commit observation semantics."""

    def __init__(self, *, epoch, capacity=MAX_RECORDS, minimum_separation_ns=0):
        if (not _index(epoch) or not _index(minimum_separation_ns)
                or type(capacity) is not int or not 1 <= capacity <= MAX_RECORDS):
            raise ValueError("invalid-place-index-policy")
        self._epoch, self._capacity = epoch, capacity
        self._minimum_separation_ns = minimum_separation_ns
        self._lock = RLock()
        self._owner = object()
        self._entries = {}
        self._slots = [None] * capacity
        self._postings = ()
        self._generation = 0
        self._sequence = self._receipt = -1

    @property
    def size(self):
        with self._lock:
            return len(self._entries)

    def reset(self, epoch):
        with self._lock:
            if not _index(epoch) or epoch <= self._epoch:
                raise ValueError("new-place-source-epoch-required")
            emptied = [None] * self._capacity
            self._epoch = epoch
            self._generation += 1
            self._entries.clear()
            self._slots, self._postings = emptied, ()
            self._sequence = self._receipt = -1

    def prepare(self, frame, *, now_ns=None, deadline_ns=None):
        def make(result, entry=None):
            return PlaceProposal(result, self._owner, self._generation, entry, deadline_ns)
        with self._lock:
            if not isinstance(frame, PlaceFrame) or (deadline_ns is not None and not _index(deadline_ns)):
                return make(PlaceResult("invalid", "invalid-observation"))
            if (not all(_index(v) for v in (frame.epoch, frame.sequence)) or not _clock(frame.receipt_ns)
                    or not _identity(frame.frame_id) or not _identity(frame.calibration_id)
                    or (now_ns is not None and not _clock(now_ns))):
                return make(PlaceResult("invalid", "invalid-frame-identity-or-clock"))
            if frame.epoch != self._epoch:
                return make(PlaceResult("disconnected", "place-source-epoch-mismatch"))
            if (frame.sequence <= self._sequence or frame.receipt_ns <= self._receipt
                    or frame.frame_id in self._entries or
                    (now_ns is not None and not 0 <= now_ns-frame.receipt_ns <= MAX_AGE_NS)):
                return make(PlaceResult("stale", "stale-or-duplicate-observation"))
            if _expired(deadline_ns):
                return make(PlaceResult("timeout", "deadline-before-observation"))
            if len(self._entries) == self._capacity:
                return make(PlaceResult("resource-limit", "place-index-capacity"))
            try:
                query = _extract(frame, deadline_ns)
            except TimeoutError as error:
                return make(PlaceResult("timeout", str(error)))
            except OverflowError:
                return make(PlaceResult("resource-limit", "decoded-pixel-budget"))
            except MemoryError:
                return make(PlaceResult("resource-limit", "feature-extraction-allocation"))
            except (ValueError, TypeError, cv2.error, np.linalg.LinAlgError):
                return make(PlaceResult("invalid", "invalid-image-depth-or-calibration"))
            if query is None:
                return make(PlaceResult("lost", "insufficient-appearance-features"))
            ranked = []
            try:
                for slot, votes, bands in _candidate_votes(
                        self._postings, query.words, len(self._entries), deadline_ns):
                    if _expired(deadline_ns):
                        raise TimeoutError("deadline-during-candidate-retrieval")
                    candidate = self._slots[slot]
                    if (votes < MIN_HOLDOUT or bands < 2
                            or query.sequence-candidate.sequence < MIN_SEPARATION
                            or query.receipt_ns-candidate.receipt_ns < self._minimum_separation_ns
                            or candidate.calibration_id != query.calibration_id or candidate.shape != query.shape
                            or not np.array_equal(candidate.intrinsics, query.intrinsics)):
                        continue
                    score = float(votes ** 2 / (len(query.words) * len(candidate.words)))
                    ranked.append((score, candidate.sequence, candidate))
                ranked.sort(reverse=True)
                if len(ranked) > MAX_CANDIDATES and ranked[MAX_CANDIDATES][0] == ranked[MAX_CANDIDATES-1][0]:
                    return make(PlaceResult("ambiguous", "candidate-budget-boundary-tie", len(ranked)), query)
                supported = []
                repeated = False
                for _, _, candidate in ranked[:MAX_CANDIDATES]:
                    if _expired(deadline_ns):
                        raise TimeoutError("deadline-before-geometric-verification")
                    try:
                        evidence = _verify(candidate, query, deadline_ns)
                    except _RepeatedAppearance:
                        repeated = True
                        continue
                    except (ValueError, TypeError, np.linalg.LinAlgError, cv2.error):
                        continue
                    if evidence is not None:
                        supported.append(evidence)
                if _expired(deadline_ns):
                    raise TimeoutError("deadline-after-candidate-verification")
            except TimeoutError as error:
                return make(PlaceResult("timeout", str(error)))
            except MemoryError:
                return make(PlaceResult("resource-limit", "candidate-verification-allocation"))
            if supported:
                oldest = min(e.first_sequence for e in supported)
                newest = max(e.first_sequence for e in supported)
                if newest-oldest >= MIN_SEPARATION:
                    return make(PlaceResult("ambiguous", "multiple-nonlocal-verified-places", len(ranked)), query)
                best = max(supported, key=lambda e: (e.model == "rigid", e.geometric_inliers,
                                                    -e.reprojection_p95_px, e.first_sequence))
                state = "metric" if best.model == "rigid" else "projective"
                return make(PlaceResult(state, "verified-independent-geometry", len(ranked), best), query)
            if repeated:
                return make(PlaceResult("ambiguous", "repetitive-image-domain", len(ranked)), query)
            if ranked:
                return make(PlaceResult("rejected", "geometric-verification-failed", len(ranked)), query)
            return make(PlaceResult("lost", "no-nonlocal-appearance-candidate"), query)

    def _admit(self, proposal, deadline):
        # Caller owns the lock. Nothing advances until compact runs are staged.
        if (not isinstance(proposal, PlaceProposal) or proposal._owner is not self._owner
                or proposal._generation != self._generation or proposal._entry is None
                or (deadline is not None and not _index(deadline))):
            return "invalid"
        deadlines = [d for d in (deadline, proposal._deadline_ns) if d is not None]
        cutoff = min(deadlines) if deadlines else None
        if _expired(cutoff):
            return "timeout"
        entry, slot = proposal._entry, len(self._entries)
        try:
            staged = _add_postings(self._postings, slot, entry.words, cutoff)
            if _expired(cutoff):
                return "timeout"
            self._entries[entry.frame_id] = slot
        except TimeoutError:
            return "timeout"
        except MemoryError:
            return "resource-limit"
        self._slots[slot] = entry
        self._postings = staged
        self._sequence, self._receipt = entry.sequence, entry.receipt_ns
        self._generation += 1
        return None

    def commit(self, proposal, *, deadline_ns=None):
        with self._lock:
            return self._admit(proposal, deadline_ns) is None

    def observe(self, frame, *, now_ns=None, deadline_ns=None):
        with self._lock:
            proposal = self.prepare(frame, now_ns=now_ns, deadline_ns=deadline_ns)
            if proposal._entry is not None:
                problem = self._admit(proposal, deadline_ns)
                if problem is not None:
                    return PlaceResult(problem, "index-commit-" + problem)
            return proposal.result
