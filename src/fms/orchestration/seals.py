"""Store and verify immutable, content-addressed report snapshots."""

import errno
import fcntl
import hashlib
import os
from pathlib import Path
import re
import secrets
import stat
from contextlib import contextmanager


_DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


def _validate_identity(identity):
    if not isinstance(identity, str) or re.fullmatch(r"[0-9a-f]{64}", identity) is None:
        raise ValueError("identity must be a lowercase SHA-256 digest")


@contextmanager
def _open_directory(path, create=False):
    """Open each directory component without following symlinks."""
    parts = path.parts[1:] if path.anchor else path.parts
    fd = os.open(path.anchor or '.', _DIRECTORY_FLAGS)
    try:
        for index, part in enumerate(parts):
            create_leaf = create and index == len(parts) - 1
            if create_leaf:
                try:
                    os.mkdir(part, mode=0o700, dir_fd=fd)
                except FileExistsError:
                    pass

            child = os.open(part, _DIRECTORY_FLAGS, dir_fd=fd)
            try:
                if create_leaf:
                    # Another publisher may have just created the store.
                    os.fsync(fd)
            except BaseException:
                os.close(child)
                raise
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _read_regular(directory, name, *, sealed=False):
    try:
        fd = os.open(name, _FILE_FLAGS, dir_fd=directory)
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise ValueError(f"symlink is not allowed: {name}") from error
        raise
    with os.fdopen(fd, 'rb') as file:
        metadata = os.fstat(file.fileno())
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError(f"expected a regular file: {name}")
        if sealed and stat.S_IMODE(metadata.st_mode) != 0o400:
            raise ValueError(f"sealed object must be owner-read-only: {name}")
        contents = file.read()
        if sealed:
            if hashlib.sha256(contents).hexdigest() != name:
                raise ValueError(f"sealed object is corrupt: {name}")
            if metadata.st_nlink != 1:
                raise ValueError(f"sealed object must have one link: {name}")
        return contents


def _trusted_store(directory):
    metadata = os.fstat(directory)
    if metadata.st_uid != os.geteuid() or metadata.st_mode & 0o022:
        raise ValueError("store must be owned by the publisher and writable only by its owner")


def _write_snapshot(fd, contents):
    with os.fdopen(fd, 'wb') as output:
        output.write(contents)
        output.flush()
        os.fchmod(output.fileno(), 0o400)
        os.fsync(output.fileno())


def _publish(directory, identity, contents):
    """Keep the inode anonymous until a single atomic publication."""
    if hasattr(os, 'O_TMPFILE') and os.path.isdir('/proc/self/fd'):
        try:
            fd = os.open('.', os.O_TMPFILE | os.O_RDWR, 0o600, dir_fd=directory)
        except OSError as error:
            if error.errno not in (errno.EOPNOTSUPP, errno.EISDIR, errno.EINVAL):
                raise
        else:
            try:
                _write_snapshot(os.dup(fd), contents)
                os.link(f'/proc/self/fd/{fd}', identity, dst_dir_fd=directory,
                        follow_symlinks=True)
                return
            finally:
                os.close(fd)

    # Private store and exclusive writer lock protect the absent destination.
    # A single rename publishes exactly one directory link on other filesystems.
    name = f'.seal-{secrets.token_hex(16)}'
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
    try:
        _write_snapshot(fd, contents)
        os.rename(name, identity, src_dir_fd=directory, dst_dir_fd=directory)
    finally:
        try:
            os.unlink(name, dir_fd=directory)
        except FileNotFoundError:
            pass


def seal(path, store, expected=None):
    """Publish an immutable copy and return its SHA-256 identity."""
    source = Path(path)
    with _open_directory(source.parent) as parent:
        contents = _read_regular(parent, source.name)
    identity = hashlib.sha256(contents).hexdigest()
    if expected is not None and expected != identity:
        raise ValueError("report does not match the expected identity")
    with _open_directory(Path(store), create=True) as directory:
        _trusted_store(directory)
        fcntl.flock(directory, fcntl.LOCK_EX)
        try:
            _read_regular(directory, identity, sealed=True)
        except FileNotFoundError:
            _publish(directory, identity, contents)
        os.fsync(directory)
    return identity


def read_sealed(store, identity):
    """Return the stored bytes after verifying their SHA-256 digest."""
    _validate_identity(identity)
    with _open_directory(Path(store)) as directory:
        _trusted_store(directory)
        fcntl.flock(directory, fcntl.LOCK_SH)
        return _read_regular(directory, identity, sealed=True)
