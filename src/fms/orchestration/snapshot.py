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


def data_project_snapshot(root: Path) -> str:
    """Fingerprint declared data folders and standalone JSON/YAML inputs in the data root."""
    root = Path(root)
    digest = hashlib.sha256()
    paths = set()
    extensions = {'.json', '.yaml', '.yml'}
    for directory in (root/'instances', root/'experiments'):
        if directory.is_symlink():
            raise ValueError(f'symlink in data inputs: {directory}')
        if directory.is_dir():
            for current, dirs, names in os.walk(directory, followlinks=False):
                parent = Path(current)
                for name in dirs:
                    if (parent/name).is_symlink():
                        raise ValueError(f'symlink in data inputs: {parent/name}')
                paths.update(parent/name for name in names if Path(name).suffix.lower() in extensions)
    paths.update(f for f in root.iterdir() if f.suffix.lower() in extensions and (f.is_file() or f.is_symlink()))
    for path in sorted(paths):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'invalid data input: {path}')
        digest.update(str(path.relative_to(root)).encode() + b'\0')
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _verify_installed_manifest(package, manifest):
    from base64 import urlsafe_b64encode
    from importlib.metadata import Distribution
    distributions = list(Distribution.discover(name='fms-research', path=[str(package.parent)]))
    if len(distributions) != 1:
        raise ValueError('expected one FMS distribution record alongside the installed package')
    entries = [f for f in distributions[0].files or [] if str(f) == 'fms/_build_manifest.json']
    if len(entries) != 1 or entries[0].hash is None or entries[0].hash.mode != 'sha256':
        raise ValueError('FMS wheel has no authenticated build manifest in RECORD')
    actual = urlsafe_b64encode(hashlib.sha256(manifest.read_bytes()).digest()).rstrip(b'=').decode()
    if entries[0].hash.value != actual:
        raise ValueError('FMS build identity differs from the installed wheel RECORD')


def build_snapshot() -> str:
    """Identify the Python distribution actually executing, independently of its data."""
    import json
    import re
    package = Path(__file__).resolve().parents[1]
    manifest = package / '_build_manifest.json'
    if manifest.is_file():
        _verify_installed_manifest(package, manifest)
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
