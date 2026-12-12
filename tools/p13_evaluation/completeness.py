"""Completeness oracle of the P13 evaluation (D-04, amendments P13-T09 and P13-T09b).

Usage: python tools/p13_evaluation/completeness.py <results_dir> [--root <root>]
(with PYTHONPATH=<root>/src). Reads <results_dir>/manifest.json:
{instances: {<name>: {path}}, runs: [{instance, profile, strategy, seed, repeat, status, receipt}]}
where ``receipt`` is a JSON file relative to <results_dir> with status, executable and, as the
case may be, bundle, checkpoint and certificate.

A run is complete if and only if its saved receipt is
  * FEASIBLE, executable is True and verify_execution of the saved bundle says executable, or
  * DEADLOCK and the independent checker of its certificate kind accepts the saved certificate again,
    dispatched explicitly by ``certificate['kind']`` (amendment P13-T10): 'order_wait' ->
    verify_order_deadlock, 'dock_wait' -> verify_dock_deadlock, no 'kind' key (the custody certificate
    of classify_dispatch_wait) -> verify_custody_deadlock; any other kind is not complete.
The checker always runs again on what was saved (resolved from fms.validation.order_deadlock at call
time); the status in the manifest decides nothing.
UNKNOWN, TIMEOUT, INFEASIBLE, SAFE_STOP*, INVALID, a missing or unreadable receipt and any error
are not complete. Exit 0 if every run is complete (and there is at least one), 1 otherwise, 2 if the manifest cannot be read.
"""
import argparse
import json
import os
import sys


def run_verdict(instance, run, receipt):
    """(complete, reason) of one run from its saved receipt; ``run`` (the manifest row) never decides."""
    import fms.validation.order_deadlock as checkers
    from fms.validation.perturbations import verify_execution
    if not isinstance(receipt, dict):
        return False, 'receipt is not an object'
    status = receipt.get('status')
    if status == 'FEASIBLE':
        if receipt.get('executable') is not True:
            return False, 'FEASIBLE receipt not executable'
        bundle = receipt.get('bundle')
        if not isinstance(bundle, dict):
            return False, 'FEASIBLE receipt without bundle'
        report = verify_execution(instance, bundle)
        if report.get('executable') is True:
            return True, 'FEASIBLE: verify_execution accepts the saved bundle'
        return False, 'FEASIBLE: verify_execution rejects the saved bundle: ' + str(report.get('diagnostics'))[:200]
    if status == 'DEADLOCK':
        certificate = receipt.get('certificate')
        checkpoint = receipt.get('checkpoint')
        if not isinstance(certificate, dict) or not isinstance(checkpoint, dict):
            return False, 'DEADLOCK receipt without certificate or checkpoint'
        if 'kind' not in certificate:
            name = 'verify_custody_deadlock'
        else:
            kind = certificate['kind']
            name = {'order_wait': 'verify_order_deadlock', 'dock_wait': 'verify_dock_deadlock'}.get(kind) if isinstance(kind, str) else None
            if name is None:
                return False, f"DEADLOCK: unknown certificate kind {certificate['kind']!r}"[:200]
        result = getattr(checkers, name)(instance, certificate, checkpoint)
        if result.get('valid') is True:
            return True, f'DEADLOCK: {name} accepts the saved certificate'
        codes = sorted({d.get('code') for d in result.get('diagnostics', []) if isinstance(d, dict)}, key=str)
        return False, f'DEADLOCK: {name} rejects the saved certificate {codes}'
    return False, f'status {status} is not complete'


def evaluate(results_dir, root='.'):
    """Verdict of every run of <results_dir>/manifest.json (raises if the manifest is unreadable)."""
    from fms.domain.schemas import load_instance
    with open(os.path.join(results_dir, 'manifest.json')) as f:
        manifest = json.load(f)
    instances, runs = manifest['instances'], manifest['runs']
    if not isinstance(instances, dict) or not isinstance(runs, list):
        raise ValueError('manifest instances/runs malformed')
    loaded, out = {}, []
    for run in runs:
        row = dict(instance=run.get('instance'), profile=run.get('profile'), strategy=run.get('strategy'),
                   seed=run.get('seed'), repeat=run.get('repeat'), receipt=run.get('receipt'))
        try:
            name = run['instance']
            if name not in loaded:
                path = instances[name]['path']
                loaded[name] = load_instance(path if os.path.isabs(path) else os.path.join(root, path))
            if not isinstance(run.get('receipt'), str):
                raise ValueError('no receipt in the manifest')
            with open(os.path.join(results_dir, run['receipt'])) as f:
                receipt = json.load(f)
            complete, reason = run_verdict(loaded[name], run, receipt)
        except Exception as exc:  # missing/unreadable receipt or instance, checker error: not complete
            complete, reason = False, 'error: ' + repr(exc)[:200]
        out.append(dict(row, complete=complete is True, reason=reason))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('results_dir')
    parser.add_argument('--root', default='.')
    args = parser.parse_args(argv)
    try:
        rows = evaluate(args.results_dir, args.root)
    except Exception as exc:
        print('COMPLETENESS ERROR manifest unreadable:', repr(exc)[:300])
        return 2
    for r in rows:
        print(r['instance'], r['profile'], r['strategy'], r['seed'], r['repeat'],
              'PASS' if r['complete'] else 'FAIL', r['reason'])
    good = sum(r['complete'] for r in rows)
    ok = bool(rows) and good == len(rows)  # an empty manifest proves nothing
    print('COMPLETENESS', 'PASS' if ok else 'FAIL', f'{good}/{len(rows)}')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
