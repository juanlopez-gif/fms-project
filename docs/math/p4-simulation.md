# P4 transition invariants and evidence mapping

For every job j, sum(location indicators)=1. Physical buffer membership differs
from reserved capacity: sum(reservations b)<=K_b, even while the arm carries a
piece. Machine ownership is [s(L),e(U)); PROCESS does not reacquire a different
owner. Vehicle mission ownership is [s(C),e(D)); cargo is physical only after C
and before D. All movement preserves the current directed origin.

At timestamp t, complete ending intervals, close zero-duration moves, then begin
new intervals atomically. A failed batch has no committed partial acquisitions.
No transition changes requested timestamps. Conservative calendars apply to the
whole machine ownership, including periods without process actions.

Requirement → implementation → evidence:

- PHASE-031/033, ACCEPT-028/065: simulation/engine.py, replay.py; test_simulation
  deterministic replay, direct engine mutations, ordered-zero-move tests.
- MATH-030/062/075/077/081: state.py and Engine.start/complete/advance;
  conservation snapshots, buffer reservation fixture, atomic batch and machine
  blocking tests.
- MATH-118, ACCEPT-085: visualization/metrics.py and gantt.py; hand-calculated
  p3_single figures and delayed-U occupation/blocking integral.
- MATH-138: diagnostics.py and policies.py; temporary wait, explicit budget,
  stalled incompatible carrier, graph classification with alternatives guard.
- ACCEPT-099/108: runtime import guard from /tmp, clean installation and
  supervised regression receipts in artifacts/p4.

Future geometric replay and perturbations remain P5/P9 requirements.
