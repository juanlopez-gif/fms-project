import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from fms.orchestration.integration import ROUNDS, apply, digest, qualify, tree_files, tree_identity
from fms.orchestration.seals import read_sealed, seal
from fms.orchestration.state import atomic_json


@pytest.fixture
def release(tmp_path):
    base, source, evidence, state = [tmp_path/item for item in ('base','source','evidence','state')]
    for path in (base,source,evidence,state):
        path.mkdir()
    (base/'first').write_bytes(b'original')
    (source/'first').write_bytes(b'corrected')
    (source/'second').write_bytes(b'added')
    approved = tree_identity(tree_files(source))
    (evidence/'probe').write_text('observed')
    reviews, bindings = [], {}
    for i, role in enumerate(ROUNDS):
        session, name = 'reviewer'+str(i), 'check'+str(i)
        log = evidence/(name+'.log')
        log.write_text('executed')
        atomic_json(evidence/'receipts'/(name+'.json'), dict(id=name,owner=session,status='finished',exit_code=0,
            source_snapshot=approved,snapshot_after=approved,argv=['python','check.py'],child_identity='123',
            finished_at='2026-12-02T00:00:00Z',log=log.name,log_sha256=digest(log.read_bytes())))
        report = evidence/(session+'.json')
        atomic_json(report,dict(task_id='audit',reviewer_session_id=session,role=role,snapshot=approved,
            verdict='pass',checks_executed=[name],findings=[],evidence_paths=['probe'],backend_kind='host'))
        reviews.append(report)
        bindings[session]=[1+i//2,role]
    decision = evidence/'decision.json'
    atomic_json(decision,dict(decision=dict(task_id='audit',decision_id='integrate-1',decider_session_id='decider',
        selected_alternative='integrate',alternatives=['integrate','hold'],rationale='checked',assumptions=[]),
        source_snapshot=approved,base_snapshot=tree_identity(tree_files(base)),authors=['author'],blocking_findings=[],
        review_hashes=[digest(r.read_bytes()) for r in reviews],evidence_hashes={'probe':digest(b'observed')}))
    store=evidence/'objects'
    gate=qualify(base,source,evidence,decision,reviews,store,authors=['author'],bindings=bindings)
    path=evidence/'gate.json'
    atomic_json(path,gate)
    return base,source,evidence,state,path,seal(path,store),store


@pytest.mark.parametrize('optimized',[False,True])
@pytest.mark.parametrize('mismatch',['gate','source','destination','sealed','evidence'])
def test_refuse_before_product_write(release,optimized,mismatch):
    base,source,evidence,state,path,key,store=release
    if mismatch=='gate':
        key='0'*64
    elif mismatch=='source':
        (source/'second').write_bytes(b'else')
    elif mismatch=='destination':
        (base/'second').write_bytes(b'local change')
    elif mismatch=='evidence':
        (evidence/'probe').write_bytes(b'changed approval input')
    else:
        tracked=digest(b'observed')
        (store/tracked).chmod(0o600)
        (store/tracked).write_bytes(b'changed')
    before=tree_files(base)
    action=[sys.executable]+(['-O'] if optimized else [])+['-m','fms.orchestration.integration','--gate',str(path),
        '--source',str(source),'--destination',str(base),'--store',str(store),'--state-dir',str(state),'--expected-gate',key]
    # Exercise the same import mechanism as the parent (source tree or installed wheel).
    import fms
    env=dict(os.environ,PYTHONPATH=str(Path(fms.__file__).resolve().parents[1]))
    result=subprocess.run(action,env=env,capture_output=True)
    assert result.returncode and tree_files(base)==before and not list(state.glob('*.json'))


def test_resume_real_interrupted_destination(release):
    base,source,evidence,state,path,key,store=release
    import fms
    child="""
import os,sys
from pathlib import Path
from fms.orchestration.integration import apply
gate,source,dest,store,state=map(Path,sys.argv[1:6])
apply(gate,sys.argv[6],source,dest,store,state,after_write=lambda name:os._exit(82))
"""
    proc=subprocess.run([sys.executable,'-c',child,str(path),str(source),str(base),str(store),str(state),key],
                        env=dict(os.environ,PYTHONPATH=str(Path(fms.__file__).resolve().parents[1])))
    assert proc.returncode==82 and (base/'first').read_bytes()==b'corrected' and not (base/'second').exists()
    one=apply(path,key,source,base,store,state)
    assert tree_files(base)==tree_files(source) and apply(path,key,source,base,store,state)==one
    assert read_sealed(store,key)==path.read_bytes()


def test_gate_and_release_snapshot_use_identical_nested_ordering(tmp_path):
    from fms.orchestration.snapshot import snapshot
    (tmp_path/'notes').mkdir()
    (tmp_path/'notes'/'current').write_text('nested')
    (tmp_path/'notes.json').write_text('{}')
    assert tree_identity(tree_files(tmp_path))==snapshot(tmp_path)


def test_sealing_rejects_an_existing_alias_of_a_mutable_original(tmp_path):
    original=tmp_path/'original';original.write_bytes(b'document')
    store=tmp_path/'objects';store.mkdir(mode=0o700)
    h=digest(original.read_bytes())
    os.link(original,store/h)
    with pytest.raises(ValueError):
        seal(original,store)
    (store/h).unlink()
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as executor:
        assert set(executor.map(lambda _:seal(original,store),range(12)))=={h}
    original.write_bytes(b'addendum')
    assert read_sealed(store,h)==b'document'

def test_sealing_recovers_an_interruption_after_link_and_rejects_shared_store(tmp_path):
    store=tmp_path/'sealed'
    source=tmp_path/'approved';source.write_bytes(b'approved document')
    content_hash=digest(source.read_bytes())
    pid=os.fork()
    if pid==0:
        publish=os.link
        def interrupted(*args,**kwargs):
            publish(*args,**kwargs)
            os._exit(92)
        os.link=interrupted
        seal(source,store)
        os._exit(0)
    _,result=os.waitpid(pid,0)
    assert os.waitstatus_to_exitcode(result) in (0,92)
    assert read_sealed(store,content_hash)==source.read_bytes()
    assert seal(source,store)==content_hash
    assert read_sealed(store,content_hash)==source.read_bytes()
    assert (store/content_hash).stat().st_nlink==1
    shared=tmp_path/'shared';shared.mkdir();shared.chmod(0o777)
    with pytest.raises((ValueError,PermissionError)):
        seal(source,shared)


def test_sealing_never_unlinks_original_named_like_a_staging_file(tmp_path):
    store=tmp_path/'store';store.mkdir(mode=0o700)
    source=store/('.seal-'+'1'*32);source.write_bytes(b'approved')
    source.chmod(0o400)
    identity=digest(source.read_bytes());os.link(source,store/identity)
    with pytest.raises(ValueError):
        seal(source,store)
    assert source.exists() and source.read_bytes()==b'approved'
