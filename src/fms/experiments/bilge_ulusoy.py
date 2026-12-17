"""Deterministic converter of the Bilge-Ulusoy (1995) JSPT instances to FMS instances (ADR D-06).

Usage::

    python -m fms.experiments.bilge_ulusoy --source JSPT.zip --out DIR

The source is the ``JSPT.zip`` transcription published by Oussama, Gayon and Lacomme (2025). Its SHA-256
must be the one registered in D-06; otherwise nothing is written. The output is 40 instances
``EX<j><l>.json`` (profile ``fleet``) and ``MANIFEST.json``, byte-identical for the same input.
The original files are never copied: only the converted numbers are written.
"""
import argparse
import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path

SOURCE_URL = 'https://amine-oussama.github.io/JSPT.zip'
SOURCE_ZIP_SHA256 = '2dadf90179a86f4e500ada7ebb278348250a0529653e1de738cf3cd704b010d0'
INSTANCE_DIR = 'instances/external/bilge_ulusoy'
IDS = tuple(f'EX{j}{l}' for j in range(1, 11) for l in range(1, 5))
CITATIONS = (
    'Bilge, U. and Ulusoy, G. (1995). A time window approach to simultaneous scheduling of machines and '
    'material handling system in an FMS. Operations Research 43(6), 1058-1070. '
    'https://doi.org/10.1287/opre.43.6.1058',
    'Oussama, A., Gayon, J.-P. and Lacomme, P. (2025). Job-Shop Scheduling with Cooperative Transportation '
    'Resources. ROADEF 2025, Paris. Instances: https://amine-oussama.github.io/JSPT.zip '
    '(page https://amine-oussama.github.io/research/JSPT-C)',
)
TICK = 0.01          # seconds per tick: one published time unit = 1 s = 100 ticks
STEP = 20            # x spacing of the stations (D-06 geometry)
LU = 'LU'


class SourceError(ValueError):
    """The source does not match D-06 (hash or format)."""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def parse_instance(text):
    """Parse one ``EX<j><l>.txt`` (CRLF): ``N M R``, N job lines, (M+1)x(M+1) matrix, transport lines."""
    lines = [line.split() for line in text.replace('\r', '').split('\n') if line.strip()]
    n, m, r = map(int, lines[0])
    jobs = []
    for row in lines[1:1 + n]:
        count, values = int(row[0]), [int(v) for v in row[1:]]
        if len(values) != 2 * count:
            raise SourceError(f'job line {row!r}: expected {count} (machine, duration) pairs')
        jobs.append([(values[2 * i], values[2 * i + 1]) for i in range(count)])
    matrix = [[int(v) for v in row] for row in lines[1 + n:2 + n + m]]
    if len(matrix) != m + 1 or any(len(row) != m + 1 for row in matrix):
        raise SourceError(f'travel matrix must be {m + 1}x{m + 1}')
    transport = lines[2 + n + m:]
    if len(transport) != sum(len(job) for job in jobs):
        raise SourceError('expected one transport line per operation')
    if any(row != ['1', '2', '1', '2'] for row in transport):
        raise SourceError('transport line other than "1 2 1 2" (one robot, either of the two)')
    if m != 4 or r != 2 or any(not 1 <= k <= m for job in jobs for k, _ in job):
        raise SourceError(f'expected 4 machines and 2 robots, got {m} and {r}')
    return {'n': n, 'm': m, 'r': r, 'jobs': jobs, 'matrix': matrix}


def parse_result(text):
    makespan = re.search(r'\*\s*Makespan\s*:\s*(\d+)', text)
    status = re.search(r'\*\s*Status\s*:\s*(\w+)', text)
    if makespan is None or status is None:
        raise SourceError('result file without Makespan/Status')
    return int(makespan.group(1)), status.group(1)


def serial_bound_ticks(model):
    """Serial upper bound (R5): every process and every move, one after another, plus arm steps."""
    processing = sum(p for job in model['jobs'] for _, p in job)
    moves = sum(len(job) for job in model['jobs']) + model['n']
    longest = max(max(row) for row in model['matrix'])
    return 100 * (processing + 2 * moves * longest) + 6 * moves + 100


def point(x, y):
    return [float(x), float(y)]


