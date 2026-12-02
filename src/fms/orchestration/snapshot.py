"""Hash all static project files; exclude mutable state/evidence and environments."""
import hashlib
import os
from pathlib import Path

EXCLUDED = {".git", ".agents", ".codex", ".aws", "state", "artifacts", "__pycache__",
            ".pytest_cache", ".ruff_cache", "build", "dist", ".coverage"}


def excluded(name):
    return name in EXCLUDED or name.startswith(".venv") or name.endswith(".egg-info")


def snapshot(root: Path) -> str:
    digest = hashlib.sha256()
    paths = []
    for directory, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not excluded(d))
        for name in dirs + files:
            path = Path(directory) / name
            if not excluded(name) and path.is_symlink():
                raise ValueError(f"symlinks unsupported in code snapshot: {path.relative_to(root)}")
        paths.extend(Path(directory) / name for name in files if not excluded(name))
    for path in sorted(paths):
        digest.update(str(path.relative_to(root)).encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def build_snapshot() -> str:
    """Identify the Python distribution actually executing, independently of its data."""
    import json
    import re
    package = Path(__file__).resolve().parents[1]
    manifest = package / '_build_manifest.json'
    if manifest.is_file():
        data = json.loads(manifest.read_text())
        identity = data.get('source_snapshot')
        if data.get('schema_version') != '1' or not isinstance(identity, str) or not re.fullmatch(r'[0-9a-f]{64}', identity):
            raise ValueError('invalid installed FMS build identity')
        actual = {str(p.relative_to(package)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in package.rglob('*.py')}
        if actual != data.get('files'):
            raise ValueError('installed FMS code differs from its build manifest')
        return identity
    checkout = package.parent.parent
    if package.parent.name != 'src' or not (checkout/'pyproject.toml').is_file():
        raise ValueError('unable to identify installed FMS build')
    return snapshot(checkout)
