"""El perfil spatial-decomposed es LEGACY: ayuda y aviso por stderr; stdout intacto."""
import json

import pytest

from fms import cli

INSTANCE = 'instances/tiny/p6_joint.json'


def _solve(profile, tmp_path, capsys):
    argv = ['--root', str(tmp_path), 'solve', '--profile', profile, '--instance', INSTANCE,
            '--out', str(tmp_path / 'out')]
    if profile == 'spatial-decomposed':
        argv += ['--routing-seconds', '10', '--max-iterations', '1']
    code = cli.main(argv)
    return code, capsys.readouterr()


def test_help_marks_spatial_decomposed_legacy(capsys):
    with pytest.raises(SystemExit):
        cli.main(['solve', '--help'])
    text = ' '.join(capsys.readouterr().out.split())
    assert 'LEGACY: spatial-decomposed' in text
    assert 'spatial-portfolio' in text


def test_legacy_profile_warns_on_stderr_only(tmp_path, capsys):
    code, cap = _solve('spatial-decomposed', tmp_path, capsys)
    assert code in (0, 4)
    for word in ('LEGACY', 'spatial-decomposed', 'spatial-portfolio'):
        assert word in cap.err
    assert 'LEGACY' not in cap.out
    json.loads(cap.out)


def test_other_profile_does_not_warn(tmp_path, capsys):
    code, cap = _solve('spatial-reference', tmp_path, capsys)
    assert code in (0, 4)
    assert 'LEGACY' not in cap.err and 'LEGACY' not in cap.out
