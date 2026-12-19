"""Persistent, bounded RGB-D submap search across independent local sessions."""
from itertools import combinations, product
from contextlib import closing
from dataclasses import dataclass
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
from typing import TYPE_CHECKING
from zipfile import BadZipFile
from zlib import error as CompressionError

import numpy as np

from aerospatial_tools.landmark_search import (MAX_REFERENCE, AmbiguousFeatures, NoFeatureMatch, _revision,
                                                prepare_query, rgbd_features, solve_features)


if TYPE_CHECKING:
    from aerospatial_tools.metric_slam import Registration


_APP = 0x4153534D
_SESSIONS = 16
_LANDMARKS = 16384
_CELLS = 64
_WINDOW_LANDMARKS = 32768
_WIDTH = 56


class AmbiguousSubmap(ValueError):
    """More than one materially different pose or independent map frame fits."""


@dataclass(frozen=True)
class SubmapResult:
    session_id: str
    frame_id: str
    cell: tuple[int, int, int]
    pose: "Registration"
    agreeing_windows: int
    snapshot: str = ""


def _identity(value):
    if not isinstance(value,str) or re.fullmatch(r'[a-zA-Z0-9_.-]{1,96}',value) is None:
        raise ValueError('invalid session or coordinate frame identifier')
    return value


def _read_map(path, calibration):
    path=Path(path).resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        record=db.execute('SELECT calibration FROM metric_info WHERE id=1').fetchone()
        if record is None or record[0]!=calibration:
            raise ValueError('submap calibration mismatch')
        reviewed=bool(db.execute('SELECT 1 FROM visual_review LIMIT 1').fetchone())
        table='confirmed_points' if reviewed else 'metric_points'
        rows=db.execute("SELECT x,y,z,CASE WHEN typeof(descriptor)='blob' AND length(descriptor)=32 "
                        f"THEN descriptor END FROM {table} WHERE descriptor IS NOT NULL AND hits>=2 "
                        'ORDER BY id LIMIT ?',(_LANDMARKS+1,)).fetchall()
    if not 8<=len(rows)<=_LANDMARKS:
        raise ValueError('source map landmark count is outside catalog bounds')
    if any(type(row[3]) is not bytes or len(row[3])!=32 for row in rows):
        raise ValueError('invalid reference descriptors')
    cloud=np.asarray([row[:3] for row in rows],dtype='<f8')
    if not np.isfinite(cloud).all() or np.abs(cloud).max()>1e7:
        raise ValueError('invalid reference geometry')
    return cloud,b''.join(row[3] for row in rows),reviewed


def _tiles(cloud, edge):
    if type(edge) not in (float,int) or not .25<=edge<=100:
        raise ValueError('invalid submap edge length')
    coords=np.floor(cloud/edge).astype(np.int64)
    buckets={}
    for i,k in enumerate(coords):
        buckets.setdefault(tuple(map(int,k)),[]).append(i)
    if len(buckets)>_CELLS:
        raise ValueError('submap window count exceeds capacity; choose a larger edge')
    offsets=tuple(product((-1,0,1),repeat=3))
    total=0
    # Deduplicate neighborhoods with the same exact content. Using a halo
    # retains support around cell boundaries without assigning new origins.
    seen=set()
    for key in sorted(buckets):
        neighbors=tuple(sorted(k for a,b,c in offsets
                               if (k:=(key[0]+a,key[1]+b,key[2]+c)) in buckets))
        if neighbors in seen:
            continue
        seen.add(neighbors)
        indices=[i for k in neighbors for i in buckets[k]]
        total+=len(indices)
        if len(indices)>MAX_REFERENCE or total>_WINDOW_LANDMARKS:
            raise ValueError('submap search work exceeds capacity; split the session or adjust edge')
        if len(indices)>=8:
            yield key,np.asarray(indices,dtype=int)


def _checksum(session,frame,calibration,edge,size,reviewed,windows,work,payload):
    header=json.dumps([session,frame,calibration,edge,size,reviewed,windows,work],separators=(',',':')).encode()
    h=hashlib.sha256(header)
    h.update(payload)
    return h.digest()



