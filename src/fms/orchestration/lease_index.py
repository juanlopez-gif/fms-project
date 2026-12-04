"""SQLite representation of an explicitly migrated CP-SAT lease ledger."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile

from fms.orchestration.state import atomic_json


def is_index(header):
    return header.get('schema_version') == '2' and header.get('storage') == 'sqlite'


def _encode(value):
    return json.dumps(value, allow_nan=False, separators=(',', ':'))


@contextmanager
def _connection(path, header):
    name = header['database']
    if Path(name).name != name or not name.startswith(Path(path).name + '.'):
        raise ValueError('invalid solver index location')
    db = Path(path).parent / name
    # mode=rw prevents an incomplete restore from silently getting a new budget.
    with_db = sqlite3.connect(db.resolve().as_uri() + '?mode=rw', uri=True)
    try:
        with with_db:
            yield with_db
    finally:
        with_db.close()


def _metadata(conn):
    return json.loads(conn.execute('SELECT body FROM balance WHERE id=1').fetchone()[0])


def migrate(path, data):
    """Caller holds the ledger lock. Publish the pointer only after durable migration."""
    path = Path(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    archive = path.with_name(f'{path.name}.{digest}.v1.json')
    if not archive.exists():
        fd, temp = tempfile.mkstemp(dir=path.parent)
        try:
            with os.fdopen(fd, 'wb') as target, path.open('rb') as source:
                shutil.copyfileobj(source, target)
                target.flush()
                os.fsync(target.fileno())
            os.replace(temp, archive)
        finally:
            Path(temp).unlink(missing_ok=True)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
        raise ValueError('archived solver ledger hash mismatch')
    fd, database = tempfile.mkstemp(prefix=path.name+'.', suffix='.sqlite3', dir=path.parent)
    os.close(fd)
    header = {'schema_version':'2', 'storage':'sqlite', 'database':Path(database).name,
              'legacy_archive':archive.name, 'legacy_sha256':digest}
    entries = data['leases']
    metadata = {k:v for k,v in data.items() if k != 'leases'}
    open_rows = [row for row in entries.values() if row['status'] == 'running']
    reserved = sum(row['reserved_seconds'] for row in open_rows)
    with _connection(path, header) as conn:
        conn.execute('CREATE TABLE balance(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL, reserved REAL NOT NULL, open_count INTEGER NOT NULL CHECK(open_count>=0))')
        conn.execute('CREATE TABLE leases(id TEXT PRIMARY KEY, body TEXT NOT NULL) WITHOUT ROWID')
        conn.execute('INSERT INTO balance VALUES(1,?,?,?)', (_encode(metadata), reserved, len(open_rows)))
        conn.executemany('INSERT INTO leases VALUES(?,?)', ((i, _encode(row)) for i,row in entries.items()))
        _open_balance(conn)
    if export(path, header) != data:
        raise ValueError('solver index migration lost ledger information')
    atomic_json(path, header)
    return header


def export(path, header):
    with _connection(path, header) as conn:
        data = _metadata(conn)
        data['leases'] = {i:json.loads(body) for i,body in conn.execute('SELECT id,body FROM leases')}
        return data


def _open_balance(conn):
    # Scan only active reservations. Recomputing their total also handles a
    # large lease settling while a much smaller one remains open.
    conn.execute("""CREATE INDEX IF NOT EXISTS open_leases
                    ON leases(id, json_extract(body, '$.reserved_seconds'))
                    WHERE json_extract(body, '$.status') = 'running'""")
    rows = conn.execute("""SELECT json_extract(body, '$.reserved_seconds') FROM leases
                           WHERE json_extract(body, '$.status') = 'running' ORDER BY id""")
    amounts = [row[0] for row in rows]
    return sum(amounts), len(amounts)


def summary(path, header):
    with _connection(path, header) as conn:
        body = conn.execute('SELECT body FROM balance WHERE id=1').fetchone()[0]
        reserved, _ = _open_balance(conn)
    data = json.loads(body)
    if reserved < 0:
        raise ValueError('invalid reserved solver balance')
    return dict(charged_seconds=data['legacy_charge_seconds'] + data['measured_seconds'] + reserved,
                measured_seconds=data['measured_seconds'], reserved_seconds=reserved,
                legacy_charge_seconds=data['legacy_charge_seconds'], denied_calls=data.get('denied_calls',0),
                limit_seconds=data['limit_seconds'])


def set_limit(path, header, limit, timestamp):
    with _connection(path, header) as conn:
        data = _metadata(conn)
        data['limit_seconds'] = limit
        data.setdefault('limit_history', []).append(dict(at=timestamp,limit_seconds=limit))
        conn.execute('UPDATE balance SET body=? WHERE id=1', (_encode(data),))


def deny(path, header):
    with _connection(path, header) as conn:
        data = _metadata(conn)
        data['denied_calls'] = data.get('denied_calls',0) + 1
        conn.execute('UPDATE balance SET body=? WHERE id=1', (_encode(data),))


def reserve(path, header, ident, entry):
    with _connection(path, header) as conn:
        conn.execute('INSERT INTO leases VALUES(?,?)', (ident, _encode(entry)))
        conn.execute('UPDATE balance SET reserved=?, open_count=? WHERE id=1', _open_balance(conn))


def entry(path, header, ident):
    with _connection(path, header) as conn:
        row = conn.execute('SELECT body FROM leases WHERE id=?', (ident,)).fetchone()
    if row is None:
        raise KeyError(ident)
    return json.loads(row[0])


def settle(path, header, ident, row):
    with _connection(path, header) as conn:
        data = _metadata(conn)
        data['measured_seconds'] += row['measured_seconds']
        conn.execute('UPDATE leases SET body=? WHERE id=?', (_encode(row), ident))
        reserved, count = _open_balance(conn)
        conn.execute('UPDATE balance SET body=?, reserved=?, open_count=? WHERE id=1',
                     (_encode(data), reserved, count))
