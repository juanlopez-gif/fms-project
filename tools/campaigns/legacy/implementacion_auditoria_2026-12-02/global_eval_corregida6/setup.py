"""Embed the source revision and the hashes of shipped modules in each wheel."""
from pathlib import Path
import hashlib
import json
import runpy

from setuptools import setup
from setuptools.command.build_py import build_py

class BuildWithIdentity(build_py):
    def run(self):
        super().run()
        root = Path(__file__).resolve().parent
        compute_snapshot = runpy.run_path(str(root/'src/fms/orchestration/snapshot.py'))['snapshot']
        package = Path(self.build_lib)/'fms'
        files = {str(path.relative_to(package)): hashlib.sha256(path.read_bytes()).hexdigest()
                 for path in sorted(package.rglob('*.py'))}
        source_files = {str(path.relative_to(root/'src/fms')): hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in (root/'src/fms').rglob('*.py')}
        if files != source_files:
            raise ValueError('build output differs from the source modules; use a fresh build directory')
        manifest = {'schema_version':'1', 'source_snapshot':compute_snapshot(root), 'files':files}
        (package/'_build_manifest.json').write_text(json.dumps(manifest,sort_keys=True)+'\n')

setup(cmdclass={'build_py':BuildWithIdentity})
