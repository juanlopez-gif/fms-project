"""Atomic checkpoint replacement and append-only journal under an OS lock."""
from contextlib import contextmanager
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile


def atomic_json(path: Path, value, *, compact=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".checkpoint-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            if compact:
                stream.write(json.dumps(value, separators=(',', ':'), sort_keys=True, allow_nan=False))
            else:
                json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextmanager
def locked(state_dir: Path):
    state_dir.mkdir(parents=True, exist_ok=True)
    with (state_dir / "supervisor.lock").open("a+") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("another supervisor holds the lock") from exc
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def append_event(path: Path, event):
    """Append with a delimiter even after a partial/unterminated legacy record."""
    payload = json.dumps(event, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a+b") as stream:
        os.fchmod(stream.fileno(), 0o600)
        if stream.seek(0, os.SEEK_END):
            stream.seek(-1, os.SEEK_END)
            if stream.read(1) != b"\n":
                stream.write(b"\n")
        stream.write(payload + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


def _events_backward(path, *, skip_nonobjects=False):
    with path.open('rb') as stream:
        position = stream.seek(0, os.SEEK_END)
        fragments = []
        while position:
            size = min(position, 65536)
            position -= size
            stream.seek(position)
            lines = stream.read(size).split(b"\n")
            for index in range(len(lines) - 1, -1, -1):
                fragment = lines[index]
                if index == 0 and position:
                    fragments.append(fragment)
                    continue
                if fragments:
                    fragments.append(fragment)
                    fragment = b"".join(reversed(fragments))
                    fragments.clear()
                if not fragment:
                    continue
                try:
                    event = json.loads(fragment)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    continue
                if not isinstance(event, dict):
                    if skip_nonobjects:
                        continue
                    raise ValueError("journal record must be an object")
                yield event


def last_complete_event(path: Path):
    return next(_events_backward(path), None)


def _state_events(path):
    for event in _events_backward(path, skip_nonobjects=True):
        seq = event.get('sequence')
        if type(seq) is int and seq > 0 and ('checkpoint' in event or (
                event.get('journal_version') == 2 and isinstance(event.get('changes'), list))):
            yield event


def last_state_event(path):
    return next(_state_events(path), None) if path.exists() else None


def historical_acceptance_time(path, snapshot, audit_sequence):
    """Look up the actual accepted transition between final audit and the checkpoint."""
    if not path.is_file() or type(audit_sequence) is not int or audit_sequence <= 0:
        return None
    for event in _state_events(path):
        if event['sequence'] <= audit_sequence:
            break
        detail = event.get('detail', {})
        if (event.get('kind') == 'global_acceptance' and isinstance(detail, dict) and detail.get('completed') is True
                and detail.get('snapshot') == snapshot and isinstance(event.get('timestamp'), str)):
            try:
                value = datetime.fromisoformat(event['timestamp'])
                if value.tzinfo is not None:
                    return value.timestamp()
            except ValueError:
                continue
    return None


def _digest(state):
    return hashlib.sha256(json.dumps(state, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def _changes(old, new, path=()):
    if type(old) is dict and type(new) is dict:
        for key in old.keys() - new.keys():
            yield ['delete', [*path, key]]
        for key, value in new.items():
            if key not in old:
                yield ['set', [*path, key], value]
            else:
                yield from _changes(old[key], value, (*path, key))
    elif type(old) is not type(new) or old != new:
        if type(old) is list and type(new) is list and new[:len(old)] == old:
            yield ['extend', list(path), new[len(old):]]
        else:
            yield ['set', list(path), new]


def journal_entry(previous, state, kind, detail, timestamp):
    seq = state['event_seq']
    entry = dict(journal_version=2, sequence=seq, kind=kind, timestamp=timestamp,
                 detail=detail, state_sha256=_digest(state))
    # Periodic full records bound recovery after losing the live JSON checkpoint.
    if previous is None or seq % 32 == 0:
        entry['checkpoint'] = state
    else:
        if previous['event_seq'] != seq - 1:
            raise ValueError('journal sequence changed before append')
        entry.update(base_sequence=seq-1, base_sha256=_digest(previous),
                     changes=list(_changes(previous, state)))
    return entry


def _valid_state(state):
    return (isinstance(state, dict) and state.get('schema_version') == '1'
            and isinstance(state.get('tasks'), dict)
            and type(state.get('event_seq')) is int and state['event_seq'] > 0)


def _apply_event(state, event):
    if (event.get('journal_version') != 2 or event.get('base_sequence') != state['event_seq']
            or state['event_seq'] + 1 != event.get('sequence')
            or event.get('base_sha256') != _digest(state)):
        raise ValueError('disconnected journal transition')
    for change in event['changes']:
        op, keys, *values = change
        target = state
        for key in keys[:-1]:
            target = target[key]
        key = keys[-1]
        if op == 'set':
            target[key] = values[0]
        elif op == 'extend':
            target[key].extend(values[0])
        elif op == 'delete':
            del target[key]
        else:
            raise ValueError('invalid journal change')
    if not _valid_state(state) or _digest(state) != event['state_sha256']:
        raise ValueError('journal transition digest mismatch')


def read_state(directory, *, repair=False):
    """Recover the newest checkpoint, including durable events ahead of the live copy."""
    disk = None
    path = directory / 'project_state.json'
    if path.is_file():
        try:
            value = json.loads(path.read_bytes())
            if _valid_state(value):
                disk = value
        except (json.JSONDecodeError, UnicodeDecodeError):
            pass
    original = disk
    journal = directory / 'events.jsonl'
    pending = []
    if journal.is_file():
        for event in _state_events(journal):
            seq = event['sequence']
            if disk and disk['event_seq'] == seq and (
                event.get('state_sha256') == _digest(disk) if 'state_sha256' in event
                else event.get('checkpoint') == disk
            ):
                break
            # A checkpoint-only migration may have a shorter legacy journal.
            if disk and not pending and disk['event_seq'] > seq:
                break
            if 'checkpoint' in event:
                data = event['checkpoint']
                if not _valid_state(data) or data['event_seq'] != seq:
                    raise ValueError('invalid journal checkpoint')
                if 'state_sha256' in event and event['state_sha256'] != _digest(data):
                    raise ValueError('journal checkpoint digest mismatch')
                disk = data
                break
            pending.append(event)
            if disk and event.get('base_sequence') == disk['event_seq'] and event.get('base_sha256') == _digest(disk):
                break
    if disk is None:
        if path.exists() or journal.exists():
            raise ValueError('no recoverable supervisor checkpoint')
        return None
    for event in reversed(pending):
        _apply_event(disk, event)
    if repair and (original is not disk or pending):
        atomic_json(path, disk)
    return disk
