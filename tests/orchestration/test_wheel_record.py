from base64 import urlsafe_b64encode
from hashlib import sha256
from pathlib import Path
import pytest
from fms.orchestration.snapshot import _verify_installed_manifest


def test_build_manifest_is_bound_to_installed_distribution_and_its_record(tmp_path):
    package=tmp_path/'fms';package.mkdir()
    metadata=tmp_path/'fms_research-0.1.0.dist-info';metadata.mkdir()
    (metadata/'METADATA').write_text('Metadata-Version: 2.1\nName: fms-research\nVersion: 0.1.0\n')
    manifest=package/'_build_manifest.json'
    contents=b'{"source_snapshot":"approved"}'
    manifest.write_bytes(contents)
    expected=urlsafe_b64encode(sha256(contents).digest()).rstrip(b'=').decode()
    (metadata/'RECORD').write_text(f'fms/_build_manifest.json,sha256={expected},{len(contents)}\n')
    _verify_installed_manifest(package,manifest)
    manifest.write_bytes(b'{"source_snapshot":"altered"}')
    with pytest.raises(ValueError,match='RECORD'):
        _verify_installed_manifest(package,manifest)
