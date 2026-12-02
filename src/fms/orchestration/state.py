"""Atomic checkpoint replacement and append-only journal under an OS lock."""
from contextlib import contextmanager
import fcntl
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
    with path.open("a") as stream:
        stream.write(json.dumps(event, sort_keys=True, allow_nan=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def last_complete_event(path: Path):
    """Read backward in bounded blocks; retain only an unfinished record.

    A crashed append may leave incomplete JSON or UTF-8 at the tail. The latest
    complete record remains authoritative; no history is deleted or rewritten.
    Memory scales with one record, not the entire append-only journal.
    """
    def decode(line):
        try:
            value=json.loads(line)
        except (json.JSONDecodeError,UnicodeDecodeError):
            return None
        if not isinstance(value,dict):
            raise ValueError('journal record must be an object')
        return value
    with path.open('rb') as stream:
        stream.seek(0,os.SEEK_END);position=stream.tell();pending=b''
        while position:
            size=min(position,65536);position-=size;stream.seek(position)
            parts=(stream.read(size)+pending).split(b'\n');pending=parts[0]
            for line in reversed(parts[1:]):
                value=decode(line)
                if value is not None:return value
        return decode(pending)
