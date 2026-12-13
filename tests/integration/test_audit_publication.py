"""Exercise interruption, exclusive publication and recovery via real subprocesses."""
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from copy import deepcopy
from pathlib import Path

import pytest

from fms.domain.schemas import load_instance
from fms.simulation.portability import apply_profile
from fms.validation.perturbations import verify_checkpoint
from fms.validation.spacetime import digest

ROOT = Path(__file__).resolve().parents[2]
PORTABLE = ROOT / 'instances/perturbations/portable_cell_d05.json'
SPATIAL = ROOT / 'instances/tiny/p6_joint_d05.json'


def read(path):
    return json.loads(path.read_text())


# Test-only barrier: once the watched checkpoint holds a physical completion, the child blocks until SIGINT,
# so the interruption never races with a fast host finishing the run. Bounded: no SIGINT -> exit 3.
BARRIER_WRAPPER = """
import os, signal, sys, json
from fms.orchestration.publication import RunOutput
watched = os.path.abspath(sys.argv[1])
original = RunOutput.checkpoint
def checkpoint(self, value):
    original(self, value)
    if os.path.abspath(os.path.join(self.path, 'checkpoint.json')) == watched and value['state']['completed']:
        signal.signal(signal.SIGALRM, lambda *_: os._exit(3))
        signal.alarm(120)
        signal.pause()
        os._exit(3)
RunOutput.checkpoint = checkpoint
from fms.cli import main
sys.exit(main(sys.argv[2:]))
"""


def start(*args, barrier=None):
    command = [sys.executable, '-m', 'fms.cli', '--root', str(ROOT), *map(str,args)]
    if barrier is not None:
        command = [sys.executable, '-c', BARRIER_WRAPPER, str(barrier), *command[3:]]
    print('command', json.dumps(command), flush=True)
    env = dict(os.environ, PYTHONPATH=str(ROOT/'src'))  # test the tree under test, not an installed fms
    return subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def finish(process, expected):
    stdout, stderr = process.communicate(timeout=120)
    print('exit', process.returncode, (stdout or stderr)[:350], flush=True)
    assert process.returncode in expected, (stdout, stderr)
    return process.returncode


def interrupt_after_checkpoint(args, checkpoint_path, observer_delay=0.):
    process = start(*args, barrier=checkpoint_path)
    deadline = time.monotonic() + 120
    try:
        while time.monotonic() < deadline:
            if checkpoint_path.is_file():
                observed = read(checkpoint_path)
                if observed['state']['completed']:
                    time.sleep(observer_delay)
                    process.send_signal(signal.SIGINT)
                    finish(process, {-signal.SIGINT, 130})
                    current = read(checkpoint_path)
                    events = observed['trace']['events']
                    assert current['trace']['events'][:len(events)] == events
                    return current
            assert process.poll() is None, process.communicate()
            time.sleep(.005)
        pytest.fail('no verified checkpoint with a confirmed physical completion')
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate()


def four_job_instance(tmp_path):
    raw = load_instance(PORTABLE).model_dump()
    job = raw['jobs'][0]
    raw['jobs'] = [dict(deepcopy(job), id=f'job_{j}', release=j*30.,
                        operations=[dict(op, id=f'op_{j}_{k}') for k, op in enumerate(job['operations'])])
                   for j in range(4)]
    instance_path = tmp_path/'four.json'
    instance_path.write_text(json.dumps(raw))
    config = tmp_path/'config.json'
    config.write_text(json.dumps({'lost_ack':True,'duplicate_submit':True}))
    base = ['simulate','--instance',instance_path,'--replan','--routing-seconds','90']
    return instance_path, config, base


def test_interrupt_barrier_survives_slow_observer(tmp_path):
    instance_path, config, base = four_job_instance(tmp_path)
    actual = tmp_path/'actual'
    prefix = interrupt_after_checkpoint([*base,'--perturbations',config,'--out',actual],
                                        actual/'checkpoint.json', observer_delay=2.)
    assert verify_checkpoint(load_instance(instance_path), prefix)['valid']
    assert not (actual/'receipt.json').exists()


