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
