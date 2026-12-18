"""Loopback-only, read-only view of bounded camera worker reply metadata."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import math
import os
from pathlib import Path
import re
import stat
import time

TAIL_LIMIT=256*1024
WEB_ROOT=Path(__file__).resolve().parent


def _snapshot(path, stale_after):
    result=dict(schema='aerospatial.studio-diagnostics/1',state='unavailable',
                latest_status=None,age_ms=None,segment=None,frames=None)
    try:
        fd=os.open(path,os.O_RDONLY|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_NOFOLLOW',0))
        with os.fdopen(fd,'rb') as file:
            observed=os.fstat(file.fileno())
            if not stat.S_ISREG(observed.st_mode):
                return result
            start=max(0,observed.st_size-TAIL_LIMIT)
            file.seek(start)
            data=file.read(observed.st_size-start)
            current=os.stat(path,follow_symlinks=False)
            if (current.st_dev,current.st_ino)!=(observed.st_dev,observed.st_ino) or current.st_size<observed.st_size:
                return result
        if not data:
            return dict(result,state='waiting')
        if not data.endswith(b'\n'):
            return dict(result,state='partial')
        rows=data.splitlines()
        if start and len(rows)<2:
            return dict(result,state='invalid')
        try:
            event=json.loads(rows[-1])
        except (ValueError,RecursionError):
            return dict(result,state='invalid')
        if not isinstance(event,dict) or type(event.get('status')) is not str:
            return dict(result,state='invalid')
        status=event['status']
        if status not in ('ready','accepted','rejected','reset','relocalization-candidate',
                          'relocalization-candidate-verified'):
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
        age=time.time_ns()-observed.st_mtime_ns
        if age<0:
            return dict(result,state='invalid')
        return dict(result,state='stale' if age>stale_after*1e9 else 'current',
                    latest_status=status,age_ms=min(age//1_000_000,2**31-1),segment=segment,frames=frames)
    except (OSError,ValueError,TypeError,RecursionError):
        return result


def listen(path, *, port=8765, stale_after=3.):
    if not math.isfinite(stale_after) or not .25<=stale_after<=60:
        raise ValueError('stale interval must be between .25 and 60 seconds')
    path=Path(path)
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
    parser.add_argument('camera_log',type=Path,help='local NDJSON replies from the camera worker')
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--stale-after',type=float,default=3.)
    args=parser.parse_args()
    try:
        with listen(args.camera_log,port=args.port,stale_after=args.stale_after) as server:
            print(f'http://127.0.0.1:{server.server_port}/',flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError,ValueError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
