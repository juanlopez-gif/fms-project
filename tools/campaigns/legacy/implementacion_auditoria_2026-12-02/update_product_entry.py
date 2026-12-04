from pathlib import Path
p=Path(__file__).parent/'candidate/src/fms/orchestration/product_tasks.py'
s=p.read_text()
s=s.replace("        for item in self.policy.writes:\n            scoped_file(area,item)","""        writable = {scoped_file(area, item) for item in self.policy.writes}
        for check in self.policy.checks:
            for arg in check.argv:
                if (area/arg).resolve() in writable:
                    raise ValueError('configured check is inside the product write scope')""")
s=s.replace("test_env = {**provider_environment(),","test_env = {**provider_environment(solver_paths=context.get('solver_budget_paths')),")
s=s.replace("        if 'FMS_SOLVER_LEDGERS' in os.environ:\n            test_env['FMS_SOLVER_LEDGERS']=os.environ['FMS_SOLVER_LEDGERS']\n","")
s+='''
def main():
    """Invoke a prepared task with a local operator policy and a stable invocation key."""
    import argparse
    from fms.orchestration.supervisor import Supervisor
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--policy', type=Path, required=True)
    parser.add_argument('--role', choices=sorted(ProductBackend.roles), required=True)
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--invocation-key', required=True)
    parser.add_argument('--seconds', type=float, default=300)
    args=parser.parse_args()
    root=args.root.resolve()
    policy=ProductPolicy.model_validate_json(args.policy.read_bytes())
    area=scoped_file(root,policy.work_area)
    supervisor=Supervisor(root)
    context=dict(invocation_key=args.invocation_key,source_snapshot=snapshot(area),
                 prompt=args.request.read_text(),timeout=args.seconds)
    result=supervisor.invoke(ProductBackend(policy),args.role,policy.task_id,context)
    print(json.dumps({k:result[k] for k in ('invocation_id','session_id','role','verdict','snapshot')}))
    return 0 if result['verdict'] in {'pass','executed'} else 4


if __name__=='__main__':
    raise SystemExit(main())
'''
p.write_text(s)
