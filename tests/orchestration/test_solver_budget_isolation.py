import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from fms.orchestration.schemas import Budget
from fms.orchestration.supervisor import Supervisor

ROOT = Path(__file__).resolve().parents[2]
INSTANCE = ROOT / 'instances/tiny/p2_single.yaml'
LEDGER = 'state/solver_budget.json'


def digest(proj):
    d = hashlib.sha256()
    for p in sorted((proj / 'state').rglob('*')):
        if p.is_file():
            d.update(str(p.relative_to(proj)).encode())
            d.update(p.read_bytes())
    return d.hexdigest()


def files(proj):
    return sorted(str(p.relative_to(proj)) for p in (proj / 'state').rglob('*') if p.is_file())


def clean_env(monkeypatch):
    monkeypatch.delenv('FMS_SOLVER_LEDGERS', raising=False)
    monkeypatch.delenv('FMS_SOLVER_LEDGER_AUTODETECT', raising=False)


def project(tmp_path, seconds=5.0):
    proj = tmp_path / 'proj'
    Supervisor(proj, Budget(max_solver_seconds=seconds)).initialize()
    return proj


def cli_env(**extra):
    env = {k: v for k, v in os.environ.items()
           if k not in ('FMS_SOLVER_LEDGERS', 'FMS_SOLVER_LEDGER_AUTODETECT')}
    env['PYTHONPATH'] = str(ROOT / 'src')
    env.update(extra)
    return env


def run_cli(args, cwd, **extra):
    return subprocess.run([sys.executable, '-m', 'fms.cli', *args], cwd=cwd, env=cli_env(**extra),
                          capture_output=True, text=True)


def solve_args(out):
    return ['solve', '--profile', 'handling', '--instance', str(INSTANCE), '--out', str(out)]


def test_inprocess_solve_leaves_project_state_untouched(tmp_path, monkeypatch):
    from fms.domain.schemas import load_instance
    from fms.scheduling import handling_model
    proj = project(tmp_path)
    clean_env(monkeypatch)
    monkeypatch.chdir(proj)
    before = digest(proj)
    for root in (proj, None):
        plan = handling_model.solve(load_instance(INSTANCE), '0' * 64, root=root)
        assert plan.status == 'OPTIMAL'
        assert digest(proj) == before


def test_cli_solve_in_state_dir_leaves_state_untouched(tmp_path, monkeypatch):
    proj = project(tmp_path)
    before, names = digest(proj), files(proj)
    a = run_cli(solve_args(tmp_path / 'o1'), proj)
    b = run_cli(['--root', str(proj), *solve_args(tmp_path / 'o2')], tmp_path)
    assert a.returncode == 0, a.stderr
    assert b.returncode == 0, b.stderr
    assert digest(proj) == before
    assert files(proj) == names


def test_explicit_ledger_is_charged(tmp_path, monkeypatch):
    from fms.domain.schemas import load_instance
    from fms.orchestration.solver_budget import summary
    from fms.scheduling import handling_model
    proj = project(tmp_path)
    ledger = proj / LEDGER
    clean_env(monkeypatch)
    monkeypatch.setenv('FMS_SOLVER_LEDGERS', json.dumps([str(ledger)]))
    handling_model.solve(load_instance(INSTANCE), '0' * 64, root=tmp_path)
    assert summary(ledger)['measured_seconds'] > 0


def test_autodetect_opt_in_restores_project_ledger(tmp_path, monkeypatch):
    from fms.domain.schemas import load_instance
    from fms.orchestration.solver_budget import managed_paths
    from fms.scheduling import handling_model
    proj = project(tmp_path)
    clean_env(monkeypatch)
    monkeypatch.setenv('FMS_SOLVER_LEDGER_AUTODETECT', '1')
    assert managed_paths(proj) == [str((proj / LEDGER).resolve())]
    before = digest(proj)
    handling_model.solve(load_instance(INSTANCE), '0' * 64, root=proj)
    assert digest(proj) != before
    for value in ('0', '', 'true'):
        monkeypatch.setenv('FMS_SOLVER_LEDGER_AUTODETECT', value)
        assert managed_paths(proj) == []


def test_exhausted_ledger_exits_with_dedicated_code(tmp_path, monkeypatch):
    proj = project(tmp_path, 0.0)
    ledger = json.dumps([str(proj / LEDGER)])
    a = run_cli(solve_args(tmp_path / 'o1'), tmp_path, FMS_SOLVER_LEDGERS=ledger)
    assert a.returncode == 6
    assert 'SOLVER_BUDGET_EXHAUSTED' in a.stderr
    b = run_cli(solve_args(tmp_path / 'o2'), tmp_path)
    assert b.returncode == 0, b.stderr
    c = run_cli(['validate-instance', '--instance', str(INSTANCE)], tmp_path, FMS_SOLVER_LEDGERS=ledger)
    assert c.returncode == 0
