"""Atomic durable civilian session merge through actual SQLite and coordinate checks."""
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

import numpy as np

from aerospatial_tools.metric_slam import MetricMap
from aerospatial_tools.submap_alignment import align_sessions
from aerospatial_tools.submap_catalog import AmbiguousSubmap, SubmapCatalog
from aerospatial_tools.online_map_merge import merge_sessions
from aerospatial_tools.submap_refresh import refresh_snapshot, snapshot_token


class OnlineMapMergeTests(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.directory=Path(work.name)
        self.catalog=self.directory/'catalog.db'
        rng=np.random.default_rng(33571)
        self.positions=rng.uniform(-.65,.65,(56,3))
        self.words=rng.integers(0,256,(56,32),np.uint8)
        theta=.4
        self.rotation=np.array([[np.cos(theta),-np.sin(theta),0],[np.sin(theta),np.cos(theta),0],[0,0,1.]])
        self.translation=np.array([1.1,-.4,.6])
        self.secondary=rng.uniform(-.75,.75,(12,3))
        self.secondary_words=rng.integers(0,256,(12,32),np.uint8)
        self.target=self.positions[:40]@self.rotation.T+self.translation
        self.put('source',self.positions,self.words)
        self.put('target',np.vstack((self.target,self.secondary)),np.vstack((self.words[:40],self.secondary_words)))
        with SubmapCatalog(self.catalog,read_only=True) as view:
            result=align_sessions(view,'source','target')
        self.source_hash=result.source_snapshot
        self.target_hash=result.target_snapshot
        # Separate surveyed controls, not coordinates or labels from any mapped point.
        controls=rng.uniform(-.8,.8,(24,3))
        self.evidence=dict(schema='aerospatial.independent-map-registration/1',units='meters',
                           source_frame='frame-source',target_frame='frame-target',
                           source_snapshot=self.source_hash,target_snapshot=self.target_hash,
                           references=[dict(id=f'fiducial-{i}',role='fit' if i<12 else 'holdout',
                                            source=point.tolist(),target=(point@self.rotation.T+self.translation).tolist())
                                       for i,point in enumerate(controls)])
        self.registration=self.directory/'registration.json'

    def make_map(self,name,points,words):
        path=self.directory/(name+'.sqlite3')
        labels=[f'p-{n:03}' for n in range(len(points))]
        with MetricMap(path,'rig') as store:
            for tick in (1,2):
                store.observe(tick,dict(zip(labels,points)),descriptors=dict(zip(labels,map(bytes,words))))
        return path

    def put(self,name,points,words):
        path=self.make_map(name,points,words)
        with SubmapCatalog(self.catalog) as view:
            view.add(path,session_id=name,frame_id='frame-'+name,calibration='rig',cell_m=5.0)

    def assertMergedCatalog(self):
        with SubmapCatalog(self.catalog,read_only=True) as view:
            # The original remains inspectable as lineage evidence, while the
            # active query must keep returning the merged target after reopen.
            self.assertEqual(snapshot_token(view,'source')['snapshot'],self.source_hash)
            self.assertEqual(view.db.execute('PRAGMA integrity_check').fetchone(),('ok',))
            self.assertEqual(view.db.execute('SELECT source,target FROM map_merge').fetchall(),
                             [('source','target')])
            pose=view.query(4,self.positions[20:],self.words[20:],calibration='rig')
            self.assertEqual((pose.session_id,pose.frame_id),('target','frame-target'))
            np.testing.assert_allclose(pose.pose.position,self.translation,atol=2e-7)

    def merge(self,view,**extra):
        evidence=json.dumps(self.evidence,allow_nan=False).encode()
        self.registration.write_bytes(evidence)
        options=dict(expected_source_snapshot=self.source_hash,expected_target_snapshot=self.target_hash,
                     registration_sha256=hashlib.sha256(evidence).hexdigest())
        options.update(extra)
        return merge_sessions(view,'source','target',self.registration,**options)

    def rows(self,view):
        return view.db.execute('SELECT id,payload,digest FROM map_session ORDER BY id').fetchall()

    def test_visible_atomically_in_active_query_and_survives_reopen(self):
        with SubmapCatalog(self.catalog,read_only=True) as view:
            old=self.rows(view)
            with self.assertRaises(AmbiguousSubmap):
                view.query(3,self.positions[:40],self.words[:40],calibration='rig')
        with SubmapCatalog(self.catalog) as view:
            result=self.merge(view)
            self.assertEqual(result['new_landmarks'],16)
            self.assertEqual(result['common_landmarks'],40)
            self.assertEqual(self.rows(view)[0],old[0])
            self.assertEqual(view.db.execute('PRAGMA integrity_check').fetchone(),('ok',))
        with SubmapCatalog(self.catalog,read_only=True) as view:
            pose=view.query(4,self.positions[20:],self.words[20:],calibration='rig')
            self.assertEqual((pose.session_id,pose.frame_id),('target','frame-target'))
            np.testing.assert_allclose(pose.pose.position,self.translation,atol=2e-7)
            self.assertEqual(pose.pose.inliers,len(self.positions[20:]))
        with SubmapCatalog(self.catalog) as view:
            with self.assertRaisesRegex(ValueError,'already.*merged'):
                self.merge(view)

    def rollback_args(self, receipt):
        return dict(expected_revision=receipt['rollback_revision'],
                    expected_target_snapshot=receipt['target_snapshot'])

    def test_committed_rollback_reopens_exact_target_and_reactivates_source(self):
        from aerospatial_tools.map_rollback import rollback_merge
        with SubmapCatalog(self.catalog) as view:
            original=self.rows(view)
            receipt=self.merge(view)
        self.assertMergedCatalog()  # independently reopen the committed union
        with SubmapCatalog(self.catalog) as view:
            report=rollback_merge(view,'source',**self.rollback_args(receipt))
            self.assertEqual(report['target_snapshot'],self.target_hash)
            self.assertEqual(report['source_snapshot'],self.source_hash)
        with SubmapCatalog(self.catalog,read_only=True) as view:
            self.assertEqual(self.rows(view),original)
            self.assertEqual(view.db.execute('PRAGMA integrity_check').fetchone(),('ok',))
            hit=view.query(5,self.positions[40:],self.words[40:],calibration='rig')
            self.assertEqual(hit.session_id,'source')
        with SubmapCatalog(self.catalog) as view:
            with self.assertRaisesRegex(ValueError,'no active merge'):
                rollback_merge(view,'source',**self.rollback_args(receipt))
            replacement=self.merge(view)
            self.assertEqual(replacement['target_snapshot'],receipt['target_snapshot'])
            self.assertNotEqual(replacement['rollback_revision'],receipt['rollback_revision'])
            with self.assertRaisesRegex(ValueError,'revision changed'):
                rollback_merge(view,'source',**self.rollback_args(receipt))
        self.assertMergedCatalog()

    def test_rollback_rejects_downstream_dependency_and_unwinds_newest_first(self):
        from aerospatial_tools.map_rollback import rollback_merge
        offset=np.array([.2,.3,.4])
        self.put('downstream',self.target+offset,self.words[:40])
        with SubmapCatalog(self.catalog,read_only=True) as view:
            downstream=snapshot_token(view,'downstream')['snapshot']
        with SubmapCatalog(self.catalog) as view:
            first=self.merge(view)
            evidence=dict(self.evidence,source_frame='frame-target',target_frame='frame-downstream',
                          source_snapshot=first['target_snapshot'],target_snapshot=downstream)
            evidence['references']=[dict(q,source=q['target'],target=(np.array(q['target'])+offset).tolist())
                                    for q in self.evidence['references']]
            raw=json.dumps(evidence,allow_nan=False).encode()
            self.registration.write_bytes(raw)
            later=merge_sessions(view,'target','downstream',self.registration,
                                 expected_source_snapshot=first['target_snapshot'],
                                 expected_target_snapshot=downstream,
                                 registration_sha256=hashlib.sha256(raw).hexdigest())
        with SubmapCatalog(self.catalog) as view:
            unchanged=self.rows(view)
            with self.assertRaisesRegex(ValueError,'downstream merge'):
                rollback_merge(view,'source',**self.rollback_args(first))
            self.assertEqual(self.rows(view),unchanged)
            rollback_merge(view,'target',**self.rollback_args(later))
        with SubmapCatalog(self.catalog) as view:
            rollback_merge(view,'source',**self.rollback_args(first))
        with SubmapCatalog(self.catalog,read_only=True) as view:
            self.assertEqual(snapshot_token(view,'downstream')['snapshot'],downstream)
            self.assertEqual(snapshot_token(view,'target')['snapshot'],self.target_hash)
            self.assertEqual(snapshot_token(view,'source')['snapshot'],self.source_hash)
            self.assertEqual(view.db.execute('SELECT count(*) FROM map_merge').fetchone(),(0,))

    def test_rollback_refuses_timeout_read_only_writer_contention_and_stale_snapshot(self):
        from aerospatial_tools.map_rollback import rollback_merge
        from time import perf_counter_ns
        with SubmapCatalog(self.catalog) as view:
            receipt=self.merge(view)
        args=self.rollback_args(receipt)
        with SubmapCatalog(self.catalog,read_only=True) as view:
            with self.assertRaisesRegex(ValueError,'idle writable'):
                rollback_merge(view,'source',**args)
        with SubmapCatalog(self.catalog) as view, SubmapCatalog(self.catalog) as competing:
            with self.assertRaises(TimeoutError):
                rollback_merge(view,'source',deadline_ns=perf_counter_ns(),**args)
            with self.assertRaisesRegex(ValueError,'snapshot changed'):
                rollback_merge(view,'source',**dict(args,expected_target_snapshot=self.target_hash))
            competing.db.execute('BEGIN IMMEDIATE')
            with self.assertRaisesRegex(sqlite3.OperationalError,'locked'):
                rollback_merge(view,'source',**args)
            competing.db.rollback()
            self.assertFalse(view.db.in_transaction)
        self.assertMergedCatalog()

    def test_rollback_survives_process_death_and_refuses_pre_revision_lineage(self):
        from aerospatial_tools.map_rollback import rollback_merge
        with SubmapCatalog(self.catalog) as view:
            receipt=self.merge(view)
        args=self.rollback_args(receipt)
        command=[sys.executable,'-c',"""
import json, os, sys
from aerospatial_tools.map_rollback import rollback_merge
from aerospatial_tools.submap_catalog import SubmapCatalog
with SubmapCatalog(sys.argv[1]) as catalog:
    catalog.db.create_function('crash_process',0,lambda: os._exit(42))
    catalog.db.execute('CREATE TEMP TRIGGER crash BEFORE DELETE ON map_merge BEGIN SELECT crash_process(); END')
    rollback_merge(catalog,'source',**json.loads(sys.argv[2]))
""",str(self.catalog),json.dumps(args)]
        crashed=subprocess.run(command,capture_output=True,text=True,timeout=15)
        self.assertEqual(crashed.returncode,42,crashed.stderr)
        self.assertMergedCatalog()
        with SubmapCatalog(self.catalog) as view:
            # Emulate the original on-disk schema without malformed payloads.
            with view.db:
                view.db.execute('DROP TABLE map_prior_revision')
            with self.assertRaisesRegex(ValueError,'no retained prior revision'):
                rollback_merge(view,'source',**args)
        self.assertMergedCatalog()

    def test_invalid_revision_and_failed_reactivation_leave_union_durable(self):
        from aerospatial_tools.map_rollback import rollback_merge
        with SubmapCatalog(self.catalog) as view:
            receipt=self.merge(view)
            args=self.rollback_args(receipt)
            db=view.db
            original=db.execute('SELECT payload FROM map_prior_revision WHERE source=?',('source',)).fetchone()[0]
            with db:
                db.execute('UPDATE map_prior_revision SET payload=? WHERE source=?',
                           (bytes([original[0]^1])+original[1:],'source'))
            with self.assertRaisesRegex(ValueError,'revision checksum'):
                rollback_merge(view,'source',**args)
            with db:
                db.execute('UPDATE map_prior_revision SET payload=? WHERE source=?',(original,'source'))
                db.execute("""CREATE TRIGGER veto_reactivation BEFORE DELETE ON map_merge
                              BEGIN SELECT RAISE(ABORT,'cannot reactivate'); END""")
            with self.assertRaisesRegex(sqlite3.IntegrityError,'cannot reactivate'):
                rollback_merge(view,'source',**args)
        self.assertMergedCatalog()
        with SubmapCatalog(self.catalog) as view:
            self.assertEqual(view.db.execute('SELECT count(*) FROM map_prior_revision').fetchone(),(1,))
            with view.db:
                view.db.execute('DROP TRIGGER veto_reactivation')
        command=[sys.executable,'-m','aerospatial_tools.map_rollback',str(self.catalog),
                 '--source','source','--expected-revision',args['expected_revision'],
                 '--expected-target-snapshot',args['expected_target_snapshot']]
        applied=subprocess.run(command,capture_output=True,text=True,timeout=15,check=True)
        self.assertEqual(json.loads(applied.stdout)['target_snapshot'],self.target_hash)
        again=subprocess.run(command,capture_output=True,text=True,timeout=15)
        self.assertNotEqual(again.returncode,0)
        self.assertEqual(again.stdout,'')
        self.assertIn('no active merge',again.stderr)

    def test_retired_source_refresh_is_rejected_by_preview_and_apply(self):
        capture=self.make_map('new-source',self.positions+[.001,0,0],self.words)
        args=dict(session='source',frame='frame-source',expected_sha=self.source_hash)
        with SubmapCatalog(self.catalog,read_only=True) as view:
            preview=refresh_snapshot(view,capture,**args)
        self.assertNotEqual(preview.next_snapshot,self.source_hash)
        with SubmapCatalog(self.catalog) as view:
            self.merge(view)
        before=self.catalog.read_bytes()
        with SubmapCatalog(self.catalog,read_only=True) as view:
            with self.assertRaisesRegex(ValueError,'merged source'):
                refresh_snapshot(view,capture,**args)
            self.assertFalse(view.db.in_transaction)
        with SubmapCatalog(self.catalog) as view:
            with self.assertRaisesRegex(ValueError,'merged source'):
                refresh_snapshot(view,capture,**args,apply=True,expected_next_sha=preview.next_snapshot)
            self.assertFalse(view.db.in_transaction)
        self.assertEqual(self.catalog.read_bytes(),before)
        self.assertMergedCatalog()

    def check_merge_during_refresh(self, *, apply):
        capture=self.make_map('new-source',self.positions+[.001,0,0],self.words)
        args=dict(session='source',frame='frame-source',expected_sha=self.source_hash)
        with SubmapCatalog(self.catalog,read_only=True) as view:
            preview=refresh_snapshot(view,capture,**args)
        self.assertNotEqual(preview.next_snapshot,self.source_hash)
        expected_after_merge=[]

        class CapturedAfterMerge:
            # Refresh has released the initial catalog read transaction when
            # it resolves the actual input path. Commit a real merge there,
            # before the refresh can begin its second SQLite transaction.
            def __fspath__(path_self):
                with SubmapCatalog(self.catalog) as competing:
                    self.merge(competing)
                expected_after_merge.append(self.catalog.read_bytes())
                return str(capture)

        with SubmapCatalog(self.catalog,read_only=not apply) as view:
            with self.assertRaisesRegex(ValueError,'merged source'):
                refresh_snapshot(view,CapturedAfterMerge(),**args,apply=apply,
                                 expected_next_sha=preview.next_snapshot)
            self.assertFalse(view.db.in_transaction)
        self.assertEqual(len(expected_after_merge),1)
        self.assertEqual(self.catalog.read_bytes(),expected_after_merge[0])
        self.assertMergedCatalog()

    def test_merge_during_apply_cannot_mutate_newly_retired_source(self):
        self.check_merge_during_refresh(apply=True)

    def test_merge_during_preview_rejects_newly_retired_source(self):
        self.check_merge_during_refresh(apply=False)

    def test_bad_or_stale_evidence_never_mutates(self):
        with SubmapCatalog(self.catalog) as view:
            old=self.rows(view)
            for kwargs in (dict(expected_source_snapshot='0'*64),
                           dict(registration_sha256='a'*64),
                           dict(maximum_landmarks=67),
                           dict(deadline_ns=1)):
                with self.subTest(kwargs=kwargs),self.assertRaises((ValueError,TimeoutError)):
                    self.merge(view,**kwargs)
                self.assertEqual(self.rows(view),old)
            for record in self.evidence['references'][12:]:
                record['target'][0]+=.3
            with self.assertRaisesRegex(ValueError,'holdout'):
                self.merge(view)
            self.assertEqual(self.rows(view),old)

    def test_storage_refusals_roll_back_and_allow_exact_retry(self):
        with SubmapCatalog(self.catalog,read_only=True) as view:
            old=self.rows(view)
            with self.assertRaisesRegex(ValueError,'writable'):
                self.merge(view)
        # Abort the write at SQLite's own trigger boundary after the
        # preceding lineage insert, rather than mocking the merge call.
        with SubmapCatalog(self.catalog) as view:
            view.db.execute("""CREATE TRIGGER veto_merge BEFORE UPDATE ON map_session
                            BEGIN SELECT RAISE(ABORT,'transaction write permission denied'); END""")
            with self.assertRaisesRegex(sqlite3.Error,'write permission denied'):
                self.merge(view)
            self.assertEqual(self.rows(view),old)
            self.assertFalse(view.db.in_transaction)
            self.assertIsNone(view.db.execute("SELECT name FROM sqlite_master WHERE name='map_merge'").fetchone())
            view.db.execute('DROP TRIGGER veto_merge')
            self.assertEqual(self.merge(view)['new_landmarks'],16)

    def test_process_death_between_lineage_insert_and_target_write_and_cli_resume(self):
        evidence=json.dumps(self.evidence).encode()
        self.registration.write_bytes(evidence)
        proof=hashlib.sha256(evidence).hexdigest()
        with SubmapCatalog(self.catalog,read_only=True) as view:
            old=self.rows(view)
        kill_script = """
import os,sys
from aerospatial_tools.submap_catalog import SubmapCatalog
from aerospatial_tools.online_map_merge import merge_sessions
from aerospatial_tools.submap_refresh import refresh_snapshot, snapshot_token
catalog, path, source, target, digest=sys.argv[1:]
with SubmapCatalog(catalog,require_existing=True) as view:
    view.db.create_function('process_exit',0,lambda: os._exit(93))
    view.db.execute('CREATE TEMP TRIGGER abrupt_exit BEFORE UPDATE ON map_session '
                    'BEGIN SELECT process_exit(); END')
    merge_sessions(view,'source','target',path,expected_source_snapshot=source,
                   expected_target_snapshot=target,registration_sha256=digest)
"""
        got=subprocess.run([sys.executable,'-c',kill_script,str(self.catalog),str(self.registration),
                            self.source_hash,self.target_hash,proof],capture_output=True,text=True,timeout=20)
        self.assertEqual(got.returncode,93,got.stderr)
        with SubmapCatalog(self.catalog,require_existing=True) as view:
            self.assertEqual(self.rows(view),old)
            self.assertEqual(view.db.execute('PRAGMA integrity_check').fetchone(),('ok',))
        command=[sys.executable,'-m','aerospatial_tools.online_map_merge',str(self.catalog),
                 '--source','source','--target','target','--source-snapshot',self.source_hash,
                 '--target-snapshot',self.target_hash,'--registration',str(self.registration),
                 '--registration-sha256',proof]
        result=subprocess.run(command,capture_output=True,text=True,timeout=20,check=True)
        self.assertEqual(json.loads(result.stdout)['status'],'merged')
        replay=subprocess.run(command,capture_output=True,text=True,timeout=20)
        self.assertEqual(replay.returncode,2,replay.stderr)
        self.assertEqual(replay.stdout,'')
        self.assertIn('already merged',replay.stderr)
        with SubmapCatalog(self.catalog,read_only=True) as view:
            self.assertEqual(self.rows(view)[0],old[0])

    def test_conflicting_registration_and_writer_contention_leave_target_unchanged(self):
        with SubmapCatalog(self.catalog) as view:
            old=self.rows(view)
            blocker=sqlite3.connect(self.catalog)
            try:
                blocker.execute('BEGIN IMMEDIATE')
                with self.assertRaisesRegex(sqlite3.Error,'locked'):
                    self.merge(view)
            finally:
                blocker.close()
            self.assertEqual(self.rows(view),old)
            # Even a self-consistent fitted and held-out survey matrix must
            # agree with the independently matched geometry in the catalog.
            for record in self.evidence['references']:
                record['target'][0]+=.3
            with self.assertRaisesRegex(ValueError,'contradicts'):
                self.merge(view)
            self.assertEqual(self.rows(view),old)
