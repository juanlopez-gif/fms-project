"""Paired scenario-cluster analysis with explicit failure coverage and SI time.

Resampling describes the supplied benchmark suite; it is not a guarantee about
unseen factories. Repeated seeds within one case are never independent clusters.
"""
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import random

from fms.orchestration.state import atomic_json

SUCCESS = {'FEASIBLE', 'OPTIMAL'}
FAILURE = {'INFEASIBLE', 'UNKNOWN', 'TIMEOUT', 'INVALID', 'ERROR', 'MODEL_INVALID'}
LEGACY_VERSION = 'paired-scenario-analysis-v1'
PHYSICAL_VERSION = 'paired-realization-analysis-v2'
VERSION = 'paired-plant-workload-analysis-v3'


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def _mean(values):
    return math.fsum(v / len(values) for v in values) if values else None


def _number(value, label, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f'{label} must be numeric')
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite or value < 0 or (positive and value == 0):
        raise ValueError(f'{label} must be finite and {"positive" if positive else "nonnegative"}')
    return value


def _rows(rows, baseline):
    if not isinstance(baseline, str) or not baseline:
        raise ValueError('baseline must be a nonempty method ID')
    try:
        clean = json.loads(json.dumps(list(rows), allow_nan=False))
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError('rows must be finite JSON-compatible records') from exc
    if not clean:
        raise ValueError('analysis requires recorded attempts')
    keys = set()
    for r in clean:
        if not isinstance(r, dict):
            raise ValueError('each analysis row must be an object')
        for name in ('scenario_id', 'method', 'resource_signature', 'realization_hash',
                     'config_hash', 'code_snapshot'):
            if not isinstance(r.get(name), str) or not r[name]:
                raise ValueError(f'{name} must be a nonempty string')
        if type(r.get('replicate_seed')) is not int or r['replicate_seed'] < 0:
            raise ValueError('replicate_seed must be a nonnegative integer')
        key = (r['scenario_id'], r['replicate_seed'], r['method'])
        if key in keys:
            raise ValueError(f'duplicate analysis row: {key}')
        keys.add(key)
        if r.get('evaluation_partition') != 'evaluation':
            raise ValueError('analysis accepts only frozen held-out evaluation rows')
        if type(r.get('executable')) is not bool:
            raise ValueError('executable must be a boolean')
        _number(r.get('time_unit_seconds'), 'time_unit_seconds', positive=True)
        if not isinstance(r.get('status'), str) or r['status'] not in SUCCESS | FAILURE:
            raise ValueError('unknown result status')
        if r['status'] in SUCCESS:
            if not r['executable']:
                raise ValueError('success requires independently verified executable result')
            for name in ('objective', 'movement'):
                _number(r.get(name), name)
                _number(r[name] * r['time_unit_seconds'], name + '_seconds')
        elif r['executable'] or r.get('objective') is not None or r.get('movement') is not None:
            raise ValueError('unsuccessful results must have executable=false and null metrics')
        if 'runtime_seconds' in r:
            _number(r['runtime_seconds'], 'runtime_seconds')
        if 'cache_hit' in r and type(r['cache_hit']) is not bool:
            raise ValueError('cache_hit must be a boolean')
    if baseline not in {r['method'] for r in clean}:
        raise ValueError('baseline method has no recorded attempts')
    if len({r['code_snapshot'] for r in clean}) != 1:
        raise ValueError('analysis cannot mix source snapshots')
    return sorted(clean, key=lambda r: (r['scenario_id'], r['replicate_seed'], r['method']))


def _percentile(sorted_values, probability):
    """Linear interpolation at p*(n-1), including both endpoint order statistics."""
    index = probability * (len(sorted_values) - 1)
    lo = math.floor(index)
    hi = math.ceil(index)
    fraction = index - lo
    return (1 - fraction) * sorted_values[lo] + fraction * sorted_values[hi]


def _interval(values, seed, samples):
    if not values:
        return dict(estimate=None, interval95=None, reason='no_complete_pairs', clusters=0)
    estimate = _mean(values)
    if len(values) < 2:
        return dict(estimate=estimate, interval95=None,
                    reason='insufficient_independent_scenarios', clusters=len(values))
    rng = random.Random(seed)
    draws = sorted(_mean([values[rng.randrange(len(values))] for _ in values])
                   for _ in range(samples))
    return dict(estimate=estimate, interval95=[_percentile(draws, .025),
                                             _percentile(draws, .975)],
                reason=None, clusters=len(values))


