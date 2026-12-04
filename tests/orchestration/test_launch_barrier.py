"""Actual subprocess ordering and crash tests for the launch journal barrier."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import pytest
from fms.orchestration.schemas import Budget
from fms.orchestration.supervisor import Supervisor,GateError


def test_nested_actual_cli_waits_until_slow_parent_journal_releases_lock(tmp_path,monkeypatch):
    config=tmp_path/'orchestration.json';config.write_text(json.dumps(Budget().model_dump()))
    supervisor=Supervisor(tmp_path);supervisor.initialize()
    original=supervisor._save
    def slow_save(state,kind,detail):
        original(state,kind,detail)
        if kind=='command_process_started':time.sleep(.5)
    monkeypatch.setattr(supervisor,'_save',slow_save)
    receipt=supervisor.run_check([sys.executable,'-m','fms.cli','--root',str(tmp_path),'orchestrate','--config',str(config),'--resume'],'nested-cli',timeout=5)
    assert receipt['exit_code']==0
    assert receipt['launch_barrier']=='pipe-exec-v1'
    assert 'another supervisor' not in (tmp_path/receipt['artifact']).read_text()


def test_guard_timeout_includes_slow_journal_and_does_not_execute_command(tmp_path,monkeypatch):
    supervisor=Supervisor(tmp_path);supervisor.initialize()
    original=supervisor._save
    def slow_save(state,kind,detail):
        original(state,kind,detail)
        if kind=='command_process_started':time.sleep(.2)
    monkeypatch.setattr(supervisor,'_save',slow_save)
    receipt=supervisor.run_check([sys.executable,'-c','from pathlib import Path; Path("SIDE_EFFECT").write_text("bad")'],'timeout',timeout=.1)
    assert receipt['exit_code']==124 and not (tmp_path/'SIDE_EFFECT').exists()


def _guard_exited(pid: int) -> bool:
    """True si el proceso ya terminó: zombi, o /proc/<pid>/stat desapareció (ENOENT/ESRCH)."""
    try:
        text=Path(f'/proc/{pid}/stat').read_text()
    except (FileNotFoundError,ProcessLookupError):
        return True
    return text.rsplit(')',1)[1].split()[0]=='Z'


def test_guard_exited_treats_process_lookup_error_as_exit(monkeypatch):
    def gone(self,*a,**k):raise ProcessLookupError(3,'No such process')
    monkeypatch.setattr(Path,'read_text',gone)
    assert _guard_exited(12345) is True


def test_guard_exited_treats_missing_proc_entry_as_exit(monkeypatch):
    def missing(self,*a,**k):raise FileNotFoundError(2,'No such file')
    monkeypatch.setattr(Path,'read_text',missing)
    assert _guard_exited(12345) is True


def test_guard_exited_detects_zombie(monkeypatch):
    monkeypatch.setattr(Path,'read_text',lambda self,*a,**k:'123 (a) b) Z 1 123 123 0 -1')
    assert _guard_exited(123) is True


def test_guard_exited_false_for_live_process():
    assert _guard_exited(os.getpid()) is False


def test_parent_death_before_release_makes_guard_exit_without_side_effect(tmp_path):
    code='''from pathlib import Path
import sys,time
from fms.orchestration.supervisor import Supervisor
class Paused(Supervisor):
    def _save(self,state,kind,detail):
        super()._save(state,kind,detail)
        if kind=='command_process_started':
            Path('state/barrier_ready').write_text(str(detail['pid']))
            time.sleep(20)
s=Paused(Path.cwd());s.initialize()
s.run_check([sys.executable,'-c','from pathlib import Path; Path("SIDE_EFFECT").write_text("bad")'],'parent-crash',timeout=30)
'''
    owner=subprocess.Popen([sys.executable,'-c',code],cwd=tmp_path)
    child=None
    try:
        marker=tmp_path/'state/barrier_ready';deadline=time.monotonic()+5
        while not (marker.exists() and marker.read_text().strip()) and time.monotonic()<deadline:time.sleep(.02)
        assert marker.exists();child=int(marker.read_text())
        os.kill(owner.pid,signal.SIGKILL);owner.wait(timeout=3)
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            if _guard_exited(child):break
            time.sleep(.02)
        else:pytest.fail('launch guard survived parent EOF')
        assert not (tmp_path/'SIDE_EFFECT').exists()
        supervisor=Supervisor(tmp_path);state=supervisor.resume()
        receipt=next(iter(state['commands'].values()))
        assert receipt['status']=='uncertain'
        with pytest.raises(GateError,match='uncertain'):
            supervisor.run_check([sys.executable,'-c','print(1)'],'no-auto-repeat')
        supervisor.abandon_uncertain_command(receipt['id'],'test confirms guard EOF before declared side effect')
        assert supervisor.run_check([sys.executable,'-c','print(1)'],'after-explicit-reconcile')['exit_code']==0
    finally:
        if owner.poll() is None:owner.kill();owner.wait()
        if child:
            try:os.killpg(child,signal.SIGKILL)
            except ProcessLookupError:pass
