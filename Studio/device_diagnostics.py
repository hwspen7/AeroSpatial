"""Bounded viewer state for opt-in native target console observations."""
import re
import time

MARKER=b'AEROSPATIAL_DIAGNOSTIC '
SCHEMA='aerospatial.device-diagnostics/1'
_REQUIRED={'schema','stream','sequence','observed_unix_ms','device_uptime_ns','source','connected',
           'decoded_frames','callback_failures','thermal_level','includes_exposure_time','hardware_attested'}
_ID=re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z')


def _int(v,minimum,maximum):
    return type(v) is int and minimum<=v<=maximum


class DeviceConsole:
    def __init__(self):
        self.recent=None
        self.retired=set()

    def update(self,state,record,stale_after):
        # Never expose the randomized stream ID, timestamps, or the raw log.
        def result(status,**public):
            return dict(schema='aerospatial.studio-device-status/1',state=status,
                        includes_exposure_time=False,hardware_attested=False,**public)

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
                if (record['stream'] in self.retired or len(self.retired)>=512 or
                        record['observed_unix_ms']<=old['observed_unix_ms']):
                    return result('replayed')
                self.retired.add(old['stream'])
        self.recent=record
        status=('simulation' if record['source']=='simulation' else
                'current' if record['connected'] else 'disconnected')
        return result(status,decoded_frames=record['decoded_frames'],
                      callback_failures=record['callback_failures'],thermal_level=record['thermal_level'])