def test_interrupt_four_job_actual_and_nominal_then_resume(tmp_path):
    instance_path, config, base = four_job_instance(tmp_path)
    actual, comparison, resumed = (tmp_path/name for name in ('actual','comparison','resumed'))
    prefix = interrupt_after_checkpoint([*base,'--perturbations',config,'--out',actual],
                                        actual/'checkpoint.json')
    assert verify_checkpoint(load_instance(instance_path), prefix)['valid']
    assert not (actual/'receipt.json').exists()
    finish(start(*base, '--checkpoint',actual/'checkpoint.json','--out',resumed), {0})
    restart = read(resumed/'receipt.json')
    interrupt_after_checkpoint([*base,'--perturbations',config,'--out',comparison],
                               comparison/'nominal/checkpoint.json')
    reference = read(comparison/'receipt.json')
    assert reference['executable'] and not (comparison/'nominal/receipt.json').exists()
    finish(start('verify-perturbation','--bundle',comparison/'perturbation_bundle.json'), {0})
    for field in ('commands','acknowledgements','retries'):
        assert restart[field] == reference[field]
        assert restart[field][:len(prefix[field])] == prefix[field]
    orders = [c['order_id'] for c in restart['commands']]
    actions = [e['action']['id'] for e in restart['actual_trace']['events'] if e['type']=='START']
    assert len(orders) == len(set(orders)) == len(actions) == len(set(actions))
    for field in ('physical_actions','commands'):
        assert restart['bundle'][field] == reference['bundle'][field]
    assert restart['actual_trace']['events'] == reference['actual_trace']['events']
    assert restart['actual_trace']['events'][:len(prefix['trace']['events'])] == prefix['trace']['events']
    assert restart['checkpoint']['state'] == reference['checkpoint']['state']
    assert restart['checkpoint']['dispatch_counter'] == reference['checkpoint']['dispatch_counter']
    assert restart['plan']['trajectories'] == reference['plan']['trajectories']
    print('confirmed',prefix['timestamp'],prefix['digest'],'events',len(prefix['trace']['events']),
          'orders',len(orders),digest(orders),'final custody',digest(restart['checkpoint']['state']),
          'trajectories',digest(restart['plan']['trajectories']))


@pytest.mark.parametrize('interface', ['replan','solve'])
def test_output_isolated_for_failure_timeout_and_competing_writers(interface, tmp_path):
    def command(out, mode='success'):
        if interface == 'replan':
            source = PORTABLE
            if mode == 'invalid':
                cfg = read(ROOT/'experiments/portability.json')
                wide = apply_profile(load_instance(ROOT/cfg['incompatible_instances'][0]), cfg['profiles'][1]['profile'])
                source = tmp_path/'invalid-cell.json'
                source.write_text(wide.model_dump_json())
            return ['simulate','--instance',source,'--replan','--out',out,
                    '--max-events','0' if mode == 'timeout' else '1000']
        args = ['solve','--instance',SPATIAL,'--profile','spatial-reference','--out',out,
                '--routing-seconds','0' if mode == 'timeout' else '8']
        if mode == 'invalid':
            graphs = tmp_path/'invalid-graphs.json'
            graphs.write_text(json.dumps({'arbitrary':'missing required vehicle graph'}))
            args.extend(['--graphs',graphs])
        return args
    previous = tmp_path/'success'
    finish(start(*command(previous)), {0})
    previous_hashes = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in previous.iterdir() if p.is_file()}
    for mode in ('timeout','invalid'):
        rejected = start(*command(previous,mode))
        stdout, stderr = rejected.communicate(timeout=90)
        assert rejected.returncode == 2 and 'fresh --out' in stderr
        assert previous_hashes == {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in previous.iterdir() if p.is_file()}
        dest = tmp_path/mode
        finish(start(*command(dest,mode)), {5} if interface == 'solve' and mode == 'invalid' else {4})
        if interface == 'replan':
            assert read(dest/'receipt.json')['status'] == ('TIMEOUT' if mode=='timeout' else 'SAFE_STOP_FAILED')
            assert not (dest/'perturbation_bundle.json').exists()
            finish(start('verify-perturbation','--bundle',dest/'perturbation_bundle.json'), {2})
            finish(start('visualize','--trace',dest/'actual_trace.json','--out',tmp_path/(mode+'-view')), {2})
        else:
            assert not (dest/'plan.json').exists()
            finish(start('verify','--instance',SPATIAL,'--plan',dest/'unvalidated_plan.json'), {4})
            assert read(dest/'unvalidated_plan.json')['status'] == ('UNKNOWN' if mode=='timeout' else 'MODEL_INVALID')
            assert not (dest/'spatial_bundle.json').exists()
            finish(start('visualize','--trace',dest/'trace.json','--out',tmp_path/(mode+'-view')), {2})
        success_trace = previous/('actual_trace.json' if interface == 'replan' else 'trace.json')
        finish(start('visualize','--trace',success_trace,'--out',dest/'other.html'), {2})
        assert not (dest/'other.html').exists()
    raced = tmp_path/'race'
    first, second = start(*command(raced,'timeout')), start(*command(raced,'timeout'))
    assert sorted([finish(first,{2,4}),finish(second,{2,4})]) == [2,4]
    print('preserved',previous_hashes,'winner', (raced/'.fms-run').read_text().strip())
