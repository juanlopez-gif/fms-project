"""Limit what a local agent subprocess inherits and what its shareable receipt exposes."""
import hashlib
import json
import os
from pathlib import Path
import tempfile


def provider_environment(*, codex=False, solver_paths=None):
    allowed = {"PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "TMPDIR"}
    if codex:
        # Locate the current account's standard session, without API key fallbacks.
        allowed.update({"HOME", "CODEX_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                        "SSL_CERT_FILE", "SSL_CERT_DIR"})
    env = {key: os.environ[key] for key in sorted(allowed) if key in os.environ}
    from fms.orchestration.solver_budget import ENV, inherited_paths
    paths = inherited_paths() if solver_paths is None else solver_paths
    if paths:
        env[ENV] = json.dumps(paths)
    return env


def check_environment():
    env = provider_environment(codex=True)
    for key in ("PYTHONPATH", "VIRTUAL_ENV"):
        if key in os.environ:
            env[key] = os.environ[key]
    return env


def private_directory(path):
    path = Path(path)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.chmod(0o700)
    return path


def private_text(path, text):
    path = Path(path)
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def shareable_receipt(result, *, status="finished", raw_bytes=None):
    """Select only bounded integers and digests; free text remains private."""
    # Match the exact bytes stored by atomic_json; a reviewer can compare the
    # opaque digest with the independently registered supervisor result hash.
    canonical = raw_bytes if raw_bytes is not None else (json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    checks = result.get('checks')
    checks = [check for check in checks if isinstance(check, dict)] if isinstance(checks, list) else []
    return dict(schema_version='1', status=status, result_digest=hashlib.sha256(canonical).hexdigest(),
                check_count=len(checks), passed_checks=sum(check.get('exit_code') == 0 for check in checks))
