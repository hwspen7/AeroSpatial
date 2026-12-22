from dataclasses import replace
import tempfile
import sqlite3
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from aerospatial_tools.Tracking import global_loop
from aerospatial_tools.Mapping.pose_graph import RelativeEdge

ZERO = (0., 0., 0.)
SIGMA = .10


def proof(label='a', source='matcher', translation=8., stamp=11, sigma=SIGMA, verification=None):
    return global_loop.LoopProof(
        RelativeEdge('image-0', 'image-10', (translation, 0., 0.), ZERO, sigma, sigma),
        'surveyed', label * 64, source, stamp, 32, .8, 5., verification=verification)


def append(m, scene, n, **kwargs):
    name = f'image-{n}'
    edge = None if n == 0 else RelativeEdge(
        f'image-{n-1}', name, (1., 0., 0.), ZERO, .2, .1)
    return m.append(global_loop.LoopFrame(name, n+1, {f'point-{n}': (0., 1., 0.)}),
                    edge, epoch=scene['epoch'], expected_revision=scene['revision'], **kwargs)


def visual_evidence():
    return global_loop.LoopVerification('d'*64, 'e'*64, 'f'*64, 'survey-pnp',
                                        25, 20, 15, 12, .5)


class GlobalLoopTests(unittest.TestCase):
    def make(self, path=':memory:', **kwargs):
        m = global_loop.GlobalLoopMap(path, 'surveyed', **kwargs)
        self.addCleanup(m.close)
        return m

    def route(self, m):
        s = m.snapshot()
        for i in range(11):
            s = append(m, s, i)
        return s

    def assert_full_wal_migrates_and_preserves_atomic_frontier(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'loop.sqlite'
            with global_loop.GlobalLoopMap(path, 'surveyed') as legacy:
                self.assertEqual(legacy.db.execute('PRAGMA journal_mode').fetchone(), ('delete',))
                baseline = self.route(legacy)
            with global_loop.GlobalLoopMap(path, 'surveyed', durable_wal=True) as writer:
                self.assertEqual(writer.db.execute('PRAGMA journal_mode').fetchone(), ('wal',))
                self.assertEqual(writer.db.execute('PRAGMA synchronous').fetchone(), (2,))
                self.assertEqual(writer.snapshot(), baseline)
                with global_loop.GlobalLoopMap(path, 'surveyed', durable_wal=True) as reader:
                    writer.db.execute("CREATE TRIGGER fail_wal BEFORE UPDATE ON loop_graph_state "
                                      "BEGIN SELECT RAISE(ABORT, 'injected WAL failure'); END")
                    with self.assertRaisesRegex(sqlite3.Error, 'injected WAL failure'):
                        append(writer, baseline, 11)
                    self.assertEqual(reader.snapshot(), baseline)
                    writer.db.execute('DROP TRIGGER fail_wal')
                    updated = append(writer, baseline, 11)
                    self.assertEqual(reader.snapshot(), updated)
                    with self.assertRaisesRegex(ValueError, 'stale'):
                        append(reader, baseline, 11)
                    self.assertEqual(reader.snapshot(), updated)
            with global_loop.GlobalLoopMap(path, 'surveyed', durable_wal=True) as reopened:
                self.assertEqual(reopened.snapshot(), updated)
        with self.assertRaisesRegex(sqlite3.OperationalError, 'durable journal unavailable'):
            global_loop.GlobalLoopMap(':memory:', 'surveyed', durable_wal=True)

    def test_accepted_loop_moves_trajectory_and_map_then_revokes_exactly_after_reopen(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / 'map.sqlite'
        m, clean = self.make(path), self.make()
        baseline, clean_scene = self.route(m), self.route(clean)
        accepted = m.accept(proof(verification=visual_evidence()), epoch=0,
                            expected_revision=baseline['revision'])
        self.assertLess(accepted['trajectory']['image-10'][0][0], 9.)
        self.assertLess(accepted['landmarks']['point-10'][0], 9.)
        self.assertTrue(accepted['closures']['a'*64]['active'])
        later = append(m, accepted, 11)
        baseline_later = append(clean, clean_scene, 11)
        reopened = self.make(path)
        self.assertEqual(reopened.snapshot(), later)
        review = later['closures']['a'*64]['proof']['verification']
        self.assertEqual(review['association_sha256'], 'f'*64)
        self.assertEqual(review['fit_inliers'], 20)
        self.assertEqual(review['holdout_inliers'], 12)
        evidence = proof('b', 'survey', 10., 15, .04)
        restored = reopened.revoke('a'*64, evidence, epoch=0,
                                   expected_revision=later['revision'])
        self.assertEqual(restored['trajectory'], baseline_later['trajectory'])
        self.assertEqual(restored['landmarks'], baseline_later['landmarks'])
        self.assertTrue(restored['closures']['a'*64]['accepted'])
        self.assertFalse(restored['closures']['a'*64]['active'])
        self.assertEqual(restored['closures']['a'*64]['contradiction']['source_id'], 'survey')
        self.assertEqual(m.snapshot(), restored)
        # Removing one false closure must reproduce the optimized
        # counterfactual while preserving another valid constraint.
        other = replace(proof('c', 'alternate-place', 9., 16, .05),
                        edge=RelativeEdge('image-0', 'image-11', (9., 0., 0.), ZERO, .05, .05))
        expected = clean.accept(other, epoch=0, expected_revision=baseline_later['revision'])
        trial = self.make()
        first_state = self.route(trial)
        false_state = trial.accept(proof(), epoch=0, expected_revision=first_state['revision'])
        full = append(trial, false_state, 11)
        both = trial.accept(other, epoch=0, expected_revision=full['revision'])
        solved = trial.revoke('a'*64, proof('b', 'survey', 10., 17, .04),
                              epoch=0, expected_revision=both['revision'])
        self.assertTrue(solved['closures']['c'*64]['active'])
        self.assertEqual(solved['trajectory'], expected['trajectory'])
        self.assertEqual(solved['landmarks'], expected['landmarks'])

    def test_fake_and_replayed_geometry_do_not_commit(self):
        m = self.make()
        baseline = self.route(m)
        false = global_loop.LoopProof(proof().edge, 'surveyed', 'c'*64, 'matcher', 12, 2, .4, 15.)
        with self.assertRaises(ValueError):
            m.accept(false, epoch=0, expected_revision=baseline['revision'])
        visual = visual_evidence()
        for bad in (replace(visual, second_image_sha256=visual.first_image_sha256),
                    replace(visual, association_sha256='abc'),
                    replace(visual, reprojection_p95_px=float('nan')),
                    replace(visual, holdout_inliers=0),
                    replace(visual, holdout_matches=5000)):
            with self.assertRaises(ValueError):
                m.accept(proof(verification=bad), epoch=0, expected_revision=baseline['revision'])
            self.assertEqual(m.snapshot(), baseline)
        self.assertEqual(m.snapshot(), baseline)
        accepted = m.accept(proof(), epoch=0, expected_revision=baseline['revision'])
        for contradiction in (proof('a', 'survey', 10., 20), proof('b', 'matcher', 10., 20),
                              proof('b', 'survey', 8.2, 20), proof('b', 'survey', 10., 8),
                              proof('b', 'survey', 10., 20, .2)):
            with self.subTest(contradiction=contradiction), self.assertRaises(ValueError):
                m.revoke('a'*64, contradiction, epoch=0, expected_revision=accepted['revision'])
            self.assertEqual(m.snapshot(), accepted)

    def test_timeout_disconnection_stale_and_capacity_are_atomic(self):
        m = self.make(max_frames=11, max_landmarks=12)
        original = self.route(m)
        with self.assertRaises(TimeoutError):
            m.accept(proof(), epoch=0, expected_revision=original['revision'],
                     deadline_ns=time.monotonic_ns()-1)
        with patch.object(global_loop.PoseGraph, 'optimize', side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                m.accept(proof(), epoch=0, expected_revision=original['revision'])
        with self.assertRaises(ValueError):
            append(m, original, 11)
        self.assertEqual(m.snapshot(), original)
        reconnect = m.reconnect(2, expected_revision=original['revision'])
        for epoch, revision in ((0, reconnect['revision']), (2, original['revision'])):
            with self.assertRaises(ValueError):
                m.accept(proof(), epoch=epoch, expected_revision=revision)
        self.assertEqual(m.snapshot(), reconnect)

    def test_nonfinite_corrupt_geometry_and_sql_rollback(self):
        self.assert_full_wal_migrates_and_preserves_atomic_frontier()
        m = self.make()
        original = self.route(m)
        for vector in ((float('inf'), 0., 0.), (False, 0., 0.), (1., 0.)):
            bad_frame = global_loop.LoopFrame('bad', 12, {'p': vector})
            with self.assertRaises(ValueError):
                m.append(bad_frame, RelativeEdge('image-10','bad',(1.,0.,0.),ZERO),
                         epoch=0, expected_revision=original['revision'])
        m.db.execute("CREATE TRIGGER fail_publication BEFORE UPDATE ON loop_graph_state "
                     "BEGIN SELECT RAISE(ABORT, 'injected write failure'); END")
        with self.assertRaisesRegex(Exception, 'injected write failure'):
            m.accept(proof(), epoch=0, expected_revision=original['revision'])
        m.db.execute('DROP TRIGGER fail_publication')
        self.assertEqual(m.snapshot(), original)
        accepted = m.accept(proof(), epoch=0, expected_revision=original['revision'])
        self.assertEqual(accepted['revision'], original['revision']+1)
        m.db.execute("UPDATE loop_graph_state SET payload='broken'")
        with self.assertRaisesRegex(ValueError, 'corrupt'):
            m.snapshot()
