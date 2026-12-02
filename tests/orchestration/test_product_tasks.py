from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

from fms.orchestration.product_tasks import (
    Check, ProductBackend, ProductPolicy, Proposal, Replacement, apply_pending, proposed_files, sha,
)
from fms.orchestration.snapshot import snapshot


def policy():
    return ProductPolicy(task_id='component',work_area='artifacts/component',reads=['check.py'],
                         writes=['a.py','b.py'],checks=[Check(name='verified',argv=[sys.executable,'check.py'],seconds=3)])


def proposal(**changes):
    fields=dict(verdict='executed',summary='implemented',edits=[Replacement(path='a.py',old='',new='a=1')],findings=[])
    return Proposal(**{**fields,**changes})


def test_preflight_check_scope_and_version(tmp_path):
    area=tmp_path/'artifacts/component'; area.mkdir(parents=True);(area/'check.py').write_text('pass')
    spec=SimpleNamespace(task_id='component')
    ctx=dict(project_root=str(tmp_path),source_snapshot=snapshot(area),prompt='Implement the contract')
    backend=ProductBackend(policy(),executable=sys.executable)
    backend.preflight('executor',spec,ctx,None)
    with pytest.raises(ValueError,match='stale'):
        backend.preflight('executor',spec,{**ctx,'source_snapshot':'wrong'},None)
    backend=ProductBackend(policy().model_copy(update={'writes':['check.py']}),executable=sys.executable)
    with pytest.raises(ValueError,match='write scope'):
        backend.preflight('executor',spec,ctx,None)


def test_reviews_cannot_write_and_anchors_are_validated_before_writes(tmp_path):
    (tmp_path/'a.py').write_text('a=2')
    with pytest.raises(ValueError,match='reviewer cannot edit'):
        proposed_files(tmp_path,policy(),'simulation_verifier',proposal())
    with pytest.raises(ValueError,match='undeclared'):
        proposed_files(tmp_path,policy(),'executor',proposal(edits=[
            Replacement(path='a.py',old='a=2',new='a=3'),Replacement(path='outside',old='',new='forbidden')]))
    assert (tmp_path/'a.py').read_text()=='a=2' and not (tmp_path/'outside').exists()


def test_reconcile_partial_multifile_proposal_checks_all_files(tmp_path):
    area=tmp_path/'product';area.mkdir()
    staged=tmp_path/'private';staged.mkdir()
    (area/'a.py').write_text('edited')
    record={'edits':{name:dict(before=None,after=sha(b'edited'),text='edited',mode=0o600) for name in ('a.py','b.py')}}
    (area/'b.py').write_text('external')
    with pytest.raises(ValueError,match='conflict'):
        apply_pending(area,record,staged)
    assert (area/'b.py').read_text()=='external'
    (area/'b.py').unlink()
    apply_pending(area,record,staged)
    apply_pending(area,record,staged)
    assert sorted(p.read_text() for p in area.iterdir())==['edited','edited']


def test_preflight_reconciles_pending_publication_before_charging(tmp_path):
    from fms.orchestration.state import atomic_json
    area=tmp_path/'artifacts/component';area.mkdir(parents=True);(area/'check.py').write_text('pass')
    spec=SimpleNamespace(task_id='component')
    ctx=dict(project_root=str(tmp_path),source_snapshot=snapshot(area),prompt='Implement the contract')
    backend=ProductBackend(policy(),executable=sys.executable)
    staging=backend.transaction_dir(tmp_path,area)
    atomic_json(staging/'pending.json',dict(invocation='previous',status='applying',
        edits={'a.py':dict(before=None,after=sha(b'edited'),text='edited',mode=0o600)}))
    with pytest.raises(ValueError,match='stale'):
        backend.preflight('executor',spec,ctx,None)
    assert (area/'a.py').read_text()=='edited'
    backend.preflight('executor',spec,{**ctx,'source_snapshot':snapshot(area)},None)
