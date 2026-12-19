"""Loopback-only view of bounded camera reply and native graph profile metadata."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import math
import os
from pathlib import Path
import re
import stat
import time

try:
    from .device_diagnostics import DeviceConsole, MARKER, read_trusted_session
    from .host_sources import HostSources
except ImportError:
    if __package__:
        raise
    if __name__ == '__main__':
        from device_diagnostics import DeviceConsole, MARKER, read_trusted_session
        from host_sources import HostSources
    else:
        from Studio.device_diagnostics import DeviceConsole, MARKER, read_trusted_session
        from Studio.host_sources import HostSources

if __name__ == '__main__' and not __package__:
    from diagnostic_history import DiagnosticHistory, read_clock_binding
else:
    from Studio.diagnostic_history import DiagnosticHistory, read_clock_binding


TAIL_LIMIT=256*1024
WEB_ROOT=Path(__file__).resolve().parent


def _unique_fields(pairs):
    result={}
    for name,value in pairs:
        if name in result:
            raise ValueError('duplicate log field')
        result[name]=value
    return result


def _latest_json_line(path, *, marker=None):
    if path is None:
        return 'unavailable',None,None
    try:
        fd=os.open(path,os.O_RDONLY|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_NOFOLLOW',0))
        with os.fdopen(fd,'rb') as file:
            observed=os.fstat(file.fileno())
            if not stat.S_ISREG(observed.st_mode):
                return 'unavailable',None,None
            start=max(0,observed.st_size-TAIL_LIMIT)
            file.seek(start)
            data=file.read(observed.st_size-start)
            current=os.stat(path,follow_symlinks=False)
            if (current.st_dev,current.st_ino)!=(observed.st_dev,observed.st_ino) or current.st_size<observed.st_size:
                return 'unavailable',None,None
        if not data:
            return 'waiting',None,None
        if not data.endswith(b'\n'):
            return 'partial',None,None
        rows=data.splitlines()
        if start and len(rows)<2:
            return 'invalid',None,None
        if marker is None:
            line=rows[-1]
        else:
            if start:
                rows=rows[1:]  # The bounded tail can start midway through a record.
            line=next((row.split(marker,1)[1] for row in reversed(rows) if marker in row),None)
            if line is None:
                return 'waiting',None,None
            if len(line)>4096:
                return 'invalid',None,None
        event=json.loads(line,object_pairs_hook=_unique_fields)
        if not isinstance(event,dict):
            return 'invalid',None,None
        age=time.time_ns()-observed.st_mtime_ns
        if age<0:
            return 'invalid',None,None
        return 'record',event,age
    except OSError:
        return 'unavailable',None,None
    except (ValueError,TypeError,RecursionError):
        return 'invalid',None,None


def _snapshot(path, stale_after):
    result=dict(schema='aerospatial.studio-diagnostics/1',state='unavailable',
                latest_status=None,age_ms=None,segment=None,frames=None)
    state,event,age=_latest_json_line(path)
    if state!='record':
        return dict(result,state=state)
    if type(event.get('status')) is not str:
        return dict(result,state='invalid')
    status=event['status']
    map_anchor=status in ('map-anchor-proposal','map-anchor-verified')
    if status not in ('ready','accepted','rejected','reset','relocalization-candidate',
                      'relocalization-candidate-verified') and not map_anchor:
        return dict(result,state='invalid')
    segment=event.get('segment')
    if segment is not None and (type(segment) is not int or not 1<=segment<=2**32-1):
        return dict(result,state='invalid')
    frames=None
    if status=='accepted':
        captures=event.get('exposure_ns')
        if (segment is None or not isinstance(captures,list) or not 1<=len(captures)<=5 or
                any(type(t) is not str or re.fullmatch(r'[1-9][0-9]{0,18}',t) is None for t in captures)):
            return dict(result,state='invalid')
        ticks=[int(t) for t in captures]
        if ticks[-1]>=2**63 or any(a>=b for a,b in zip(ticks,ticks[1:])):
            return dict(result,state='invalid')
        frames=len(captures)
    expired=False
    if map_anchor:
        ticks=[event.get(key) for key in ('anchor_exposure_ns','expires_monotonic_ns')]
        if (segment is None or any(type(t) is not str or re.fullmatch(r'[1-9][0-9]{0,18}',t) is None for t in ticks)):
            return dict(result,state='invalid')
        stamp,expiry=map(int,ticks)
        now=time.perf_counter_ns()
        if not (stamp<=now and 0<=expiry-stamp<=60_000_000_000 and expiry<2**63):
            return dict(result,state='invalid')
        expired=now>expiry
    return dict(result,state='stale' if expired or age>stale_after*1e9 else 'current',
                latest_status=status,age_ms=min(age//1_000_000,2**31-1),segment=segment,frames=frames)


_PROFILE_KEYS=('samples','breaches','maximum_ns','p95_upper_ns','p99_upper_ns')


def _graph_snapshot(path,stale_after):
    result=dict(schema='aerospatial.studio-graph-profile/1',state='unavailable',nodes=[],
                counts_are_published_outputs=False)
    state,event,age=_latest_json_line(path)
    if state!='record':
        return dict(result,state=state)
    if age>stale_after*1e9:
        return dict(result,state='stale')
    rows=event.get('nodes')
    if event.get('schema')!='aerospatial.graph-profile/1' or not isinstance(rows,list) or not 1<=len(rows)<=64:
        return dict(result,state='invalid')
    nodes=[]
    identifiers=set()
    for row in rows:
        if not isinstance(row,dict):
            return dict(result,state='invalid')
        name=row.get('name')
        values=[row.get(key) for key in _PROFILE_KEYS]
        if (type(name) is not str or re.fullmatch(r'[A-Za-z0-9_.-]{1,96}',name) is None
                or name in identifiers or any(type(v) is not str or re.fullmatch(r'0|[1-9][0-9]{0,19}',v) is None
                                            for v in values)):
            return dict(result,state='invalid')
        samples,breaches,maximum,p95,p99=map(int,values)
        if (max(samples,breaches,maximum,p95,p99)>=2**64 or breaches>samples or p95>p99
                or not samples and any((breaches,maximum,p95,p99))):
            return dict(result,state='invalid')
        identifiers.add(name)
        nodes.append(dict(name=name,**dict(zip(_PROFILE_KEYS,values))))
    return dict(result,state='current',nodes=nodes)



def _committed_camera(path, checkpoint, key):
    schema='aerospatial.studio-camera-commit/1'
    if path is None or checkpoint is None:
        return dict(schema=schema,state='unavailable')
    state,event,_=_latest_json_line(path)
    if state!='record':
        return dict(schema=schema,state=state)
    if event.get('status')!='accepted':
        return dict(schema=schema,state='not-accepted')
    from aerospatial_tools.camera_checkpoint import CameraCheckpoint
    try:
        # Read the intact, transactionally consistent acknowledgement and its
        # checked payload. Do not inspect a live estimator or expose either.
        with CameraCheckpoint(checkpoint,read_only=True,encryption_key=key) as store:
            record=store.load_versioned()
        if record is None:
            return dict(schema=schema,state='waiting')
        def canonical(value):
            return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)
        matched=canonical(event)==canonical(record[2])
        # The log and SQLite are independent files. Refuse a batch that
        # changed during the check; the result is not an ongoing guarantee.
        after,current,_=_latest_json_line(path)
        if after!='record' or canonical(current)!=canonical(event):
            return dict(schema=schema,state='changed')
        return dict(schema=schema,state='matched' if matched else 'mismatch')
    except (ValueError,OSError,RecursionError,ImportError):
        return dict(schema=schema,state='unavailable')


def listen(path, *, graph_log=None, device_log=None, device_session=None,
           device_history_clock=None, checkpoint=None, checkpoint_key=None,
           host_sources=(), host_frontiers=(), port=8765, stale_after=3.):
    if not math.isfinite(stale_after) or not .25<=stale_after<=60:
        raise ValueError('stale interval must be between .25 and 60 seconds')
    path=Path(path) if path is not None else None
    graph_log=Path(graph_log) if graph_log is not None else None
    device_log=Path(device_log) if device_log is not None else None
    device_session=Path(device_session) if device_session is not None else None
    if device_session is not None and (device_log is None or device_session.absolute()==device_log.absolute()):
        raise ValueError('device enrollment requires an independent device log')
    target=DeviceConsole(trusted=device_session is not None)
    device_history_clock=Path(device_history_clock) if device_history_clock is not None else None
    if device_history_clock is not None and (device_log is None or
            device_history_clock.absolute()==device_log.absolute() or
            device_session is not None and device_history_clock.absolute()==device_session.absolute()):
        raise ValueError('device history clock requires an independent calibration file')
    timeline=DiagnosticHistory()
    checkpoint=Path(checkpoint) if checkpoint is not None else None
    if (checkpoint is not None and path is None or
            checkpoint_key is not None and checkpoint is None):
        raise ValueError('checkpoint verification requires a camera log and matching options')
    hosts=HostSources(host_sources,frontier_paths=host_frontiers)
    assets={route:(WEB_ROOT/name).read_bytes() for route,name in
            (('/', 'index.html'),('/index.html','index.html'),('/graph.html','graph.html'))}

    class Server(HTTPServer):
        def get_request(self):
            socket,address=super().get_request()
            socket.settimeout(2)
            return socket,address

    class View(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            expected=f'127.0.0.1:{self.server.server_port}'
            if (self.headers.get_all('Host')!=[expected] or
                    self.headers.get('Origin') not in (None,'http://'+expected)):
                self.send_error(403)
                return
            if self.path=='/api/diagnostics':
                body=json.dumps(_snapshot(path,stale_after),allow_nan=False).encode()
                kind='application/json'
            elif self.path=='/api/graph-profile':
                body=json.dumps(_graph_snapshot(graph_log,stale_after),allow_nan=False).encode()
                kind='application/json'
            elif self.path=='/api/device-diagnostics':
                state,event,_=_latest_json_line(device_log,marker=MARKER)
                enrollment=read_trusted_session(device_session) if device_session is not None else None
                public=target.update(state,event,stale_after,enrollment=enrollment)
                timeline.observe(public,event,clock=read_clock_binding(device_history_clock))
                body=json.dumps(dict(public,history=timeline.snapshot()),allow_nan=False).encode()
                kind='application/json'
            elif self.path=='/api/external-sources':
                body=json.dumps(dict(schema='aerospatial.studio-host-sources/1',
                                     sources=hosts.snapshot(stale_after)),allow_nan=False).encode()
                kind='application/json'
            elif self.path.startswith('/api/external-map/'):
                _,scene=hosts.get(self.path[len('/api/external-map/'):],stale_after)
                if scene is None:
                    self.send_error(404)
                    return
                body=json.dumps(scene,allow_nan=False).encode()
                kind='application/json'
            elif self.path=='/api/committed-camera':
                if self.headers.get_all('X-AeroSpatial-Studio')!=['checkpoint-review']:
                    self.send_error(403)
                    return
                body=json.dumps(_committed_camera(path,checkpoint,checkpoint_key),allow_nan=False).encode()
                kind='application/json'
            elif self.path in assets:
                body=assets[self.path]
                kind='text/html; charset=utf-8'
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type',kind)
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',
                             "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                             "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (OSError,TimeoutError):
                pass

    return Server(('127.0.0.1',port),View)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('camera_log',type=Path,nargs='?',help='local NDJSON replies from the camera worker')
    parser.add_argument('--graph-log',type=Path,help='local NDJSON snapshots from the native graph profiler')
    parser.add_argument('--device-log',type=Path,help='opt-in native target console diagnostics log')
    parser.add_argument('--device-session',type=Path,help='private owner-enrolled device session file for trusted rotation')
    parser.add_argument('--device-history-clock',type=Path,help='private two-anchor device-to-map calibration')
    parser.add_argument('--checkpoint',type=Path,help='verify the latest reply against a private checkpoint (read-only)')
    parser.add_argument('--checkpoint-key-file',type=Path,help='private key for the selected encrypted checkpoint')
    parser.add_argument('--host-source',action='append',default=[],metavar='ID=PATH',
                        help='repeat to enroll independent private host snapshots')
    parser.add_argument('--host-frontier',action='append',default=[],metavar='ID=PATH',
                        help='repeat to bind explicitly initialized private durable state to enrolled sources')
    parser.add_argument('--initialize-host-frontier',action='store_true',
                        help='initialize one enrolled host frontier, refuse replacement, and exit')
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--stale-after',type=float,default=3.)
    args=parser.parse_args()
    if args.camera_log is None and args.graph_log is None and args.device_log is None and not args.host_source:
        parser.error('provide a camera, graph, or target device diagnostics log')
    try:
        def bindings(values, option):
            rows = [value.split('=',1) for value in values]
            if any(len(fields)!=2 or not fields[0] or not fields[1] for fields in rows):
                raise ValueError(option + ' must be ID=PATH')
            return rows

        source_paths=bindings(args.host_source,'host source')
        frontier_paths=bindings(args.host_frontier,'host frontier')
        if args.initialize_host_frontier:
            if len(source_paths)!=1 or len(frontier_paths)!=1 or source_paths[0][0]!=frontier_paths[0][0]:
                raise ValueError('initialization needs one host source and one frontier with the same ID')
            HostSources.initialize_frontier(source_paths[0][0],source_paths[0][1],frontier_paths[0][1])
            return
        key=None
        if args.checkpoint_key_file is not None:
            from aerospatial_tools.checkpoint_crypto import read_key_file
            key=read_key_file(args.checkpoint_key_file)
        with listen(args.camera_log,graph_log=args.graph_log,device_log=args.device_log,device_session=args.device_session,
                    device_history_clock=args.device_history_clock,checkpoint=args.checkpoint,
                    checkpoint_key=key,host_sources=source_paths,host_frontiers=frontier_paths,
                    port=args.port,stale_after=args.stale_after) as server:
            print(f'http://127.0.0.1:{server.server_port}/',flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError,ValueError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
