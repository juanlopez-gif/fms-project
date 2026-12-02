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


def test_data_identity_tracks_inputs_and_ignores_unrelated_environments(tmp_path):
    from fms.orchestration.snapshot import data_project_snapshot
    empty=data_project_snapshot(tmp_path)
    unrelated=tmp_path/'external-tool';unrelated.mkdir();(unrelated/'lib64').symlink_to('lib')
    assert data_project_snapshot(tmp_path)==empty
    inputs=tmp_path/'instances';inputs.mkdir();(inputs/'case.yaml').write_text('horizon: 10')
    one=data_project_snapshot(tmp_path)
    (inputs/'case.yaml').write_text('horizon: 11')
    assert len({empty,one,data_project_snapshot(tmp_path)})==3

def test_invalid_data_identity_fails_before_solving_or_publishing(tmp_path):
    from fms.cli import main
    config=tmp_path/'config.txt';config.write_text('{}')
    (tmp_path/'config.json').symlink_to(config)
    result=tmp_path/'output'
    case=Path(__file__).resolve().parents[2]/'instances/tiny/p1_alternatives.yaml'
    assert main(['--root',str(tmp_path),'solve','--instance',str(case),'--out',str(result)])==2
    assert not result.exists()
