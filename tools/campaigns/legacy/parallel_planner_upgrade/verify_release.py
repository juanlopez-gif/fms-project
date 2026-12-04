"""Check engineering evidence and independent reports before integrating source."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from xml.etree import ElementTree

from fms.orchestration.schemas import ReviewReport
from fms.orchestration.snapshot import snapshot
from fms.orchestration.state import atomic_json
from fms.orchestration.supervisor import Supervisor

BASE = Path(__file__).absolute().parent
ROOT = BASE.parents[1]
WORK = BASE/'worktree'


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def engineering(checkpoint, run_id):
    result = {}
    code = checkpoint['candidate_snapshot']
    base = WORK/'artifacts'/run_id
    assert snapshot(WORK) == code and not subprocess.check_output(
        ['git', 'status', '--porcelain'], cwd=WORK, text=True,
    ), 'working tree differs from frozen candidate'
    assert all(digest(ROOT/path)==sha for path,sha in checkpoint['protected_files'].items())
    root_receipts = {}
    supervisor = Supervisor(WORK)
    state = supervisor._read()
    groups = ['smoke','operations','layout','reference','suite']
    if any(candidate['status']=='changes_required_full_terminal_policy'
           for candidate in checkpoint['prior_candidates']):
        groups.append('terminal')
    for group in groups:
        completed = read(base/f'{group}_qualification.json')
        planned = read(base/f'{group}_commands.json')
        assert [entry['case'] for entry in completed]==[entry['case'] for entry in planned]
        for entry in completed:
            assert entry['exit_code']==0
            rec = read(BASE/'receipts'/f"{run_id}_{entry['case']}.json")
            assert rec==state['commands'][entry['receipt']]
            assert rec['snapshot']==code and rec['session_id']=='/root'
            supervisor._check_receipts(state,[rec['id']],code,'/root')
            for output,sha in rec.get('output_artifacts',{}).items():
                assert digest(WORK/output)==sha, output
            root_receipts[entry['case']]=rec['id']
    result['engineering_receipts']=root_receipts
    junit=ElementTree.parse(base/'full_suite.xml')
    cases=junit.findall('.//testcase')
    assert len(cases)>=1011
    assert len({(case.attrib['classname'],case.attrib['name']) for case in cases})==len(cases)
    assert not any(junit.findall('.//'+state) for state in ('failure','error','skipped'))
    result['suite_passed']=len(cases)
    best={}
    for name,target in (('cell',391),('expanded',1076)):
        run_paths=[base/f'{name}_parallel_{seconds}' for seconds in (15,60,180)]
        runs=[read(folder/'result.json') for folder in run_paths]
        baseline=read(base/f'{name}_serial'/'result.json')
        assert all(r['source_snapshot']==code and r['instance_hash']==baseline['instance_hash'] for r in runs)
        if name=='expanded' and 'expanded_seed31' in root_receipts:
            seeded=read(base/'expanded_seed31/result.json')
            assert seeded['source_snapshot']==code and seeded['original_instance_sha256']==baseline['original_instance_sha256']
            assert seeded['solver_config']=={**baseline['solver_config'], 'random_seed':31}
            run_paths.append(base/'expanded_seed31')
            runs.append(seeded)
        good=[(record,folder) for record,folder in zip(runs,run_paths) if record['executable']]
        qualified=[(record,folder) for record,folder in good if all(
            record['activity'][category]['duration_ge2']>0
            for category in ('translation','processing','handling','active_jobs')
        )]
        selected,selected_folder=min(qualified,key=lambda pair:(pair[0]['objective'],pair[0]['movement']))
        assert selected['objective']<=target<baseline['objective']
        assert selected['common_scope_gap']['lower_bound_ticks']>0
        strongest=[]
        for run, folder in good:
            history=read(folder/'progress.json')
            assert history and all(e['status']=='SPATIOTEMPORAL_VALIDATED' for e in history)
            pairs=[(e['objective'],e['movement']) for e in history]
            assert all(one>two for one,two in zip(pairs,pairs[1:]))
            assert pairs[-1]==(run['objective'],run['movement'])
            strongest.append(run['common_scope_gap']['lower_bound_ticks'])
        best[name]={'objective':selected['objective'],'movement':selected['movement'],'serial':baseline['objective'],
                    'budget':selected['requested_wall_seconds'], 'seed':selected['solver_config']['random_seed'],
                    'published_result':str((selected_folder/'result.json').relative_to(BASE)),
                    'largest_valid_common_bound_on_same_instance':max(strongest)}
    result['best_parallel']=best
    for name in ('tiny_joint','static_joint'):
        folder=base/name
        plan=read(folder/'plan.json')
        enumeration=read(folder/'enumeration.json')
        assert plan['lexicographic_optimal'] and enumeration['exhaustive']
        assert plan['objective']==enumeration['objective']
        assert plan['movement_objective']==enumeration['secondary_objective']
    if 'e1_joint_equivalence' in root_receipts:
        eq=read(base/'e1_joint_equivalence/equivalence.json')
        assert eq['equivalent'] and eq['current_snapshot']==code
        assert eq['fingerprints']['primary_result']['objective']==38
        assert eq['fingerprints']['primary_result']['status']=='OPTIMAL'
        assert eq['fingerprints']['new_solver_calls']==0
        previous=Path(eq['source_case'])
        assert digest(previous/'plan.json')==eq['fingerprints']['plan_file_sha256']
        assert digest(previous/'bundle.json')==eq['fingerprints']['bundle_file_sha256']
        result['e1_equivalence']=eq
    tight=read(base/'e1_tight/result.json')
    assert tight['executable'] and tight['activity']['processing']['duration_ge2']>0
    assert read(base/'layout_exact_tiny/selected_layout.json')['certificate']['kind']=='FINITE_SET_OPTIMAL'
    for name in ('uniform','adaptive','local','serial'):
        layout=read(base/f'layout_{name}/results.json')
        assert layout['selection_status']=='SELECTED'
        assert layout['oos_results'] and all(row['selection_hash']==layout['selection_hash']
                                             for row in layout['oos_results'])
    if 'terminal' in groups:
        policy = read(base/'terminal_admission/summary.json')
        assert policy['snapshot']==code
        for name,proven in policy['entries'].items():
            expected=name in {'stationary_used','configured_parking','stationary_idle'}
            assert proven['import_valid']==proven['warm_valid']==expected
            if not expected:
                assert proven['cli']['exit_code']==4 and proven['cache']['replay_attempts']==1
                assert proven['cache']['refused']
        assert len(policy['entries'])==6
        result['terminal_policy']=policy
        sensitivity = read(base/'archived_seed_replay/summary.json')
        assert sensitivity['snapshot']==code and sensitivity['new_solver_calls']==0
        assert len(sensitivity['rows'])==12
        assert all(digest(Path(row['source']))==row['source_sha256'] and
                   digest(Path(row['validated_bundle']))==row['validated_sha256'] and
                   row['validated_snapshot']==code for row in sensitivity['rows'])
        result['archived_sensitivity_replayed']=sensitivity
    if any(candidate['status']=='changes_required_yaw_arithmetic'
           for candidate in checkpoint['prior_candidates']):
        assert 'angular_admission' in root_receipts
        angular = read(base/'angular_admission/summary.json')
        assert angular['snapshot']==code
        cases = angular['cases']
        assert len(cases)==10
        for name,test in cases.items():
            allowed = name.endswith(('normalized','single_wrap')) or name=='equivalent_large'
            assert test['expected']==test['executable']==test['warm_valid']==allowed
            assert test['cli_exit']==(0 if allowed else 4)
        result['angular_policy']=angular
    if any(candidate['status']=='changes_required_rendering_and_collision_coverage'
           for candidate in checkpoint['prior_candidates']):
        assert 'c6_regressions' in root_receipts
        regressions = read(base/'c6_regressions/summary.json')
        assert regressions['snapshot']==code
        assert set(regressions['docks'])=={
            'zero_dock_tolerance','sub_ulp_dock_tolerance','within_dock','outside_dock',
        }
        for name,row in regressions['docks'].items():
            valid=name=='within_dock'
            assert row['executable']==valid and row['cli_exit']==(0 if valid else 4)
            assert row['warm']==('accepted' if valid else 'refused')
        assert set(regressions['collisions'])=={'idle_first','carrier_first'}
        assert all(row['geometry_rejected'] and row['replay_rejected']
                   for row in regressions['collisions'].values())
        assert set(regressions['visuals'])=={'initial_turn','mid_plan_turn','bounded_cut','silent'}
        assert all(row['executable'] and row['cli_exit']==0 and row['error']<1e-12
                   for row in regressions['visuals'].values())
        result['c6_regressions']=regressions
    if any(candidate['status']=='changes_required_antipodal_rendering'
           for candidate in checkpoint['prior_candidates']):
        assert 'c7_antipodal' in root_receipts
        antipodal = read(base/'c7_antipodal/summary.json')
        assert antipodal['snapshot']==code
        assert set(antipodal['visuals'])=={'wrap_positive','wrap_negative','unwrapped_control'}
        assert all(row['executable'] and row['cli_exit']==0 and row['error']<1e-12
                   for row in antipodal['visuals'].values())
        result['c7_antipodal']=antipodal
    return result


def independent(checkpoint, reports):
    assert len(reports)==4, 'two A/B rounds are required'
    code = checkpoint['candidate_snapshot']
    supervisor = Supervisor(WORK)
    state = supervisor._read()
    result = []
    for index,path in enumerate(reports):
        report = ReviewReport.model_validate_json(path.read_text())
        role = 'math_verifier' if index%2==0 else 'simulation_verifier'
        assert report.task_id=='parallel-planner-upgrade' and report.role==role
        assert report.verdict=='pass' and report.snapshot==code and not report.findings
        assert report.backend_kind=='host'
        assert report.reviewer_session_id not in {row['session'] for row in result}
        registered=[entry for entry in checkpoint['sessions'] if entry['session']==report.reviewer_session_id]
        assert registered and all(entry['role']==role for entry in registered)
        supervisor._check_receipts(state,report.checks_executed,code,report.reviewer_session_id)
        evidence=supervisor._manifest(report.evidence_paths)
        result.append(dict(round=index//2+1,session=report.reviewer_session_id,role=role,
                           report=str(path),sha256=digest(path),evidence=evidence))
    return result


def evaluation(checkpoint, inputs, results, owner):
    """Bind the blinded paired evaluation and its observable outcomes to the gate."""
    supervisor = Supervisor(WORK)
    state = supervisor._read()
    code = checkpoint['candidate_snapshot']
    manifest = inputs/'precommit.json'
    committed = read(manifest)
    contract = BASE/'architecture/experiment_contract.json'
    assert committed['snapshot']==code
    assert committed['contract_sha256']==digest(contract)==checkpoint['architecture_hashes'][
        'architecture/experiment_contract.json']
    assert committed['generator_sha256']==digest(BASE/'prepare_heldout.py')
    policy = read(contract)['heldout_precommitment']
    seeds = policy['fallback_seeds'] if committed['opened_fallback'] else policy['seeds']
    names = {(f'{Path(base).stem}_{seed}', seed) for base in policy['new_original_geometries'] for seed in seeds}
    cases = committed['cases']
    assert len(cases)==len(names)==6 and {(c['case'],c['seed']) for c in cases}==names
    assert len({c['physical_identity'] for c in cases})==6
    assert committed['profiles']==['serial','parallel']
    assert committed['solver_seconds_per_call']==5 and committed['planning_wall_seconds_per_method']==60
    assert committed['max_iterations']==6
    hashes = {}
    for case in cases:
        path = Path(case['path'])
        assert path==inputs/(case['case']+'.json')
        assert digest(path)==case['sha256']
        hashes[case['case']]=case['sha256']
    rows_file = results/'paired_results.json'
    rows = read(rows_file)
    assert [(row['case'],row['profile']) for row in rows]==[
        (case, profile) for case in hashes for profile in ['serial','parallel']]
    manifest_path = str(manifest.relative_to(WORK))
    freezes = [receipt for receipt in state['commands'].values()
               if receipt['session_id']==owner and receipt['snapshot']==code
               and receipt.get('output_artifacts',{}).get(manifest_path)==digest(manifest)]
    assert len(freezes)==1
    freeze = freezes[0]
    supervisor._check_receipts(state, [freeze['id']], code, owner)
    if 'release_preset' in checkpoint:
        preset_path = BASE/checkpoint['release_preset']['path']
        assert digest(preset_path)==checkpoint['release_preset']['sha256']
        preset = read(preset_path)
        frozen = preset['independent_evaluation']
        assert preset['snapshot']==code and preset['frozen_at']<=freeze['started_at']
        assert frozen['seeds']==seeds and frozen['profiles']==committed['profiles']
        assert frozen['planning_seconds']==committed['planning_wall_seconds_per_method']
        assert frozen['solver_seconds_per_call']==committed['solver_seconds_per_call']
        assert frozen['max_iterations']==committed['max_iterations']
    for case in cases:
        assert freeze['output_artifacts'][str(Path(case['path']).relative_to(WORK))]==case['sha256']
    receipts = [row['receipt_id'] for row in rows]
    supervisor._check_receipts(state, receipts, code, owner, require_success=False)
    pairs = {}
    for row in rows:
        receipt = state['commands'][row['receipt_id']]
        assert receipt['started_at']>=freeze['finished_at']
        assert row['exit_code']==receipt['exit_code'] and row['solver_usage']==receipt['solver_usage']
        assert str(BASE/'independent_final_reproduction_and_evaluation_budget.json') in receipt['solver_budget_paths']
        for output,sha in receipt.get('output_artifacts',{}).items():
            assert digest(WORK/output)==sha, output
        name, profile = row['case'], row['profile']
        folder = results/(name+'_'+profile)
        output = folder/'result.json'
        if row['result'] is None:
            assert row['exit_code']!=0 and not output.exists()
        else:
            result = row['result']
            assert result==read(output)
            assert receipt['output_artifacts'][str(output.relative_to(WORK))]==digest(output)
            assert result['profile']==profile and result['source_snapshot']==code
            assert result['original_instance_sha256']==hashes[name]
            assert result['requested_wall_seconds']==60 and result['solver_config']['max_time_seconds']==5
            if result['executable']:
                bundle = read(folder/'bundle.json')
                assert bundle['report']['executable'] and bundle['report']['geometry_validated']
                assert bundle['report']['plan_hash']==result['plan_hash']
                assert bundle['plan']['objective']==result['objective']
        pairs.setdefault(name,{})[profile] = row['result']
    differences = []
    for name,pair in pairs.items():
        if all(pair.values()):
            assert pair['serial']['instance_hash']==pair['parallel']['instance_hash']
        differences.append(dict(case=name, **{
            profile: result['objective'] if result and result['executable'] else None
            for profile,result in pair.items()
        }))
    return dict(inputs=str(inputs), results=str(results), owner=owner, receipts=receipts,
                freeze_receipt=freeze['id'],
                input_manifest_sha256=digest(manifest), paired_results_sha256=digest(rows_file),
                cases=differences)


def visual_evidence(checkpoint, directory, report, receipt_id):
    """Check that the browser and figures are traceable to the current raw bundles."""
    source = Supervisor(WORK)
    state = source._read()
    source._check_receipts(state, [receipt_id], checkpoint['candidate_snapshot'], '/root')
    proof = state['commands'][receipt_id]
    assert proof['output_artifacts'][str(report.relative_to(WORK))]==digest(report)
    browser = read(report)
    assert browser['passed']
    required = {'cell_parallel_180','expanded_parallel_180','static_parallel','static_differential','e1_parallel'}
    cases = {case['name'] for case in browser['cases']}
    assert required<=cases<=required|{'expanded_seed31'}
    traces = {}
    for row in browser['cases']:
        name = row['name']
        assert not row['errors'] and not row['remote_requests']
        folder = directory/name
        provenance_file = folder/'visual_provenance.json'
        provenance = read(provenance_file)
        bundle_file = Path(provenance['bundle_path'])
        assert bundle_file.parent.name==name and bundle_file.name=='bundle.json'
        assert digest(bundle_file)==provenance['bundle_sha256']
        bundle = read(bundle_file)
        assert bundle['report']['executable']
        assert bundle['plan']['code_snapshot']==checkpoint['candidate_snapshot']
        assert row['visual_sha256']==provenance['files']['animation.html']
        assert all(digest(folder/file)==sha for file,sha in provenance['files'].items())
        assert all(digest(report.parent/(name+'_'+mode+'.png'))==sha for mode,sha in row['images'].items())
        traces[name] = digest(provenance_file)
    result = dict(directory=str(directory), browser_report=str(report), receipt=receipt_id,
                  browser_report_sha256=digest(report), trace_manifests=traces)
    prior = {candidate['status'] for candidate in checkpoint['prior_candidates']}
    source = WORK/'artifacts'/checkpoint['qualification_run_id']
    regression = {}
    if 'changes_required_rendering_and_collision_coverage' in prior:
        regression.update({name:source/'c6_regressions' for name in
                           ('initial_turn','mid_plan_turn','bounded_cut','silent')})
    if 'changes_required_antipodal_rendering' in prior:
        regression.update({name:source/'c7_antipodal' for name in
                           ('wrap_positive','wrap_negative','unwrapped_control')})
    if regression:
        turns = browser['turn_regressions']
        assert len(turns)==len(regression) and {row['name'] for row in turns}==set(regression)
        for row in turns:
            name = row['name']
            image = report.parent/f'{name}_turn.png'
            assert digest(regression[name]/name/'cli'/'animation.html')==row['visual_sha256']
            assert digest(image)==row['image_sha256']
            assert proof['output_artifacts'][str(image.relative_to(WORK))]==row['image_sha256']
            assert len(row['samples'])==3 and all(sample['chord_error']<1e-12 for sample in row['samples'])
            assert not row['errors'] and not row['remote_requests']
        result['turn_regressions']=turns
    return result


def seed_sensitivity(checkpoint, report, owner, source_snapshot=None):
    supervisor = Supervisor(WORK)
    state = supervisor._read()
    code = source_snapshot or checkpoint['candidate_snapshot']
    assert code==checkpoint['candidate_snapshot'] or code in {c['snapshot'] for c in checkpoint['prior_candidates']}
    policy = read(BASE/'architecture/experiment_contract.json')['operations']
    rows = read(report)
    expected = [(Path(path).stem, seed, profile) for path in policy['cases']
                for seed in policy['replicates_if_seed_or_parallel_randomness_used']
                for profile in ('serial','parallel')]
    assert [(row['case'],row['seed'],row['profile']) for row in rows]==expected
    receipts = [row['receipt_id'] for row in rows]
    assert len(receipts)==len(set(receipts))
    best = {}
    for index,row in enumerate(rows):
        name,seed,profile = expected[index]
        receipt = state['commands'][row['receipt_id']]
        origin = owner if seed else '/root'
        supervisor._check_receipts(state,[receipt['id']],code,origin,require_success=False)
        assert receipt['exit_code']==row['command_exit_code']
        assert receipt['solver_usage']==row['solver_usage'] and receipt['runtime']==row['elapsed']
        plan_dir = Path(row['directory'])
        result_path = plan_dir/'result.json'
        result = row['result']
        if result is None:
            assert receipt['exit_code']!=0 and not result_path.exists()
            continue
        assert str(result_path.relative_to(WORK)) in receipt['output_artifacts']
        assert receipt['output_artifacts'][str(result_path.relative_to(WORK))]==digest(result_path)
        assert read(result_path)==result and result['source_snapshot']==code
        assert result['profile']==profile and result['solver_config']['random_seed']==seed
        assert result['requested_wall_seconds']==60 and result['iterations']==6
        if not result['executable']:
            continue
        bundle_path = plan_dir/'bundle.json'
        assert receipt['output_artifacts'][str(bundle_path.relative_to(WORK))]==digest(bundle_path)
        bundle = read(bundle_path)
        assert bundle['report']['executable'] and bundle['report']['geometry_validated']
        assert bundle['report']['plan_hash']==result['plan_hash']
        if profile=='parallel':
            previous = rows[index-1]['result']
            if previous:
                assert previous['instance_hash']==result['instance_hash']
            pair = [result['objective'], result['movement']]
            if name not in best or pair<best[name]['pair']:
                best[name] = dict(pair=pair, seed=seed, result=str(result_path))
    return dict(report=str(report), sha256=digest(report), owner=owner, snapshot=code,
                receipts=receipts, best_parallel=best)


def warm_evidence(checkpoint, path, cold):
    """Authenticate bounded continuations while keeping their costs separate."""
    supervisor = Supervisor(WORK)
    state = supervisor._read()
    code = checkpoint['candidate_snapshot']
    rows = read(path)
    assert len(rows)==len(cold) and {row['case'] for row in rows}==set(cold)
    receipts = [row['receipt'] for row in rows]
    supervisor._check_receipts(state,receipts,code,'/root')
    for row in rows:
        case=row['case']
        trial=path.parent/case
        source=cold[case]
        receipt=state['commands'][row['receipt']]
        files=receipt['output_artifacts']
        assert row['exit_code']==0 and row['solver_usage']==receipt['solver_usage']
        for name in ('result.json','progress.json','bundle.json','metrics.json','plan.json'):
            output=trial/name
            assert files[str(output.relative_to(WORK))]==digest(output)
        result=read(trial/'result.json')
        assert row['result']==result and result['snapshot']==code and result['executable']
        assert not result['cold_cost_included']
        assert result['requested_wall_seconds']==120 and result['max_iterations']==20
        original=BASE/source['published_result']
        assert result['instance_hash']==read(original)['instance_hash']
        assert result['seed_plan_file_sha256']==digest(original.parent/'plan.json')
        assert result['seed_pair']==row['input_pair']==[source['objective'],source['movement']]
        history=read(trial/'progress.json')
        pairs=[[entry['objective'],entry['movement']] for entry in history]
        assert pairs[0]==result['seed_pair'] and pairs[-1]==result['pair']
        assert all(entry['status']=='SPATIOTEMPORAL_VALIDATED' for entry in history)
        assert all(first>second for first,second in zip(pairs,pairs[1:]))
        bundle=read(trial/'bundle.json')
        assert bundle['report']['executable'] and bundle['report']['plan_hash']==result['plan_hash']
        assert [bundle['plan']['objective'],bundle['plan']['movement_objective']]==result['pair']
    return dict(path=str(path),sha256=digest(path),rows=rows)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id',required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--reviews',type=Path,nargs=4)
    parser.add_argument('--heldout',type=Path,nargs=2,metavar=('INPUTS','RESULTS'))
    parser.add_argument('--visuals',nargs=3,metavar=('DIRECTORY','REPORT','RECEIPT'))
    parser.add_argument('--sensitivity',type=Path)
    parser.add_argument('--warm',type=Path)
    args=parser.parse_args()
    checkpoint=read(BASE/'checkpoint.json')
    result=engineering(checkpoint,args.run_id)
    result['snapshot']=checkpoint['candidate_snapshot']
    if args.warm:
        result['warm_continuations']=warm_evidence(checkpoint,args.warm,result['best_parallel'])
    result['review_rounds']=independent(checkpoint,args.reviews) if args.reviews else []
    if args.reviews:
        assert args.heldout and args.visuals and args.sensitivity, (
            'held-out, seed sensitivity and browser evidence are required'
        )
        result['heldout'] = evaluation(checkpoint,*args.heldout,result['review_rounds'][-1]['session'])
        result['visuals'] = visual_evidence(
            checkpoint, Path(args.visuals[0]), Path(args.visuals[1]), args.visuals[2],
        )
        assert Path(result['best_parallel']['expanded']['published_result']).parent.name in result['visuals']['trace_manifests']
        if 'archived_sensitivity_replayed' in result:
            archive=result['archived_sensitivity_replayed']
            assert args.sensitivity==Path(archive['campaign']) and digest(args.sensitivity)==archive['campaign_sha256']
            previous={row['source_snapshot'] for row in archive['rows']}
            assert len(previous)==1
            result['sensitivity']=seed_sensitivity(
                checkpoint,args.sensitivity,'/root/upgrade_c4_a2',source_snapshot=previous.pop(),
            )
        else:
            result['sensitivity']=seed_sensitivity(checkpoint,args.sensitivity,result['review_rounds'][-2]['session'])
    result['integration_review_ready']=bool(args.reviews)
    assert not args.out.exists()
    atomic_json(args.out,result)
    print(json.dumps({k:v for k,v in result.items() if k!='engineering_receipts'},indent=2))


if __name__=='__main__':
    main()
