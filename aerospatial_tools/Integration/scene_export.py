"""Export a local MetricMap for Studio. All coordinates remain sensor-relative."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3


def export_scene(database, destination, *, ply=False, policy=None, region=None):
    from aerospatial_tools.Governance.regional import enforce_deployment
    enforce_deployment(policy, region, "export", "map")
    from .metric_slam import read_scene
    source = Path(database).resolve(strict=True)
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as connection:
        connection.execute('BEGIN')
        scene = read_scene(connection)
    if not scene['points'] or not scene['trajectory']:
        raise ValueError('empty map')
    if ply:
        header = ['ply', 'format ascii 1.0', 'comment AeroSpatial local metric map',
                  f"element vertex {len(scene['points'])}", 'property double x',
                  'property double y', 'property double z', 'end_header']
        content = '\n'.join(header + [' '.join(map(str, p['xyz'])) for p in scene['points']]) + '\n'
    else:
        content = json.dumps(scene, allow_nan=False, separators=(',', ':'))
    with Path(destination).open('x', encoding='utf-8') as output:
        output.write(content)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database')
    parser.add_argument('destination')
    parser.add_argument('--ply', action='store_true')
    args = parser.parse_args()
    export_scene(args.database, args.destination, ply=args.ply)