def _groups_by_realization(rows, *, use_sampling_group):
    """Seeds of one case and aliases sharing physical input belong to one cluster."""
    representatives = {r['scenario_id']: r['scenario_id'] for r in rows}
    def root(sid):
        while representatives[sid] != sid:
            representatives[sid] = representatives[representatives[sid]]
            sid = representatives[sid]
        return sid
    seen = {}
    for row in rows:
        sid = row['scenario_id']
        block = row.get('sampling_group_hash') if use_sampling_group else None
        identity = block or row.get('physical_scenario_hash') or _digest(
            [row['resource_signature'], row['realization_hash'], row['time_unit_seconds']])
        if identity in seen:
            a, b = sorted((root(sid), root(seen[identity])))
            representatives[b] = a
        else:
            seen[identity] = sid
    return {sid: root(sid) for sid in sorted(representatives)}


def analyze(rows, *, baseline, bootstrap_seed=0, bootstrap_samples=2000, analysis_version=VERSION):
    """Equal-weight scenario means of paired replicate differences, in seconds."""
    if type(bootstrap_seed) is not int or bootstrap_seed < 0:
        raise ValueError('bootstrap_seed must be a nonnegative integer')
    if type(bootstrap_samples) is not int or not 2 <= bootstrap_samples <= 100000:
        raise ValueError('bootstrap_samples must be an integer in [2,100000]')
    rows = _rows(rows, baseline)
    if analysis_version not in (VERSION, PHYSICAL_VERSION, LEGACY_VERSION):
        raise ValueError('unknown analysis version')
    supplied_groups = [r.get('sampling_group_hash') for r in rows]
    if analysis_version==VERSION and any('sampling_group_hash' in r for r in rows):
        if not all(isinstance(group,str) and len(group)==64 and all(c in '0123456789abcdef' for c in group)
                   for group in supplied_groups):
            raise ValueError('sampling group coverage or identity differs')
    if any('physical_scenario_hash' in r and (not isinstance(r['physical_scenario_hash'],str)
           or not r['physical_scenario_hash']) for r in rows):
        raise ValueError('physical scenario hash must be a nonempty string')
    groups_by_id = ({r['scenario_id']: r['scenario_id'] for r in rows} if analysis_version == LEGACY_VERSION
                    else _groups_by_realization(rows, use_sampling_group=analysis_version==VERSION))
    methods = sorted({r['method'] for r in rows})
    lookup = {(r['scenario_id'], r['replicate_seed'], r['method']): r for r in rows}
    coverage = []
    for method in methods:
        own = [r for r in rows if r['method'] == method]
        successful = [r for r in own if r['status'] in SUCCESS]
        grouped = defaultdict(list)
        for r in successful:
            grouped[groups_by_id[r['scenario_id']]].append(r)
        conditional = {}
        for field in ('objective', 'movement'):
            conditional[f'mean_{field}_seconds_conditional'] = _mean([
                _mean([r[field] * r['time_unit_seconds'] for r in group])
                for group in grouped.values()])
        runtimes = [r['runtime_seconds'] for r in own if 'runtime_seconds' in r]
        coverage.append(dict(method=method, attempted=len(own), successful=len(successful),
                             unsuccessful=len(own)-len(successful),
                             status_counts=dict(sorted(Counter(r['status'] for r in own).items())),
                             successful_scenarios=len(grouped),
                             cache_hits=sum(r.get('cache_hit', False) for r in own),
                             runtime_recorded_attempts=len(runtimes),
                             actual_runtime_seconds=math.fsum(runtimes) if len(runtimes)==len(own) else None,
                             **conditional))
    paired = []
    scenarios = []
    comparisons = []
    baseline_keys = {(r['scenario_id'], r['replicate_seed']) for r in rows if r['method']==baseline}
    for method in methods:
        if method == baseline:
            continue
        method_keys = {(r['scenario_id'], r['replicate_seed']) for r in rows if r['method']==method}
        counts = Counter()
        groups = defaultdict(list)
        budgets_verified = True
        for scenario, seed in sorted(baseline_keys | method_keys):
            left = lookup.get((scenario, seed, baseline))
            right = lookup.get((scenario, seed, method))
            row = dict(scenario_id=scenario, replicate_seed=seed, baseline=baseline, method=method,
                       baseline_status=left['status'] if left else None,
                       method_status=right['status'] if right else None,
                       objective_delta_seconds=None, movement_delta_seconds=None)
            if left is None or right is None:
                row['pair_status'] = 'MISSING_BASELINE' if left is None else 'MISSING_METHOD'
            else:
                if analysis_version==VERSION and left.get('sampling_group_hash')!=right.get('sampling_group_hash'):
                    raise ValueError('paired sampling group mismatch')
                if left.get('physical_scenario_hash') != right.get('physical_scenario_hash'):
                    raise ValueError('paired physical scenario mismatch')
                for field in ('resource_signature', 'realization_hash', 'time_unit_seconds'):
                    if left[field] != right[field]:
                        raise ValueError(f'paired {field} mismatch: {scenario}/{seed}/{method}')
                if ('common_budget' in left) != ('common_budget' in right) or left.get('common_budget') != right.get('common_budget'):
                    raise ValueError(f'paired common_budget mismatch: {scenario}/{seed}/{method}')
                budgets_verified &= 'common_budget' in left
                row['pair_status'] = 'COMPLETE' if left['status'] in SUCCESS and right['status'] in SUCCESS else 'INCOMPLETE'
                if row['pair_status'] == 'COMPLETE':
                    for field in ('objective', 'movement'):
                        row[field+'_delta_seconds'] = (right[field]-left[field])*left['time_unit_seconds']
                    groups[groups_by_id[scenario]].append(row)
            counts[row['pair_status']] += 1
            paired.append(row)
        values = {'objective': [], 'movement': []}
        for scenario, group in sorted(groups.items()):
            row = dict(scenario_id=scenario, method=method, baseline=baseline, paired_seeds=len(group))
            for field in values:
                value = _mean([r[field+'_delta_seconds'] for r in group])
                row[field+'_delta_seconds'] = value
                values[field].append(value)
            scenarios.append(row)
        comparisons.append(dict(method=method, baseline=baseline,
                                complete_pairs=counts['COMPLETE'], incomplete_pairs=counts['INCOMPLETE'],
                                missing_baseline=counts['MISSING_BASELINE'], missing_method=counts['MISSING_METHOD'],
                                union_pairs=sum(counts.values()), eligible_scenarios=len(groups),
                                budget_comparability='verified_presets' if budgets_verified and (baseline_keys & method_keys) else 'not_supplied',
                                **{field+'_delta_seconds': _interval(value, bootstrap_seed, bootstrap_samples)
                                   for field, value in values.items()}))
    report = dict(schema_version='1', analysis_version=analysis_version, baseline=baseline,
                code_snapshot=rows[0]['code_snapshot'], source_rows_hash=_digest(rows),
                units='seconds; raw input objective/movement remain ticks',
                configuration=dict(bootstrap_seed=bootstrap_seed, bootstrap_samples=bootstrap_samples,
                                   interval_probability=.95, quantile='linear p*(n-1)'),
                interpretation=dict(delta='method minus baseline; negative means lower time',
                                    eligibility='paired executable successes only; failures and missing pairs retained separately',
                                    aggregation='equal-weight scenario means of paired replicate differences',
                                    uncertainty='descriptive percentile cluster bootstrap over supplied independent scenario clusters; no population or hardware guarantee',
                                    resampling_unit='scenario_id, never individual operations or repeated seeds',
                                    limitations='conditional-on-joint-success comparisons can have selection bias when feasibility differs; read coverage with estimates'),
                rows=rows, methods=coverage, comparisons=comparisons,
                paired_results=paired, scenario_results=scenarios)
    if analysis_version != LEGACY_VERSION:
        report['realization_groups'] = groups_by_id
        report['interpretation'].update(
            aggregation='equal-weight means over physical scenario groups',
            resampling_unit='connected groups of scenario labels and identical physical inputs; repeats remain within one group')
    if analysis_version == VERSION and all(supplied_groups):
        report['interpretation'].update(
            aggregation='equal-weight means over fixed plant and workload groups',
            resampling_unit='plant-workload-v1: fixed floor geometry, generated releases and processing times, machine outages in seconds, and fleet availability; treatments remain within each group')
    return report


