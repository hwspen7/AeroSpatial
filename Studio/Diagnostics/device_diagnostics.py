"""Bounded viewer state for opt-in native target console observations."""
from dataclasses import dataclass
import json
import os
import re
import stat
import time

MARKER=b'AEROSPATIAL_DIAGNOSTIC '
SCHEMA='aerospatial.device-diagnostics/1'
_REQUIRED={'schema','stream','sequence','observed_unix_ms','device_uptime_ns','source','connected',
           'decoded_frames','callback_failures','thermal_level','includes_exposure_time','hardware_attested'}
_ID=re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z')


def _int(v,minimum,maximum):
    return type(v) is int and minimum<=v<=maximum


@dataclass(frozen=True)
class TrustedSession:
    generation: int
    stream: str
    start_unix_ms: int

    def valid(self):
        return (_int(self.generation,1,2**53-1)
                and type(self.stream) is str and _ID.fullmatch(self.stream) is not None
                and _int(self.start_unix_ms,1,2**53-1))


def _unique_fields(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError('duplicate enrollment field')
        result[key]=value
    return result


def read_trusted_session(path):
    """Read the bounded, operator-owned enrollment; never parse it from a device log."""
    try:
        advertised=os.stat(path,follow_symlinks=False)
        if not stat.S_ISREG(advertised.st_mode):
            return None
        fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
        with os.fdopen(fd,'rb') as stream:
            observed=os.fstat(stream.fileno())
            if (not stat.S_ISREG(observed.st_mode) or observed.st_nlink!=1
                    or not 1<=observed.st_size<=1024
                    or (observed.st_dev,observed.st_ino)!=(advertised.st_dev,advertised.st_ino)
                    or os.name=='posix' and (observed.st_uid!=os.geteuid() or observed.st_mode&0o077)):
                return None
            data=stream.read(1025)
            current=os.stat(path,follow_symlinks=False)
            if ((current.st_dev,current.st_ino,current.st_size,current.st_mtime_ns)!=
                (observed.st_dev,observed.st_ino,observed.st_size,observed.st_mtime_ns)
                or len(data)!=observed.st_size):
                return None
        values=json.loads(data,object_pairs_hook=_unique_fields)
        if not isinstance(values,dict) or set(values)!={'generation','stream','start_unix_ms'}:
            return None
        enrollment=TrustedSession(**values)
        return enrollment if enrollment.valid() else None
    except (OSError,ValueError,RecursionError):
        return None


class DeviceConsole:
    def __init__(self, *, trusted=False):
        self.recent=None
        self.retired=set()
        self.trusted=trusted
        self.enrollment=None

    def update(self,state,record,stale_after, *, enrollment=None):
        # Never expose the randomized stream ID, timestamps, or the raw log.
        def result(status,**public):
            return dict(schema='aerospatial.studio-device-status/1',state=status,
                        includes_exposure_time=False,hardware_attested=False,**public)

        if self.trusted:
            if not isinstance(enrollment,TrustedSession) or not enrollment.valid():
                return result('unavailable')
            if self.enrollment!=enrollment:
                previous=self.enrollment
                if previous is not None and (
                    enrollment.generation<=previous.generation
                    or enrollment.stream==previous.stream
                    or enrollment.start_unix_ms<=previous.start_unix_ms
                    or (self.recent is not None and enrollment.start_unix_ms<=self.recent['observed_unix_ms'])
                ):
                    return result('replayed')
                if enrollment.start_unix_ms>time.time_ns()//1_000_000:
                    return result('invalid')
                self.enrollment=enrollment
                self.recent=None
        if state!='record':
            return result(state)
        if (set(record)!=_REQUIRED or record['schema']!=SCHEMA
                or type(record['stream']) is not str or not _ID.fullmatch(record['stream'])
                or not _int(record['sequence'],1,2**53-1)
                or not _int(record['observed_unix_ms'],1,2**53-1)
                or record['source'] not in ('device-adapter','simulation')
                or type(record['connected']) is not bool or record['source']=='simulation' and record['connected']
                or record['includes_exposure_time'] is not False or record['hardware_attested'] is not False
                or any(not _int(record[k],0,2**53-1) for k in ('decoded_frames','callback_failures'))
                or not _int(record['thermal_level'],0,3)):
            return result('invalid')
        uptime=record['device_uptime_ns']
        if type(uptime) is not str or re.fullmatch(r'[1-9][0-9]{0,18}',uptime) is None or int(uptime)>=2**63:
            return result('invalid')
        now=time.time_ns()//1_000_000
        elapsed=now-record['observed_unix_ms']
        if self.trusted and (record['stream']!=enrollment.stream
                              or record['observed_unix_ms']<enrollment.start_unix_ms):
            return result('replayed')
        if elapsed<0:
            return result('invalid')
        if elapsed>stale_after*1_000:
            return result('stale')
        if self.recent is not None:
            old=self.recent
            if record['stream']==old['stream']:
                if record['source']!=old['source']:
                    return result('invalid')
                if (record['sequence']<old['sequence'] or
                        record['sequence']==old['sequence'] and record!=old):
                    return result('replayed')
                if record['sequence']>old['sequence'] and (
                        int(uptime)<=int(old['device_uptime_ns']) or
                        record['observed_unix_ms']<=old['observed_unix_ms']):
                    return result('replayed')
            else:
                if (record['stream'] in self.retired or
                        record['observed_unix_ms']<=old['observed_unix_ms']):
                    return result('replayed')
                if len(self.retired)>=512:
                    return result('rotation-required')
                self.retired.add(old['stream'])
        self.recent=record
        status=('simulation' if record['source']=='simulation' else
                'current' if record['connected'] else 'disconnected')
        return result(status,decoded_frames=record['decoded_frames'],
                      callback_failures=record['callback_failures'],thermal_level=record['thermal_level'])
