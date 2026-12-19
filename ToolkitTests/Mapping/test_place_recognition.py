from hashlib import sha256
import time
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from aerospatial_tools.VisualFrontend.place_recognition import PlaceFrame, PlaceRecognizer


def corner_scene(seed):
    rng = np.random.default_rng(seed)
    image = rng.integers(16, 220, (360, 480), dtype=np.uint8)
    return cv2.GaussianBlur(image, (5, 5), .8)


def repetitive(kind):
    rng = np.random.default_rng(72)
    y, x = np.indices((60, 80))
    if kind == 'field':
        tile = np.where(x % 12 < 4, 210, 28).astype(np.uint8)
        cv2.circle(tile, (19, 24), 9, 150, 2)
    elif kind == 'water':
        tile = np.uint8(126 + 38*np.sin(x*.35 + np.sin(y*.3)) + 35*np.cos(y*.32))
        cv2.line(tile, (5, 9), (50, 30), 222, 2)
    else:
        tile = np.where((x//12+y//15)%2 == 0, 235, 40).astype(np.uint8)
        cv2.rectangle(tile, (4, 14), (46, 51), 80, 3)
    markers = rng.integers(10, 240, (18, 18), dtype=np.uint8)
    tile[19:37, 50:68] = markers
    return np.tile(tile, (6, 6))


def frame(name, sequence, image, *, epoch=9, receipt=None, depth=None, calibration='aerial-lens'):
    k = np.array([[400., 0, 240.], [0, 400., 180.], [0, 0, 1.]])
    stamp = (sequence + 1) * 50_000_000 if receipt is None else receipt
    return PlaceFrame(name, sequence, epoch, stamp, calibration, image, k, depth,
                      3.0 if depth is not None else None, .005, .0005)


def moved(image, dx=6., dy=-4.):
    return cv2.warpAffine(image, np.array([[1., 0, dx], [0, 1., dy]]), image.shape[::-1])


class AppearanceRecognitionTests(unittest.TestCase):
    def test_independent_revisits_and_traceable_projective_geometry(self):
        accepted = 0
        for seed in range(4):
            image = corner_scene(seed)
            matcher = PlaceRecognizer(epoch=9)
            matcher.observe(frame('reference', 0, image))
            image_query = moved(image)
            evidence = matcher.observe(frame('revisit', 10, image_query)).evidence
            if evidence is not None:
                accepted += 1
                self.assertEqual(evidence.first_frame, 'reference')
                self.assertEqual(evidence.second_frame, 'revisit')
                self.assertEqual(evidence.model, 'projective')
                self.assertIsNone(evidence.translation_first_m)
                self.assertIsNone(evidence.rotation_first_to_second)
                self.assertGreaterEqual(evidence.geometric_inliers, 25)
                self.assertGreaterEqual(evidence.holdout_inliers, 8)
                self.assertGreaterEqual(evidence.grid_cells, 6)
                self.assertLessEqual(evidence.reprojection_p95_px, 1.)
                self.assertEqual(len(evidence.correspondences), evidence.geometric_inliers)
                self.assertEqual(len(evidence.trace_id), 64)
                self.assertEqual(evidence.first_image_sha256, sha256(image.tobytes()).hexdigest())
                self.assertEqual(evidence.second_image_sha256, sha256(image_query.tobytes()).hexdigest())
                self.assertEqual(len(evidence.associations_sha256), 64)
                self.assertEqual(evidence.fit_inliers + evidence.holdout_inliers, evidence.geometric_inliers)
                self.assertAlmostEqual(evidence.geometric_inlier_ratio, evidence.geometric_inliers /
                                       (evidence.fit_matches + evidence.holdout_matches))
                other = PlaceRecognizer(epoch=9)
                other.observe(frame('reference', 0, image))
                self.assertEqual(other.observe(frame('revisit', 10, image_query)).evidence.trace_id,
                                 evidence.trace_id)
        self.assertGreaterEqual(accepted/4, .75)

    def test_farmland_water_and_roof_aliases_have_no_false_accepts(self):
        from aerospatial_tools.VisualFrontend.place_recognition import _repeated_scene
        y, x = np.indices((360, 480), dtype=np.float64)
        broad_blob = np.uint8(35. + 180. * np.exp(-((x-240.)**2 + (y-180.)**2)/(2*45.**2)))
        self.assertFalse(_repeated_scene(broad_blob), "a single connected correlation lobe is not periodic")
        rejections = []
        for kind in ('field', 'water', 'roof'):
            with self.subTest(kind=kind):
                matcher = PlaceRecognizer(epoch=9)
                image = repetitive(kind)
                matcher.observe(frame('different-site', 0, image))
                result = matcher.observe(frame('reported-site', 10, moved(image, 80., 0.)))
                rejections.append(result.status)
                self.assertIsNone(result.evidence, (kind, result))
                self.assertIn(result.status, {'lost', 'rejected', 'ambiguous'})
        self.assertEqual(len(rejections), 3)

    def test_temporal_nearby_calibration_and_same_appearance_conflict(self):
        image = corner_scene(28)
        recognizer = PlaceRecognizer(epoch=9)
        recognizer.observe(frame('first', 0, image))
        self.assertIsNone(recognizer.observe(frame('same-pass', 1, image)).evidence)
        recognizer.observe(frame('independent-place', 11, image))
        result = recognizer.observe(frame('unresolved', 21, image))
        self.assertEqual(result.status, 'ambiguous')
        self.assertIsNone(result.evidence)
        self.assertIsNone(recognizer.observe(frame('other-lens', 32, image, calibration='other')).evidence)
        long_gap = PlaceRecognizer(epoch=9, minimum_separation_ns=20_000_000_000)
        long_gap.observe(frame('first', 0, image))
        self.assertEqual(long_gap.observe(frame('co-visible', 10, image)).status, 'lost')
        later = long_gap.observe(frame('long-gap', 20, image, receipt=20_050_000_000))
        self.assertEqual(later.status, 'projective', later.reason)
        self.assertEqual(later.evidence.first_frame, 'first')

    def test_metric_transform_and_disagreement(self):
        image = corner_scene(26)
        dep = np.full(image.shape, 8., dtype=np.float32)
        recognizer = PlaceRecognizer(epoch=9)
        recognizer.observe(frame('first', 0, image, depth=dep))
        result = recognizer.observe(frame('second', 11, moved(image, 12., -8.), depth=dep))
        self.assertEqual(result.status, 'metric', result)
        ev = result.evidence
        self.assertEqual(ev.model, 'rigid')
        np.testing.assert_allclose(ev.translation_first_m, (-.24, .16, 0), atol=.03)
        np.testing.assert_allclose(ev.rotation_first_to_second, np.zeros(3), atol=.01)
        self.assertGreaterEqual(ev.position_std_m, .005 * np.sqrt(2))
        self.assertGreaterEqual(ev.angle_std_rad, .0005 * np.sqrt(2))
        recognizer = PlaceRecognizer(epoch=9)
        recognizer.observe(frame('first', 0, image, depth=dep))
        contradictory = recognizer.observe(frame('second', 11, moved(image, 12., -8.), depth=2*dep))
        self.assertIsNone(contradictory.evidence)

    def test_transaction_expiry_corruption_source_reset_and_capacity(self):
        image = corner_scene(77)
        recognizer = PlaceRecognizer(epoch=9, capacity=2)
        first = frame('first', 0, image)
        candidate = recognizer.prepare(first)
        self.assertEqual(recognizer.size, 0)
        self.assertFalse(recognizer.commit(candidate, deadline_ns=time.perf_counter_ns()-1))
        self.assertEqual(recognizer.size, 0)
        with patch("aerospatial_tools.VisualFrontend.place_recognition.perf_counter_ns", return_value=50):
            deadline_bound = recognizer.prepare(first, deadline_ns=51)
        with patch("aerospatial_tools.VisualFrontend.place_recognition.perf_counter_ns", return_value=52):
            self.assertFalse(recognizer.commit(deadline_bound))
            self.assertFalse(recognizer.commit(deadline_bound, deadline_ns=53))
        self.assertEqual(recognizer.size, 0)
        self.assertTrue(recognizer.commit(candidate))
        self.assertFalse(recognizer.commit(candidate))
        self.assertEqual(recognizer.observe(frame('corrupt', 10, image.astype(float))).status, 'invalid')
        self.assertEqual(recognizer.observe(frame('stale', 10, image), now_ns=5_000_000_000).status, 'stale')
        self.assertEqual(recognizer.observe(frame('old-epoch', 10, image, epoch=8)).status, 'disconnected')
        self.assertEqual(recognizer.observe(frame('numeric', 10, image, depth=np.inf*image)).status, 'invalid')
        self.assertEqual(recognizer.observe(frame('revisit', 10, image)).status, 'projective')
        self.assertEqual(recognizer.observe(frame('full', 11, image)).status, 'resource-limit')
        recognizer.reset(10)
        self.assertEqual(recognizer.size, 0)
        self.assertEqual(recognizer.observe(frame('post-reset', 0, image, epoch=10)).status, 'lost')
        self._assert_compact_postings_skip_unrelated_frames()

    def test_independent_holdout_rejects_incoherent_permutation(self):
        rng = np.random.default_rng(2)
        first = corner_scene(4)
        # Shuffle all scene regions while retaining their local appearance.
        order = rng.permutation(24)
        tiles = first.reshape(4, 90, 6, 80).transpose(0, 2, 1, 3).reshape(24, 90, 80)
        second = tiles[order].reshape(4, 6, 90, 80).transpose(0, 2, 1, 3).reshape(first.shape)
        self.assertFalse(np.array_equal(first, second))
        recognizer = PlaceRecognizer(epoch=9)
        recognizer.observe(frame('first', 0, first))
        result = recognizer.observe(frame('false-loop', 10, second))
        self.assertGreater(result.candidates, 0)
        self.assertIsNone(result.evidence, result)

    # Exercise exact global inverted retrieval after several insertion merges.
    def _assert_compact_postings_skip_unrelated_frames(self):
        from aerospatial_tools.VisualFrontend.place_recognition import _candidate_votes
        index = PlaceRecognizer(epoch=9, capacity=8)
        target = corner_scene(800)
        index.observe(frame('target', 0, target))
        for i in range(1, 7):
            index.observe(frame(f'unrelated-{i}', i, corner_scene(900+i)))
        proposal = index.prepare(frame('query', 20, moved(target)))
        self.assertEqual(proposal.result.candidates, 1)
        self.assertEqual(proposal.result.evidence.first_frame, 'target')
        votes = _candidate_votes(index._postings, proposal._entry.words, index.size, None)
        independent = [len(set(proposal._entry.words) & set(candidate.words))
                       for candidate in index._slots[:index.size]]
        self.assertEqual(dict((slot, count) for slot, count, _ in votes),
                         {slot: count for slot, count in enumerate(independent) if count})
        self.assertLessEqual(sum(run.size for run in index._postings if run is not None),
                             index.size * 4 * 1200)
        self.assertEqual(sum(run is not None for run in index._postings), index.size.bit_count())
        with patch("aerospatial_tools.VisualFrontend.place_recognition._add_postings",
                   side_effect=MemoryError("staged failure")):
            self.assertFalse(index.commit(proposal))
        self.assertEqual(index.size, 7)
        self.assertTrue(index.commit(proposal))
        self.assertEqual(index.size, 8)
