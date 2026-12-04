"""Seal a reviewed release with locally reproducible experiment and evidence hashes."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from fms.orchestration.state import atomic_json


BASE = Path(__file__).resolve().parent


def digest(file):
    with file.open('rb') as stream:
        result = sha256()
        for block in iter(lambda: stream.read(2**20), b''):
            result.update(block)
    return dict(sha256=result.hexdigest(), bytes=file.stat().st_size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--freeze', type=Path, required=True)
    parser.add_argument('--evidence', type=Path, nargs='+', required=True)
    args = parser.parse_args()
    freeze = json.loads(args.freeze.read_text())
    ledger = json.loads((BASE/'ledger.json').read_text())
    supplied = {p.resolve() for p in [args.freeze, *args.evidence]}
    selected = set()
    for path in supplied:
        if not path.is_relative_to(BASE) or not path.exists():
            raise ValueError(f'invalid evidence path: {path}')
        if path.is_file():
            selected.add(path)
        else:
            selected.update(p for p in path.rglob('*') if p.is_file())
    receipts = {}
    for row in ledger['commands']:
        receipt = BASE/'receipts'/f"{row['id']}.json"
        if not receipt.is_file():
            continue
        selected.add(receipt)
        log = BASE/row['log']
        if not log.is_file() or digest(log)['sha256'] != row['log_sha256']:
            raise ValueError(f'execution log changed: {log}')
        receipts[row['id']] = dict(status=row['status'], exit_code=row['exit_code'], owner=row['owner'],
                                   path=str(receipt.relative_to(BASE)), log_sha256=row['log_sha256'])
    files = {str(path.relative_to(BASE)): digest(path) for path in sorted(selected)}
    atomic_json(args.out, dict(schema_version=1, source_snapshot=freeze['snapshot'], commit=freeze['commit'],
                phase=ledger['phase'], deadline_at=ledger['deadline_at'], start=ledger['started_at'],
                receipts=receipts, measured_solver_seconds=ledger['measured_seconds'],
                monetary_limit=ledger['monetary_limit'], agent_calls=ledger['agent_calls'], files=files))


if __name__ == '__main__':
    main()
