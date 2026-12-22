"""Persistent pixel observations for passive recorded-flight experiments."""
from hashlib import file_digest
import json
from pathlib import Path

import cv2
import numpy as np

from aerospatial_tools.VisualFrontend.aerial_frontend import _inside, _seeds, MAX_FEATURES
from aerospatial_tools.Observation.offline_recorded_fusion import timestamp, interpolate

STRIDE = 5


def read(d, name):
    return json.loads((d / (name + ".json")).read_text())


def reciprocal(a, b):
    if min(len(a), len(b)) < 2:
        return np.empty((0, 2), int)
    matcher = cv2.BFMatcher()
    def good(x, y):
        return {m.queryIdx: m.trainIdx for m, n in matcher.knnMatch(x, y, k=2)
                if m.distance < .72*n.distance}
    ab, ba = good(a, b), good(b, a)
    return np.array([(i, j) for i, j in ab.items() if ba.get(j) == i], int).reshape(-1, 2)


def detect(im, sift):
    small = cv2.resize(im, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
    key, desc = sift.detectAndCompute(small, None)
    if desc is None:
        return np.empty((0, 2)), np.empty((0, 128), np.float32)
    return np.array([p.pt for p in key])*2+.5, np.sqrt(desc / np.maximum(desc.sum(1, keepdims=True), 1))


def carry(a, b, xy, old, new):
    if not len(xy):
        return np.empty(0, int), xy
    u, v = reciprocal(old[1], new[1]).T
    guess = None
    if len(u) >= 12:
        h, mask = cv2.findHomography(old[0][u], new[0][v], cv2.RANSAC, 3.)
        if h is not None and mask.sum() >= 12:
            guess = cv2.perspectiveTransform(xy[:, None], h)[:, 0]
    flags = cv2.OPTFLOW_USE_INITIAL_FLOW if guess is not None else 0
    q, ok, _ = cv2.calcOpticalFlowPyrLK(a, b, xy, guess, flags=flags)
    if q is None or ok is None:
        return np.empty(0, int), xy[:0]
    ids = np.flatnonzero((ok.ravel() > 0) & _inside(q, b.shape))
    if not len(ids):
        return ids, xy[:0]
    back, ok, _ = cv2.calcOpticalFlowPyrLK(b, a, q[ids], xy[ids].copy(),
                                          flags=cv2.OPTFLOW_USE_INITIAL_FLOW)
    if back is None or ok is None:
        return ids[:0], xy[:0]
    ids = ids[(ok.ravel() > 0) & (np.linalg.norm(xy[ids]-back, axis=1) < .7)]
    return ids, q[ids]


def extract(d, out):
    cv2.setNumThreads(4)
    cv2.setRNGSeed(42)
    timeline = read(d, 'video-timeline')
    source = read(d, 'relative-multiview-map-observations')
    geom = read(d, 'relative-geometry-original-resolution')
    with (d/'video.mp4').open('rb') as stream:
        digest = file_digest(stream, 'sha256').hexdigest()
    if any(s['source_sha256'] != digest for s in (timeline, source, geom)):
        raise ValueError('video identity mismatch')
    if not source['components']:
        raise ValueError('empty source map')
    start = min(c['first_frame'] for c in source['components'])
    end = max(c['last_frame'] for c in source['components'])
    pts = np.array(timeline['presentation_seconds'], float)
    if not 0 <= start < end < len(pts) or not np.isfinite(pts).all() or np.any(np.diff(pts) <= 0):
        raise ValueError('invalid timeline')
    frames = np.unique(np.r_[np.arange(start, end, STRIDE), end])
    cap = cv2.VideoCapture(str(d/'video.mp4'))
    sift = cv2.SIFT_create(nfeatures=900)
    ids, xy = np.empty(0, int), np.empty((0, 2), np.float32)
    rows, descriptors, colors = [], [], []
    counter = 0
    prev = None
    try:
        for f in range(end+1):
            if not cap.grab():
                raise ValueError('short video')
            if f != frames[len(rows)]:
                continue
            ok, img = cap.retrieve()
            if (not ok or img.shape[1] != geom['width']
                    or img.shape[0] != round(2*geom['nominal_intrinsics'][1][2]+1)):
                raise ValueError('wrong frame geometry')
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            desc = detect(gray, sift)
            if prev is not None:
                keep, xy = carry(prev, gray, xy, descriptors[-1], desc)
                ids = ids[keep]
            mask = np.ones_like(gray)
            for x, y in np.rint(xy).astype(int):
                cv2.circle(mask, (x, y), 8, 0, -1)
            fresh = _seeds(gray).reshape(-1, 2)
            x, y = fresh.astype(int).T
            fresh = fresh[mask[y, x] > 0][:MAX_FEATURES-len(ids)]
            xy = np.vstack([xy, fresh])
            ids = np.r_[ids, np.arange(counter, counter+len(fresh))]
            counter += len(fresh)
            x, y = fresh.astype(int).T
            colors.append(img[y, x, ::-1])
            rows.append(np.c_[ids, xy])
            descriptors.append(desc)
            prev = gray
            if len(rows) % 50 == 0:
                print(f, counter, flush=True)
    finally:
        cap.release()
    if len(rows) != len(frames):
        raise ValueError('missing keyframe')
    with out.open('xb') as stream:
        np.savez(stream, frames=frames, times=pts[frames], digest=digest, shape=prev.shape,
                 k=geom['nominal_intrinsics'], colors=np.vstack(colors),
                 obs=np.vstack(rows), lengths=list(map(len, rows)),
                 keys=np.vstack([x for x, _ in descriptors]),
                 desc=np.vstack([x for _, x in descriptors]),
                 nkeys=[len(x) for x, _ in descriptors])


def load(path):
    with np.load(path, allow_pickle=False) as data:
        out = {k: data[k] for k in data.files}
    out['rows'] = np.split(out.pop('obs'), np.cumsum(out['lengths'])[:-1])
    idx = np.cumsum(out['nkeys'])[:-1]
    out['features'] = list(zip(np.split(out.pop('keys'), idx), np.split(out.pop('desc'), idx)))
    return out


if __name__ == '__main__':
    import sys
    extract(Path(sys.argv[1]), Path(sys.argv[2]))


def priors(d, data):
    record = read(d, 'recorded-fusion-native-dense')
    clock = read(d, 'clock-review-native-dense')
    if clock['same_recording_relative_clock_supported'] != 1:
        raise ValueError('unsupported relative time')
    for name in ('txt-decoded.json', 'video-timeline.json', 'relative-geometry-native-dense.json'):
        with (d/name).open('rb') as stream:
            if file_digest(stream, 'sha256').hexdigest() != record['source_identity'][name]:
                raise ValueError('mismatched source')
    timeline = read(d, 'video-timeline')
    if (timeline['source_sha256'] != str(data['digest'])
            or read(d, 'manifest')['files']['video.mp4']['sha256'] != str(data['digest'])
            or read(d, 'relative-geometry-native-dense')['source_sha256'] != str(data['digest'])):
        raise ValueError('wrong video')
    zero = timestamp(read(d, 'manifest')['video_creation_utc'])
    times = zero + data['times'] + clock['selected_training_shift_s']
    traj = record['recorded_trajectory']
    t = np.array([a['reported_time_s'] for a in traj])
    p = np.array([a['position_m'] for a in traj])
    groups = {}
    for row in read(d, 'txt-decoded')['frames']:
        stamp = timestamp(row['custom']['date_time'])
        if stamp > 1e9:
            groups.setdefault(stamp, []).append(np.deg2rad(row['gimbal']['yaw']))
    gt = np.array(sorted(groups))
    yaw = np.unwrap([np.angle(np.mean(np.exp(1j*np.array(groups[g])))) for g in gt])
    def sample(x, y):
        if not (np.diff(x) > 0).all():
            raise ValueError('unordered telemetry')
        result = [interpolate(x, y, f) for f in times]
        if any(v is None for v in result):
            raise ValueError('unsupported telemetry interval')
        return np.array(result)
    pos = sample(t, p)
    heading = sample(gt, yaw)
    train = np.arange(len(pos)) % 3 != 0
    if np.max(np.linalg.norm(pos[train,:2]-pos[train,:2].mean(0), axis=1)) < 1.5:
        raise ValueError('insufficient scale baseline')
    pos -= pos[train][0]
    initial = np.stack([np.interp(times, times[train], col[train]) for col in pos.T], axis=1)
    c, s = np.cos(heading), np.sin(heading)
    z = np.zeros_like(c)
    rotation = np.stack([c, -s, z, z, z, z-1, s, c, z], axis=1).reshape(-1, 3, 3)
    return rotation, initial, train, pos


def patches(im, points):
    x, y = np.meshgrid(np.arange(-7, 8), np.arange(-7, 8))
    g = points[:, None, :] + np.stack((x.ravel(), y.ravel()), axis=1).astype(np.float32)
    v = cv2.remap(im, g, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT).astype(float)
    v -= v.mean(axis=1, keepdims=True)
    return v / np.maximum(1e-9, np.linalg.norm(v, axis=1, keepdims=True))


def refine(d, data):
    """Terminate at appearance loss, independently of map or camera estimates."""
    cap = cv2.VideoCapture(str(d/'video.mp4'))
    ids = np.full(len(data['colors']), -1, int)
    origin = np.empty((len(ids), 2), np.float32)
    refs, rows = {}, []
    try:
        for f in range(int(data['frames'][-1])+1):
            if not cap.grab():
                raise ValueError('incomplete source decode')
            idx = len(rows)
            if f != data['frames'][idx]:
                continue
            ok, img = cap.retrieve()
            if not ok:
                raise ValueError('missing source')
            im = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            row = data['rows'][idx]
            p = row[:, 0].astype(int)
            born = ids[p] == -1
            ids[p[born]] = idx
            origin[p[born]] = row[born, 1:]
            a = ids[p]
            active = set(a[a >= 0])
            refs = {j: v for j, v in refs.items() if j in active}
            refs[idx] = im
            dst = row.copy()
            for j in sorted(active-{idx}):
                where = np.flatnonzero(a == j)
                old = origin[p[where]]
                guess = row[where, 1:].astype(np.float32)
                options = dict(flags=cv2.OPTFLOW_USE_INITIAL_FLOW, maxLevel=0, winSize=(15, 15))
                xy, valid, _ = cv2.calcOpticalFlowPyrLK(refs[j], im, old, guess.copy(), **options)
                back, ok, _ = cv2.calcOpticalFlowPyrLK(im, refs[j], xy, old.copy(), **options)
                corr = np.sum(patches(refs[j], old)*patches(im, xy), axis=1)
                good = ((valid.ravel() > 0) & (ok.ravel() > 0) & _inside(xy, im.shape)
                        & (np.linalg.norm(back-old, axis=1) < .7)
                        & (np.linalg.norm(xy-guess, axis=1) <= 2) & (corr >= .90))
                ids[p[where[~good]]] = -2
                dst[where, 1:] = xy
            rows.append(dst[ids[p] >= 0])
    finally:
        cap.release()
    with (d/'video.mp4').open('rb') as stream:
        if file_digest(stream, 'sha256').hexdigest() != str(data['digest']):
            raise ValueError('source changed during tracking')
    return rows
