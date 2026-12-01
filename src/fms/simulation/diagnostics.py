"""Conservative blocker classification: a timeout is never a deadlock proof."""
def classify_block(pending, *, future_events=(), budget_exhausted=False, wait_for=None, alternatives_exhausted=False):
    graph=wait_for or {}
    status='BUDGET_EXHAUSTED' if budget_exhausted else 'TEMPORARY_BLOCK' if future_events else 'STALLED_ENGINE'
    def cycle(node,path):
        if node in path:return path[path.index(node):]+[node]
        for other in graph.get(node,[]):
            found=cycle(other,path+[node])
            if found:return found
        return []
    witness=next((c for n in graph if (c:=cycle(n,[]))),[])
    if status=='STALLED_ENGINE' and witness and alternatives_exhausted:status='DEADLOCK'
    return dict(status=status,pending=pending,wait_for=graph,cycle=witness,future_events=list(future_events),alternatives_exhausted=alternatives_exhausted)