def _inactive_sessions(db):
    """Validate retained lineage before hiding superseded originals from queries."""
    if db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='map_merge'").fetchone() is None:
        return set()
    rows=db.execute("""SELECT source,target,source_digest,prior_target_digest,merged_digest,registration_digest
                       FROM map_merge LIMIT ?""",(_SESSIONS,)).fetchall()
    if not rows:
        return set()
    if len(rows)>=_SESSIONS:
        raise ValueError('map merge lineage exceeds bounded capacity')
    sessions=dict(db.execute('SELECT id,digest FROM map_session LIMIT ?',(_SESSIONS+1,)))
    if len(sessions)>_SESSIONS:
        raise ValueError('map merge session capacity exceeded')
    lineage={}
    for source,target,digest,prior,combined,proof in rows:
        _identity(source)
        _identity(target)
        if (source in lineage or target not in sessions or sessions.get(source)!=digest or source==target
                or any(type(value) is not bytes or len(value)!=32 for value in (digest,prior,combined,proof))):
            raise ValueError('invalid map merge lineage')
        lineage[source]=target
    for source in lineage:
        seen=set()
        while source in lineage:
            if source in seen:
                raise ValueError('cyclic map merge lineage')
            seen.add(source)
            source=lineage[source]
    return set(lineage)


def _agree(a,b):
    if a.session_id!=b.session_id or a.frame_id!=b.frame_id:
        return False
    delta=float(np.trace(a.pose.rotation @ b.pose.rotation.T))
    angle=math.acos(float(np.clip((delta-1)/2,-1,1)))
    return np.linalg.norm(a.pose.position-b.pose.position)<=.06 and angle<=math.radians(2)


