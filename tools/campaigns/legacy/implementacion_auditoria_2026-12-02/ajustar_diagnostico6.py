"""Keep the original failure witness when geometry or action links already invalidate the plan."""
from pathlib import Path

p=Path(__file__).resolve().parent/'candidate/src/fms/validation/spatial.py'
s=p.read_text()
old="""    if plan is not None or trace is not None:
        try:
            _links(instance,raw,groups,_raw(plan),_raw(trace),fail,check_terminal)
        except (KeyError,TypeError,ValueError,StopIteration) as exc:
            fail('LINK_FORMAT',f'malformed plan/trace link: {exc}')
    elif check_terminal:
        _check_path_kinematics(instance, groups, {}, fail, check_terminal)
    return result()"""
new="""    actions = {}
    linked = plan is not None or trace is not None
    if linked:
        try:
            actions = _links(instance,raw,groups,_raw(plan),_raw(trace),fail)
        except (KeyError,TypeError,ValueError,StopIteration) as exc:
            fail('LINK_FORMAT',f'malformed plan/trace link: {exc}')
    if not diagnostics and (linked or check_terminal):
        _check_path_kinematics(instance, groups, actions, fail, check_terminal)
    return result()"""
if old not in s or '    _check_path_kinematics(instance, groups, by_id, fail, check_terminal)' not in s:
    raise ValueError('working source changed since regression')
s=s.replace(old,new).replace('def _links(instance,raw,groups,plan,trace,fail,check_terminal):','def _links(instance,raw,groups,plan,trace,fail):')
s=s.replace('    _check_path_kinematics(instance, groups, by_id, fail, check_terminal)\n','')
p.write_text(s.rstrip()+'\n    return by_id\n')