def _csv(path, rows, *, fields=None):
    fields = fields or sorted({key for row in rows for key in row})
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, sort_keys=True, allow_nan=False) if isinstance(v,(dict,list)) else v
                             for k,v in row.items()})


def _plots(report, out):
    # Keep headless font/config caches writable without touching personal settings.
    import atexit
    import os
    import shutil
    import tempfile
    if not os.environ.get('MPLCONFIGDIR'):
        config_dir = tempfile.mkdtemp(prefix='fms-matplotlib-')
        os.environ['MPLCONFIGDIR'] = config_dir
        atexit.register(shutil.rmtree, config_dir, ignore_errors=True)
    import matplotlib
    matplotlib.use('Agg', force=True)
    from matplotlib import pyplot as plt
    from matplotlib.ticker import MaxNLocator
    produced = []
    with plt.rc_context({'svg.hashsalt': report['source_rows_hash'], 'font.family':'DejaVu Sans'}):
        methods = report['methods']
        fig, ax = plt.subplots(figsize=(max(6,1.2*len(methods)),4.4), layout='constrained')
        names = [m['method'] for m in methods]
        completed = [m['successful'] for m in methods]
        uncertain = [sum(m['status_counts'].get(s,0) for s in ('UNKNOWN','TIMEOUT')) for m in methods]
        other = [m['unsuccessful']-u for m,u in zip(methods,uncertain)]
        ax.bar(names,completed,label='Executable success',color='#2c7f6b')
        ax.bar(names,uncertain,bottom=completed,label='Unknown / timeout',color='#dda735')
        ax.bar(names,other,bottom=[a+b for a,b in zip(completed,uncertain)],label='Other unsuccessful',color='#b64d52')
        ax.set(ylabel='Recorded attempts',title='Evaluation coverage (all recorded outcomes)')
        ax.yaxis.set_major_locator(MaxNLocator(integer=True));ax.tick_params(axis='x',rotation=20)
        ax.legend(loc='upper left',bbox_to_anchor=(1.01,1),fontsize=8);fig.text(.01,.015,'Missing pairs are listed separately in paired_results.csv.',fontsize=8)
        figures=[('coverage',fig)]
        for field,label in [('objective','Final-unload makespan'),('movement','Loaded + empty movement')]:
            comparisons=report['comparisons']
            fig,ax=plt.subplots(figsize=(8,max(3,1+len(comparisons)*.8)),layout='constrained')
            ax.axvline(0,color='#777777',linewidth=1)
            labels=[]
            for y,c in enumerate(comparisons):
                statistic=c[field+'_delta_seconds'];labels.append(c['method']+' vs '+report['baseline'])
                if statistic['estimate'] is None:
                    ax.text(.02,y,'No complete executable pairs',transform=ax.get_yaxis_transform(),va='center')
                else:
                    ax.plot(statistic['estimate'],y,'o',color='#23678b')
                    interval=statistic['interval95']
                    if interval is not None:
                        ax.hlines(y,*interval,color='#23678b',linewidth=2)
                        ax.vlines(interval,y-.08,y+.08,color='#23678b',linewidth=1)
                    else:
                        ax.annotate('interval not estimable',(statistic['estimate'],y),xytext=(7,8),textcoords='offset points',fontsize=8)
                ax.text(.98,y,f"n={c['eligible_scenarios']} cases, {c['complete_pairs']} pairs",
                        transform=ax.get_yaxis_transform(),ha='right',va='bottom',fontsize=8)
            ax.set_yticks(range(len(labels)),labels);ax.invert_yaxis()
            if not comparisons:
                ax.text(.5,.5,'Baseline only: no paired comparison',transform=ax.transAxes,ha='center')
            ax.set(xlabel='Method minus baseline (seconds)',title=label+' — equal scenario weights')
            ax.margins(x=.3)
            # Text-only missing comparisons do not contribute data limits.
            # Reserve half a categorical row above/below even with no points.
            ax.set_ylim(max(len(comparisons),1)-.5,-.5)
            fig.text(.01,.015,'95% descriptive scenario-cluster bootstrap; conditional on joint success. Read coverage.',fontsize=8)
            figures.append(('paired_'+field,fig))
        for stem,fig in figures:
            fig.get_layout_engine().set(rect=(0,.12,1,.88))
            for suffix in ('png','svg'):
                path=out/(stem+'.'+suffix)
                fig.savefig(path,dpi=150,metadata={'Date':None} if suffix=='svg' else {'Software':'fms '+VERSION})
                produced.append(path.name)
            plt.close(fig)
    return produced,matplotlib.__version__