class SubmapCatalog:
    """Import immutable confirmed geometry; never writes a source map."""

    def __init__(self, path, *, read_only=False, require_existing=False):
        self.read_only=read_only
        path=Path(path)
        if path.is_symlink():
            raise ValueError('catalog must be a regular private file')
        if not read_only and not require_existing and not path.exists():
            try:
                fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            except FileExistsError:
                pass
            else:
                os.close(fd)
        if path.is_symlink() or not path.is_file() or (os.name=='posix' and path.stat().st_mode & 0o077):
            raise ValueError('catalog must be a regular private file (mode 0600 on POSIX)')
        uri=path.resolve().as_uri()+('?mode=ro' if read_only else '?mode=rw')
        self.db=sqlite3.connect(uri,uri=True,timeout=.5)
        try:
            if read_only:
                if self.db.execute('PRAGMA application_id').fetchone()[0]!=_APP:
                    raise ValueError('not a submap catalog')
            else:
                with self.db:
                    self.db.execute('BEGIN IMMEDIATE')
                    app=self.db.execute('PRAGMA application_id').fetchone()[0]
                    if app!=_APP and (app or self.db.execute('SELECT 1 FROM sqlite_master LIMIT 1').fetchone()):
                        raise ValueError('not a submap catalog')
                    self.db.execute('''CREATE TABLE IF NOT EXISTS map_session(
                                    id TEXT PRIMARY KEY, frame TEXT UNIQUE NOT NULL,
                                    calibration TEXT NOT NULL, cell_m REAL NOT NULL,
                                    landmarks INTEGER NOT NULL, reviewed INTEGER NOT NULL,
                                    window_count INTEGER NOT NULL, work INTEGER NOT NULL,
                                    payload BLOB NOT NULL, digest BLOB NOT NULL)''')
                    if not app:
                        self.db.execute(f'PRAGMA application_id={_APP}')
        except BaseException:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self,*_):
        self.db.close()

    def add(self, source, *, session_id, frame_id, calibration, cell_m=3.0):
        if self.read_only or self.db.in_transaction or type(calibration) is not str or not 1<=len(calibration)<=128:
            raise ValueError('invalid catalog import')
        session_id,frame_id=_identity(session_id),_identity(frame_id)
        cloud, desc, reviewed=_read_map(source,calibration)
        windows=list(_tiles(cloud,cell_m))
        if not windows:
            raise ValueError('no submap has sufficient landmark support')
        payload=cloud.tobytes()+desc
        cell_m=float(cell_m)
        count=len(cloud)
        review=int(reviewed)
        windows_count=len(windows)
        window_work=sum(len(indices) for _,indices in windows)
        digest=_checksum(session_id,frame_id,calibration,cell_m,count,review,windows_count,window_work,payload)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            sessions,landmarks=self.db.execute('SELECT count(*),coalesce(sum(landmarks),0) FROM map_session').fetchone()
            if sessions>=_SESSIONS or count+landmarks>_LANDMARKS:
                raise ValueError('catalog capacity exceeded')
            if self.db.execute("SELECT 1 FROM map_session WHERE id=? OR frame=?",(session_id,frame_id)).fetchone():
                raise ValueError('session or coordinate frame already registered')
            inactive=_inactive_sessions(self.db)
            existing=self.db.execute('SELECT id,window_count,work FROM map_session WHERE calibration=?',(calibration,))
            costs=[(windows,work) for stored,windows,work in existing if stored not in inactive]
            old_windows=sum(windows for windows,_ in costs)
            old_work=sum(work for _,work in costs)
            if old_windows+windows_count>_CELLS or old_work+window_work>_WINDOW_LANDMARKS:
                raise ValueError('combined catalog work exceeds capacity')
            self.db.execute('INSERT INTO map_session VALUES(?,?,?,?,?,?,?,?,?,?)',
                            (session_id,frame_id,calibration,cell_m,count,review,windows_count,window_work,payload,digest))
        return count,windows_count

    def query(self, time_ns, points, descriptors, *, calibration, tolerance=.08):
        return self._query(time_ns,points,descriptors,calibration=calibration,tolerance=tolerance)

    def query_cross_rig(self,time_ns,points,descriptors,*,calibration,source,target,
                        registration,registration_sha256,tolerance=.08):
        """Search exactly one independently registered foreign target, in its metric frame."""
        from aerospatial_tools.submap_alignment import align_sessions
        if registration is None or registration_sha256 is None:
            raise ValueError('cross-rig query requires a registration file and trusted digest')
        stamp=_revision(self.db)
        proof=align_sessions(self,source,target,registration=registration,
                             registration_sha256=registration_sha256)
        if calibration!=proof.source_calibration:
            raise ValueError('query calibration does not match the registered source')
        return self._query(time_ns,points,descriptors,calibration=proof.calibration,tolerance=tolerance,
                           target_evidence=(proof.target_session,proof.target_snapshot,stamp))

    def _query(self,time_ns,points,descriptors,*,calibration,tolerance,target_evidence=None):
        if self.db.in_transaction or type(calibration) is not str or not 1<=len(calibration)<=128:
            raise ValueError('invalid catalog query')
        query,desc=prepare_query(time_ns,points,descriptors,tolerance)
        self.db.execute('BEGIN')
        try:
            stamp=_revision(self.db)
            inactive=sorted(_inactive_sessions(self.db))
            clause='' if not inactive else ' AND id NOT IN ('+','.join('?' for _ in inactive)+')'
            bindings=(calibration,*inactive)
            if target_evidence is not None:
                session_id,expected_snapshot,expected_stamp=target_evidence
                if stamp!=expected_stamp:
                    raise ValueError('catalog changed after cross-rig validation; retry')
                clause+=' AND id=? AND digest=?'
                bindings+=session_id,bytes.fromhex(expected_snapshot)
            rows=self.db.execute('''SELECT id,frame,calibration,cell_m,landmarks,reviewed,
                                          window_count,work,length(payload),length(digest)
                                   FROM map_session WHERE calibration=?'''+clause+' ORDER BY id LIMIT ?',
                                 (*bindings,_SESSIONS+1)).fetchall()
            if not rows:
                raise NoFeatureMatch('no catalog session for calibration')
            if len(rows)>_SESSIONS or any(type(r[4]) is not int or not 8<=r[4]<=_LANDMARKS or
                                         r[5] not in (0,1) or type(r[6]) is not int or not 1<=r[6]<=_CELLS or
                                         type(r[7]) is not int or not 8<=r[7]<=_WINDOW_LANDMARKS or
                                         r[8]!=r[4]*_WIDTH or r[9]!=32 for r in rows):
                raise ValueError('invalid catalog metadata')
            if (sum(r[4] for r in rows)>_LANDMARKS or sum(r[6] for r in rows)>_CELLS
                    or sum(r[7] for r in rows)>_WINDOW_LANDMARKS):
                raise ValueError('catalog capacity exceeded')
            snapshots=[]
            snapshot_key=hashlib.sha256(b'AeroSpatial submap search set v1')
            for session,frame,cal,cell,n,review,n_windows,n_work,_,_ in rows:
                _identity(session)
                _identity(frame)
                payload,digest=self.db.execute('SELECT payload,digest FROM map_session WHERE id=?',(session,)).fetchone()
                if type(payload) is not bytes or _checksum(session,frame,cal,cell,n,review,n_windows,n_work,payload)!=digest:
                    raise ValueError('catalog snapshot checksum mismatch')
                snapshot_key.update(digest)
                snapshots.append((session,frame,cell,n,n_windows,n_work,payload))
        finally:
            self.db.rollback()
        winners=[]
        obscured=False
        work=windows=0
        for session,frame,cell,n,n_windows,n_work,payload in snapshots:
            cluster=np.frombuffer(payload,dtype='<f8',count=3*n).reshape(-1,3)
            if not np.isfinite(cluster).all() or np.abs(cluster).max()>1e7:
                raise ValueError('invalid catalog coordinates')
            words=np.frombuffer(payload,dtype=np.uint8,offset=24*n).reshape(-1,32)
            tiles=list(_tiles(cluster,cell))
            if len(tiles)!=n_windows or sum(len(q) for _,q in tiles)!=n_work:
                raise ValueError('catalog window metadata mismatch')
            for key,indices in tiles:
                work+=len(indices)
                windows+=1
                if work>_WINDOW_LANDMARKS or windows>_CELLS:
                    raise ValueError('catalog query work exceeds capacity')
                try:
                    pose=solve_features(time_ns,query,desc,cluster[indices],words[indices],tolerance)
                except NoFeatureMatch:
                    continue
                except AmbiguousFeatures:
                    obscured=True
                    continue
                winners.append(SubmapResult(session,frame,key,pose,0))
        if _revision(self.db)!=stamp:
            raise ValueError('catalog changed during query; retry')
        if obscured:
            raise AmbiguousSubmap('strong aliases make an alternative submap pose unresolved')
        if not winners:
            raise NoFeatureMatch('no submap has a verified match')
        if any(not _agree(a,b) for a,b in combinations(winners,2)):
            raise AmbiguousSubmap('multiple independent submap poses fit; no pose selected')
        top=min(winners,key=lambda w:(-w.pose.inliers,w.pose.rms_m,w.session_id,w.cell))
        return SubmapResult(top.session_id,top.frame_id,top.cell,top.pose,len(winners),snapshot_key.hexdigest())


