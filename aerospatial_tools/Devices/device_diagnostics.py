"""Expose measured-versus-required values without making an acceptance decision."""

import json
from math import isfinite
import re

from . import device_workspace as workspace


def _numeric(value):
    return value if type(value) in (float,int) and isfinite(value) else None


def _ns(value):
    return int(value) if type(value) is str and re.fullmatch(r'[0-9]{1,19}',value) else None


def _gap(rows):
    stamps=[_ns(row.get('time_ns')) for row in rows if type(row) is dict]
    return max(((b-a)/1e9 for a,b in zip(stamps,stamps[1:]) if a is not None and b is not None),default=None)


def _duration(rows):
    stamps=[_ns(row.get('time_ns')) for row in rows if type(row) is dict]
    return (stamps[-1]-stamps[0])/1e9 if len(stamps)>=2 and stamps[0] is not None and stamps[-1] is not None else None


def _delta(row,later,earlier):
    end,start=_ns(row.get(later)),_ns(row.get(earlier))
    return (end-start)/1e9 if end is not None and start is not None else None


def _list(data,name):
    value=data.get(name)
    return value if isinstance(value,list) else []


def diagnostic_values(profile,meta,files,raw_report):
    values={}
    def add(name,actual,required=None):
        target=meta['thresholds'].get(name) if required is None else required
        values[name]={'actual':actual,'required':target}
    def doc(role):
        try:
            return workspace.document(files[role],workspace.input_limit(profile,role))
        except (KeyError,OSError,ValueError,RecursionError):
            return {}
    report={}
    for line in raw_report.splitlines():
        if line.startswith('{'):
            try:
                item=json.loads(line)
                if isinstance(item,dict):
                    report.update(item)
            except (ValueError,RecursionError):
                continue
    if profile=='video-reconnect':
        d=doc('review')
        trials=_list(d,'reconnect_trials')
        add('min_trials',len(trials))
        for i,row in enumerate(trials[:12],1):
            if type(row) is not dict:
                continue
            for label,actual,target in (
                ('clear_seconds',_delta(row,'cleared_ns','link_lost_ns'),{'maximum':2}),
                ('cleared_seconds',_delta(row,'link_restored_ns','cleared_ns'),{'minimum':1}),
                ('fresh_video_seconds',_delta(row,'fresh_video_ns','link_restored_ns'),{'maximum':10}),
                ('fresh_telemetry_seconds',_delta(row,'fresh_telemetry_ns','link_restored_ns'),{'maximum':10}),
                ('stale_video',_numeric(row.get('stale_video_published')),{'exact':0}),
                ('stale_telemetry',_numeric(row.get('stale_telemetry_published')),{'exact':0}),
            ):
                add(f'trial_{i}_{label}',actual,target)
    elif profile=='field-track':
        reg=doc('registration')
        for name,key,scale in (
            ('min_seconds','common_duration_ns',1e9),('min_matches','matched',1),
            ('min_coverage','coverage',1),('max_gap_seconds','max_gap_ns',1e9),
            ('min_reference_span_metres','reference_axis_span_m',1),('max_rmse_metres','rmse_m',1),
            ('max_p95_metres','p95_m',1),('max_error_metres','max_error_m',1),
        ):
            actual=_numeric(report.get(key))
            add(name,actual/scale if actual is not None else None)
        add('max_holdout_p95_metres',_numeric(reg.get('held_out_p95_m')))
        add('held_out_controls',_numeric(reg.get('held_out_controls')),{'minimum':3})
    elif profile=='accelerator':
        settings,cpu,accelerated=doc('profile'),doc('cpu'),doc('accelerated')
        add('min_seconds',_numeric(settings.get('seconds')))
        add('min_power_samples',_numeric(settings.get('power_samples')))
        add('min_samples_per_backend',{mode:_numeric(row.get('samples')) for mode,row in
                                       (('cpu',cpu),('accelerated',accelerated))})
        add('measured_power_w',_numeric(settings.get('average_power_w')),
            {'maximum':_numeric(settings.get('project_power_budget_w'))})
        add('measured_peak_temperature_c',_numeric(settings.get('peak_temperature_c')),
            {'maximum':_numeric(settings.get('temperature_limit_c'))})
        add('thermal_throttled',settings.get('thermal_throttled'))
        add('apple_thermal_states',settings.get('peak_thermal_state'))
        add('accelerated_p95_ms',_numeric(accelerated.get('p95_ms')),
            {'less_than':_numeric(cpu.get('p95_ms'))})
    else:
        data=doc('observations')
        if profile=='airpods':
            rows=_list(data,'stationary_hold')
            add('min_hold_samples',len(rows))
            add('min_hold_seconds',_duration(rows))
            add('max_hold_gap_seconds',_gap(rows))
            add('max_angle_degrees',_numeric(report.get('worst_drift_deg')))
            trials=[row for row in _list(data,'direction_trials') if isinstance(row,dict)]
            directions=('left','right','front','back','above','below')
            counts={name:[len([row for row in trials if row.get('expected')==name and row.get('reported')==name]),
                          len([row for row in trials if row.get('expected')==name])] for name in directions}
            add('direction_accuracy',{name:count[0]/count[1] if count[1] else None
                                      for name,count in counts.items()},{'minimum':.8})
            add('direction_trials',{name:count[1] for name,count in counts.items()},{'minimum':3})
            add('min_reconnect_trials',_numeric(report.get('reconnect_trials')))
        elif profile=='passive-camera':
            rows=_list(data,'observations')
            add('min_samples',len(rows))
            add('min_seconds',_duration(rows))
            add('max_gap_seconds',_gap(rows))
            add('max_angle_degrees',_numeric(report.get('worst_static_error_deg')))
            add('max_output_events',_numeric(data.get('output_events')))
            add('max_stale_updates',_numeric(data.get('stale_updates')))
        else:
            rows=_list(data,'observations')
            add('min_samples',len(rows))
            add('min_seconds',_duration(rows))
            add('max_gap_seconds',_gap(rows))
            add('min_new_durable_records',_numeric(report.get('fresh_durable_records')))
            add('peak_rss_mib',_numeric(report.get('peak_rss_mib')),
                {'maximum':_numeric(data.get('project_rss_limit_mib'))})
            add('battery_discharge_points',_numeric(report.get('battery_used_points')),
                {'maximum':_numeric(data.get('project_battery_budget_points'))})
            for i,row in enumerate(_list(data,'interruptions')[:12],1):
                if type(row) is dict:
                    add(f'interruption_{i}_recovery_seconds',_delta(row,'recovered_ns','start_ns'),
                        {'maximum':30})
    return values
