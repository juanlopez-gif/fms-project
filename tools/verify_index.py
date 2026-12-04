"""Verify the relative file inventory of an extracted FMS reproduction bundle."""
from argparse import ArgumentParser
from hashlib import file_digest
import json
from pathlib import Path


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('bundle',type=Path)
    root=parser.parse_args().bundle.resolve()
    index=json.loads((root/'INDEX.json').read_bytes())
    if index['schema_version'] != 1:
        raise ValueError('unknown bundle schema')
    files=set()
    for path in root.rglob('*'):
        if path.is_symlink():
            raise ValueError('unexpected symlink '+str(path.relative_to(root)))
        if path.is_file() and path!=root/'INDEX.json':
            files.add(path.relative_to(root).as_posix())
    if files!=set(index['files']):
        raise ValueError('bundle file inventory differs')
    for name, expected in index['files'].items():
        with (root/name).open('rb') as stream:
            if file_digest(stream,'sha256').hexdigest()!=expected:
                raise ValueError('digest differs: '+name)
    print(json.dumps(dict(files=len(files),code_snapshot=index['code_snapshot'],hashes_verified=True)))


if __name__=='__main__':
    main()