def main():
    from aerospatial_tools.camera_stream import _archive
    cli=argparse.ArgumentParser(description=__doc__)
    commands=cli.add_subparsers(dest='command',required=True)
    add=commands.add_parser('add')
    add.add_argument('catalog',type=Path)
    add.add_argument('map',type=Path)
    add.add_argument('--session',required=True)
    add.add_argument('--frame',required=True)
    add.add_argument('--calibration',required=True)
    add.add_argument('--cell-m',type=float,default=3.)
    find=commands.add_parser('query')
    find.add_argument('catalog',type=Path)
    find.add_argument('frame',type=Path)
    find.add_argument('--calibration',required=True)
    find.add_argument('--cross-rig-source')
    find.add_argument('--cross-rig-target')
    find.add_argument('--registration',type=Path)
    find.add_argument('--registration-sha256')
    find.add_argument('--time-ns',required=True,type=int)
    args=cli.parse_args()
    try:
        if args.command=='add':
            with SubmapCatalog(args.catalog) as catalog:
                count,windows=catalog.add(args.map,session_id=args.session,frame_id=args.frame,
                                          calibration=args.calibration,cell_m=args.cell_m)
            output=dict(session_id=args.session,frame_id=args.frame,landmarks=count,windows=windows)
        else:
            with _archive(args.frame,({'luma','depth_m','intrinsics'},)) as data:
                points,desc=rgbd_features(data['luma'],data['depth_m'],data['intrinsics'])
            with SubmapCatalog(args.catalog,read_only=True) as catalog:
                directed=(args.cross_rig_source,args.cross_rig_target,args.registration,
                          args.registration_sha256)
                if any(value is not None for value in directed):
                    if any(value is None for value in directed):
                        raise ValueError('cross-rig query requires source, target, registration and digest')
                    hit=catalog.query_cross_rig(args.time_ns,points,desc,calibration=args.calibration,
                                                source=args.cross_rig_source,target=args.cross_rig_target,
                                                registration=args.registration,
                                                registration_sha256=args.registration_sha256)
                else:
                    hit=catalog.query(args.time_ns,points,desc,calibration=args.calibration)
            output=dict(mode='read-only-submap-candidate',session_id=hit.session_id,frame_id=hit.frame_id,
                        cell=hit.cell,agreeing_windows=hit.agreeing_windows,time_ns=str(hit.pose.timestamp_ns),
                        rotation=hit.pose.rotation.tolist(),position_m=hit.pose.position.tolist(),
                        inliers=hit.pose.inliers,rms_m=hit.pose.rms_m)
    except (ValueError, OSError, sqlite3.Error, EOFError, BadZipFile, CompressionError) as exc:
        cli.error(str(exc))
    print(json.dumps(output,allow_nan=False))


if __name__=='__main__':
    main()