def build_instance(instance_id, model):
    """FMS instance (schema 1, profile fleet) following the D-06 correspondence."""
    m, n = model['m'], model['n']
    matrix = model['matrix']
    machines = [f'M{k}' for k in range(1, m + 1)]
    docks = [LU] + [f'D{k}' for k in range(1, m + 1)]   # index = matrix index (0 = L/U)
    parking = ['P1', 'P2']
    vehicles = ['V1', 'V2']
    parking_x = (3, 5)
    arms = [{'id': 'A_LU', 'position': point(0, 1.5), 'radius': 0.1, 'capacity': 1, 'reach': 2.0,
             'initial_pose': 'home', 'profile': 'home', 'service_duration': TICK, 'compatible_machines': [],
             'serves_source': True, 'serves_sink': True}]
    buffers, machine_rows = [], []
    dock_rows = [{'id': LU, 'position': point(0, 0), 'radius': 0.2, 'capacity': 1}]
    for k, machine in enumerate(machines, 1):
        x = STEP * k
        machine_rows.append({'id': machine, 'position': point(x, 3), 'radius': 0.3, 'capacity': 1,
                             'in_buffer': f'IN_{machine}', 'out_buffer': f'OUT_{machine}', 'dock': docks[k],
                             'calendar': []})
        arms.append({'id': f'A_{machine}', 'position': point(x, 1.5), 'radius': 0.1, 'capacity': 1, 'reach': 2.0,
                     'initial_pose': 'home', 'profile': 'home', 'service_duration': TICK,
                     'compatible_machines': [machine], 'serves_source': False, 'serves_sink': False})
        for kind, dx in (('IN', -1), ('OUT', 1)):
            buffers.append({'id': f'{kind}_{machine}', 'position': point(x + dx, 2), 'radius': 0.1, 'capacity': n,
                            'machine_id': machine, 'kind': kind, 'initial_jobs': []})
        dock_rows.append({'id': docks[k], 'position': point(x, 0), 'radius': 0.2, 'capacity': 1})
    vehicle_rows = []
    for vehicle, slot, x in zip(vehicles, parking, parking_x):
        vehicle_rows.append({'id': vehicle, 'initial_position': point(x, 0), 'capacity': 1,
                             'profile': {'radius': 0.3, 'speed': 1.0, 'turn_seconds': 0.0, 'motion': 'holonomic',
                                         'margin': 0.0},
                             'availability': 0.0, 'compatible_load_classes': ['general'],
                             'initial_location_ref': {'kind': 'parking', 'id': slot}, 'terminal_parking_id': slot})
    parking_rows = [{'id': slot, 'position': point(x, 0), 'radius': 0.3, 'capacity': 1}
                    for slot, x in zip(parking, parking_x)]
    travel = []
    for vehicle, slot in zip(vehicles, parking):
        for mode in ('loaded', 'empty'):
            for a, origin in enumerate(docks):
                for b, destination in enumerate(docks):
                    travel.append({'vehicle_id': vehicle, 'mode': mode, 'origin': {'kind': 'dock', 'id': origin},
                                   'destination': {'kind': 'dock', 'id': destination},
                                   'duration': matrix[a][b] if a != b else 0})
        # Parking slots next to L/U: one extra tick over the L/U row/column of the matrix (D-06).
        for b, destination in enumerate(docks):
            travel.append({'vehicle_id': vehicle, 'mode': 'empty', 'origin': {'kind': 'parking', 'id': slot},
                           'destination': {'kind': 'dock', 'id': destination},
                           'duration': round(matrix[0][b] + TICK, 2)})
        for a, origin in enumerate(docks):
            travel.append({'vehicle_id': vehicle, 'mode': 'empty', 'origin': {'kind': 'dock', 'id': origin},
                           'destination': {'kind': 'parking', 'id': slot},
                           'duration': round(matrix[a][0] + TICK, 2)})
    jobs = [{'load_class': 'general', 'id': f'J{j}', 'release': 0,
             'operations': [{'id': f'J{j}_O{o}', 'alternatives': [{'machine_id': f'M{k}', 'duration': p}]}
                            for o, (k, p) in enumerate(job, 1)]}
            for j, job in enumerate(model['jobs'], 1)]
    return {
        'default_solver_profile': 'fleet',
        'schema_version': '1',
        'instance_id': instance_id,
        'time_unit': {'seconds_per_tick': TICK, 'rounding': 'ceil'},
        'horizon': serial_bound_ticks(model),
        'layout': {'width': 100.0, 'height': 10.0, 'source': point(0, 3), 'sink': point(1, 2),
                   'source_dock_id': LU, 'sink_dock_id': LU},
        'obstacles': [],
        'machines': machine_rows,
        'arms': arms,
        'vehicles': vehicle_rows,
        'buffers': buffers,
        'docks': dock_rows,
        'parking_slots': parking_rows,
        'jobs': jobs,
        'policies': {'buffer_reservation': 'deposit_start_to_withdrawal_end', 'delivery': 'final_sink_unload',
                     'arm_pose': 'home_return_included', 'initial_state': 'all_jobs_at_source',
                     'buffer_layout': 'attached_to_machine'},
        'solver_config': {'max_time_seconds': 60.0, 'workers': 8, 'random_seed': 0},
        'seeds': {'scenario': 0, 'solver': 0},
        'fleet_transport': {'profile': 'directed_temporal_minima', 'travel_times': travel},
    }


