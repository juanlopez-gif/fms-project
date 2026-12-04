"""Integrate only a reviewed frozen upgrade, retaining the audited baseline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json, locked
from verify_release import engineering, evaluation, independent, seed_sensitivity, visual_evidence, warm_evidence

BASE = Path(__file__).absolute().parent
ROOT = BASE.parents[1]
WORK = BASE/'worktree'
BASE_COMMIT = 'ff8f5dd169d0bdcbeaf8aa5015f262478916cefb'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_file(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        staged=Path(stream.name)
    try:
        shutil.copy2(source, staged)
        os.replace(staged, target)
    finally:
        staged.unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id',required=True)
    parser.add_argument('--review-gate',type=Path,required=True)
    parser.add_argument('--decision',type=Path,required=True)
    args=parser.parse_args()
    receipt=BASE/'integration_receipt.json'
    with locked(BASE/'integration_lock'):
        assert not receipt.exists(), 'integration receipt exists; reconcile it before retrying'
        state_path=BASE/'checkpoint.json'
        state=json.loads(state_path.read_text())
        review=json.loads(args.review_gate.read_text())
        decision=json.loads(args.decision.read_text())
        frozen=state['candidate_snapshot']
        assert decision['integration_authorized'] and decision['snapshot']==review['snapshot']==frozen
        assert decision['review_gate_sha256']==sha(args.review_gate)
        assert review['integration_review_ready']
        assert snapshot(ROOT)==state['baseline_snapshot'], 'root changed since the isolation checkpoint'
        assert snapshot(WORK)==frozen
        assert not subprocess.check_output(['git','status','--porcelain'],cwd=WORK,text=True)
        assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,text=True).strip()==state['candidate_commit']
        qualified=engineering(state,args.run_id)
        assert qualified['engineering_receipts']==review['engineering_receipts']
        if 'warm_continuations' in review:
            warm=review['warm_continuations']
            assert warm_evidence(state,Path(warm['path']),qualified['best_parallel'])==warm
        paths=[Path(report['report']) for report in review['review_rounds']]
        assert independent(state,paths)==review['review_rounds']
        heldout=review['heldout']
        assert evaluation(
            state,Path(heldout['inputs']),Path(heldout['results']),review['review_rounds'][-1]['session'],
        )==heldout
        visuals=review['visuals']
        assert visual_evidence(
            state,Path(visuals['directory']),Path(visuals['browser_report']),visuals['receipt'],
        )==visuals
        sensitivity=review['sensitivity']
        assert seed_sensitivity(
            state,Path(sensitivity['report']),sensitivity['owner'],source_snapshot=sensitivity['snapshot'],
        )==sensitivity
        assert all(sha(ROOT/path)==expected for path,expected in state['protected_files'].items())
        raw=subprocess.check_output(
            ['git','diff','--name-status','--no-renames',f'{BASE_COMMIT}..HEAD'],
            cwd=WORK,text=True,
        )
        changes=[]
        for record in raw.splitlines():
            kind,name=record.split('\t',1)
            path=Path(name)
            assert kind in {'A','M'}, f'unexpected change type {kind}: {path}'
            assert (ROOT/path).resolve().is_relative_to(ROOT) and (WORK/path).is_file()
            assert (ROOT/path).exists()==(kind=='M')
            changes.append(dict(path=name,kind=kind,prior_sha256=sha(ROOT/path) if kind=='M' else None,
                                after_sha256=sha(WORK/path)))
        assert changes
        archive=BASE/'audited_baseline'
        subprocess.run(['git','worktree','add','--detach',str(archive),BASE_COMMIT],cwd=WORK,check=True)
        assert snapshot(archive)==state['baseline_snapshot']
        record=dict(status='prepared',started_at=time.time(),snapshot=frozen,
                    prior_snapshot=state['baseline_snapshot'],baseline_archive=str(archive),
                    review_gate_sha256=sha(args.review_gate),decision_sha256=sha(args.decision),files=changes)
        atomic_json(receipt,record)
        applied=[]
        try:
            for change in changes:
                path=Path(change['path'])
                assert (sha(ROOT/path) if (ROOT/path).is_file() else None)==change['prior_sha256'], path
                replace_file(WORK/path,ROOT/path)
                applied.append(change)
                assert sha(ROOT/path)==change['after_sha256']
            assert snapshot(ROOT)==frozen
            assert all(sha(ROOT/path)==expected for path,expected in state['protected_files'].items())
        except BaseException:
            for change in reversed(applied):
                path=Path(change['path'])
                if change['kind']=='A':
                    (ROOT/path).unlink()
                else:
                    replace_file(archive/path,ROOT/path)
            atomic_json(receipt,dict(record,status='rolled_back',rolled_back_at=time.time()))
            raise
        atomic_json(receipt,dict(record,status='integrated',finished_at=time.time(),
                                 historical_acceptance_retained=True))
        state.update(status='integrated_release',integration_receipt=str(receipt),
                     integration_snapshot=frozen,
                     next_action='Verify the released CLI against the integrated root and present the report.')
        atomic_json(state_path,state)
        print(f'Integrated {len(changes)} source files at {frozen}.')


if __name__=='__main__':
    main()
