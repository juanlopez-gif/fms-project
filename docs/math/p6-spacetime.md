# P6 joint reference, reservation method and evidence

For each vehicle v, expand the declared free-space graph into finite states S_v.
A nodal state is (node,yaw); each translation/turn of duration d introduces d−1
private transit states. Translation duration is ceil(distance/(speed Δ)), and
turn duration is ceil(|wrapped angle| turn_seconds/(π/2 Δ)). WAIT exists only at
allowed nodes. A transition a has source, target and a linear disk-center sweep.

For t=0,…,H, integer p_vt identifies the state. For t<H, integer a_vt identifies
one transition and `(p_vt,a_vt,p_v,t+1)` belongs to the explicit transition table.
Initial pose is fixed; unavailable and never-assigned vehicles remain there.
At H, all states are nodal. Terminal parking is imposed for used vehicles with
that policy; otherwise their final unloaded pose persists through H.

Handling constraints are unchanged: selected machine alternatives share D/L/P/U/C;
Q=[s(L),e(U)) reserves the machine including blocking; IN=[s(D),e(L)) and
OUT=[s(U),e(C)) reserve finite buffers; selected home-return arms are nonoverlapping.
The shared core's obstacle filter is explicit only in the spatial profile.

For each mission k, Σ_v z_kv=1 with load-class compatibility. Its cargo interval
[s(C_k),e(D_k)) participates in vehicle NoOverlap. Circuit q determines a single
mission chain, with real successor load after predecessor unload. The logical
last-to-depot arc is sequencing only. Each selected origin/destination mode and
carrier forces every service tick's state to a stationary nodal dock pose, with
required yaw. MOVE covers [e(C),s(D)) and its entire route including onboard WAIT.
All remaining actual travel is empty and exported; no temporal matrix is needed.

For every pair of transitions a,b on distinct vehicles, let r be summed radii and
margins. With relative initial center p and relative displacement d, evaluate
u=clip(−p·d/(d·d),0,1), using u=0 for d=0. If ||p+ud||≤r+tolerance, forbid
(a_vt,a_wt)=(a,b). This covers whole unit intervals and their boundaries, including
crossings, swaps, multi-tick interior transit, turns, service and parked blockers.
Geometry checking independently re-evaluates exported continuous segments.

Primary objective is min Cmax=max e(D_sink). Then fix the retained primary
incumbent and minimize Σ_v,t 1[a_vt is translation or turn]. Its units are ticks;
WAIT and SERVICE contribute zero. Metadata records both passes and the explicit
finite graph/orientations, idle policy, variable/constraint counts and budgets.
Build/routing timeouts are UNKNOWN, not physical infeasibility. Even INFEASIBLE
is relative to graph, orientation states, horizon and model policies.

The independent oracle in validation/spacetime_enumeration constructs its own
transit expansion and enumerates production/service/path choices for the bounded
one-job/one-operation subset. It never imports the CP builder. Exhausted state,
transition or wall budgets set exhaustive=false. Tests compare joint optima:
base12/4, release15, calendar17, differential13/5 and stationary blocker14/6;
short horizon and impossible terminal return are proved infeasible for this graph.
These comparisons are bounded reference evidence, not proofs for every input.

The decomposition uses the same real geometry and a reservation table to reject
continuous conflicts during A* search (position,yaw,tick). Schedule→route→repair
iterations retain their evidence. Serial fallback reschedules production as well
as motion; every candidate must pass the independent checks before export as a
feasible result. Resource counts do not change. The optional finite wall time and
iteration cap limit search; no completeness or globally optimal bound is claimed.

Implementation: routing/{spacetime_model,reservations,decomposed,spatial_export},
domain/spatial_solution. Independent checking: validation/{handling,fleet,
spacetime,spatial}, simulation/{engine,replay,spacetime_replay}. Development tests:
tests/unit/test_spacetime_model.py, test_spacetime_enumeration.py,
test_reservation_decomposition.py and integration tests. Required demos are
instances/demo/cell.yaml (4 AMRs,3 machines,6 jobs) and expanded.yaml
(8 AMRs,6 machines,12 jobs with3 operations). Neither cardinality is a code limit.

Spatial time conversion uses every decimal-represented coordinate, speed and tick
unit before rounding. For q=(dx²+dy²)/(speed Δ)², the integer n=floor(sqrt(q)) is
found by integer square root of floor(q); return n+1 precisely when n²<q.
All comparisons are rational and exact, with no floating square root, rounded
intermediate quotient or epsilon. Thus distance .07 at speed1 and Δ=.01 takes7
ticks, while a genuinely larger represented distance takes8. Speed
28.57142857142857 over distance2 and Δ=.01 also takes8 because its complete
input ratio exceeds7; converting the rounded intermediate .07 would lose that
information. Home service/process/release conversion retains exact decimal ceil.

Turn conversion likewise evaluates the complete rational ratio of the represented
shortest angle, represented π/2, seconds per quarter-turn and Δ. Dock and
parking service use the declared angular tolerance, including exact zero.
The constructor and exported trajectories preserve the represented input
headings at each endpoint. A differential translation may follow an edge
within the model's 1e-10 rad directional tolerance. Edges of length at most
1e-10 remain outside the graph domain. Lattice coordinates and cardinalities are
computed from the decimal resolution. A dock or parking slot that matches a
lattice coordinate uses that same node. Distinct endpoints retain their declared
positions, and the generator omits connectors at or below the minimum length.
The explicit graph readers enforce the same minimum. A complete transition whose duration
exceeds H cannot start and finish in this model and produces no transit states. Shared unit helpers serve CP and both routers.
The independent enumerator uses a separate rational binary search over squared
distance and an independent rational turn quotient; it does not call these
helpers or the CP constructor. Crosschecks include exact integer boundaries,
just-above boundaries, diagonal motion, turns and both routing algorithms.

Before enumeration, the oracle revalidates the instance schema and independently
checks fixed bodies against borders, other bodies and rectangular obstacles,
obstacle intersections, mobile profiles and terminal-parking containment. Invalid
fixed geometry yields MODEL_INVALID with exhaustive=false. Invalid or unsupported
graph data also never obtains an exhaustive certificate. Operational arm reach
and obstacle-clear workspace remain mode eligibility constraints, so a valid
layout without a compatible action can instead be proved INFEASIBLE. Every tick,
including service, availability and idle immobilization, must use a transition
present in the graph. Used vehicles without terminal parking retain their last
unload pose through H; an earlier unload may be followed by genuine repositioning
when another mission is subsequently assigned to that vehicle.
