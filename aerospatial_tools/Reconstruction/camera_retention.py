"""Preview camera checkpoint retention. This module never removes or writes a file."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from time import time_ns

from aerospatial_tools.camera_sessions import checkpoint_inventory
from aerospatial_tools.checkpoint_crypto import read_key_file


_DAY = 86400 * 10**9
_MAX_CLOCK = 2**63-1
_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z')
_UTC = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z')


def _time(value):
    if _UTC.fullmatch(value) is None:
        raise ValueError('as-of time must be UTC YYYY-MM-DDTHH:MM:SSZ')
    stamp=datetime.fromisoformat(value[:-1]).replace(tzinfo=timezone.utc)
    elapsed=stamp-datetime(1970,1,1,tzinfo=timezone.utc)
    return (elapsed.days*86400+elapsed.seconds)*10**9


def preview(directory, *, max_age_days, keep_latest, protected=(), as_of_ns=None, encryption_key=None):
    """Review by filesystem modification time, never by a camera exposure clock."""
    now=time_ns() if as_of_ns is None else as_of_ns
    if (type(now) is not int or not 0<now<=_MAX_CLOCK
            or type(max_age_days) is not int or not 1<=max_age_days<=36500
            or type(keep_latest) is not int or not 1<=keep_latest<=32):
        raise ValueError('invalid retention time, age or minimum keep count')
    if not isinstance(protected,(tuple,list)) or len(protected)>32:
        raise ValueError('expected a bounded list of protected session IDs')
    if any(type(s) is not str or _ID.fullmatch(s) is None for s in protected):
        raise ValueError('invalid protected session identifier')
    rows=checkpoint_inventory(directory,encryption_key=encryption_key)
    pinned=set(protected)
    unknown=pinned-{item['session_id'] for item,_,_ in rows}
    if unknown:
        raise ValueError('protected session not found in the trusted inventory')
    timestamps=sorted((mtime for item,mtime,_ in rows
                       if item['status']=='resumable' and 0<mtime<=now),reverse=True)
    # Keep all ties at the cutoff instead of selecting by filename order.
    newest_floor=timestamps[min(keep_latest,len(timestamps))-1] if timestamps else None
    age_floor=now-max_age_days*_DAY
    decisions=[]
    counts={k:0 for k in ('keep','hold','review')}
    sizes=counts.copy()
    for item,mtime,size in rows:
        name=item['session_id']
        if item['status']!='resumable':
            decision,reason='hold',item['status']
        elif not 0<mtime<=now:
            decision,reason='hold','invalid-file-time'
        elif name in pinned:
            decision,reason='keep','explicitly-protected'
        elif mtime>=newest_floor:
            decision,reason='keep','newest-or-tied'
        elif mtime>=age_floor:
            decision,reason='keep','within-retention-window'
        else:
            decision,reason='review','older-than-retention-window'
        counts[decision]+=1
        sizes[decision]+=size
        decisions.append(dict(session_id=name,checkpoint=item['checkpoint'],file_mtime_ns=str(mtime),
                              main_file_bytes=size,decision=decision,reason=reason))
    return dict(mode='retention-preview',time_basis='filesystem-mtime',as_of_ns=str(now),
                max_age_days=max_age_days,keep_latest=keep_latest,
                counts=counts,main_file_bytes_by_decision=sizes,sessions=decisions)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--max-age-days',type=int,required=True)
    parser.add_argument('--keep-latest',type=int,required=True)
    parser.add_argument('--protect',action='append',default=[])
    parser.add_argument('--as-of',help='UTC YYYY-MM-DDTHH:MM:SSZ (default: current wall clock)')
    parser.add_argument('--key-file',type=Path)
    args=parser.parse_args()
    try:
        result=preview(args.directory,max_age_days=args.max_age_days,keep_latest=args.keep_latest,
                       protected=args.protect,as_of_ns=None if args.as_of is None else _time(args.as_of),
                       encryption_key=None if args.key_file is None else read_key_file(args.key_file))
        print(json.dumps(result,allow_nan=False))
    except (OSError,ValueError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