def instance_bytes(instance):
    return (json.dumps(instance, ensure_ascii=True, separators=(',', ':')) + '\n').encode('ascii')


def convert_bytes(data, expected_sha256=SOURCE_ZIP_SHA256):
    """Return ``{file name: bytes}`` for the 41 output files; raise SourceError before producing anything."""
    digest = sha256(data)
    if digest != expected_sha256:
        raise SourceError(f'source zip sha256 {digest} != registered {expected_sha256} (ADR D-06)')
    archive = zipfile.ZipFile(io.BytesIO(data))
    files, entries = {}, []
    for instance_id in IDS:
        raw = archive.read(f'JSPT/{instance_id}/{instance_id}.txt')
        result = archive.read(f'JSPT/{instance_id}/{instance_id}_Cplex_Result.txt').decode('ascii')
        try:
            model = parse_instance(raw.decode('ascii'))
        except SourceError as error:
            raise SourceError(f'{instance_id}: {error}') from error
        makespan, status = parse_result(result)
        body = instance_bytes(build_instance(instance_id, model))
        files[f'{instance_id}.json'] = body
        entries.append({'instance_id': instance_id, 'path': f'{INSTANCE_DIR}/{instance_id}.json',
                        'source_sha256': sha256(raw), 'instance_sha256': sha256(body),
                        'reference_makespan': makespan, 'reference_status': status,
                        'jobs': model['n'], 'operations': sum(len(job) for job in model['jobs'])})
    manifest = {
        'adr': 'D-06',
        'source_url': SOURCE_URL,
        'source_zip_sha256': expected_sha256,
        'citations': list(CITATIONS),
        'license': 'not declared by the source; originals are not redistributed (D-06)',
        'converter': 'python -m fms.experiments.bilge_ulusoy --source JSPT.zip --out ' + INSTANCE_DIR,
        'reference_makespan_definition': 'end of the last processing operation in the CPLEX model of '
                                         'Oussama et al.; not a bound and not directly comparable with the '
                                         'FMS sink makespan',
        'instances': entries,
    }
    files['MANIFEST.json'] = (json.dumps(manifest, indent=1, ensure_ascii=True) + '\n').encode('ascii')
    return files


def convert(source, out, expected_sha256=SOURCE_ZIP_SHA256):
    """Verify and convert ``source`` into ``out``; nothing is written if the source is rejected."""
    files = convert_bytes(Path(source).read_bytes(), expected_sha256)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name in sorted(files):
        (out / name).write_bytes(files[name])
    return sorted(files)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m fms.experiments.bilge_ulusoy', description=__doc__.split('\n')[0])
    parser.add_argument('--source', required=True, help='JSPT.zip with the SHA-256 registered in ADR D-06')
    parser.add_argument('--out', required=True, help='output directory (40 EX*.json + MANIFEST.json)')
    args = parser.parse_args(argv)
    try:
        names = convert(args.source, args.out)
    except (SourceError, OSError, KeyError, zipfile.BadZipFile) as error:
        print(f'bilge_ulusoy: rejected: {error}', file=sys.stderr)
        return 2
    print(json.dumps({'written': len(names), 'out': str(args.out)}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