def export_analysis(rows, out, *, baseline, bootstrap_seed=0, bootstrap_samples=2000):
    report=analyze(rows,baseline=baseline,bootstrap_seed=bootstrap_seed,bootstrap_samples=bootstrap_samples)
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    atomic_json(out/'source_rows.json',report['rows'])
    atomic_json(out/'summary.json',report)
    _csv(out/'source_rows.csv',report['rows'])
    _csv(out/'method_coverage.csv',report['methods'])
    _csv(out/'paired_results.csv',report['paired_results'],fields=['scenario_id','replicate_seed','baseline','method','baseline_status','method_status','objective_delta_seconds','movement_delta_seconds','pair_status'])
    _csv(out/'scenario_results.csv',report['scenario_results'],fields=['scenario_id','method','baseline','paired_seeds','objective_delta_seconds','movement_delta_seconds'])
    plot_files,version=_plots(report,out)
    names=['source_rows.json','source_rows.csv','summary.json','method_coverage.csv','paired_results.csv','scenario_results.csv',*plot_files]
    manifest=dict(schema_version='1',analysis_version=VERSION,code_snapshot=report['code_snapshot'],
                  source_rows_hash=report['source_rows_hash'],configuration=report['configuration'],baseline=baseline,
                  plotting=dict(library='matplotlib',version=version,backend='Agg',formats=['png','svg']),
                  artifacts={name:hashlib.sha256((out/name).read_bytes()).hexdigest() for name in names})
    atomic_json(out/'manifest.json',manifest)
    return report
