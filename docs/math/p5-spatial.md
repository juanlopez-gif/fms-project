# P5 geometry equations and evidence

For a vehicle disk R=radius+margin, accept a swept segment a→b only when its
minimum distance from every solid exceeds R+solid_radius+epsilon, or R+epsilon
for rectangular obstacles, and every endpoint is strictly inside the eroded
layout. Because the rectangle is convex, endpoint border checks cover its full
straight sweep. Segment-to-rectangle distance uses segment/edge crossing plus
minimum endpoint-to-edge distances. Epsilon=max(1e-8, configured tolerance).
Generator and checker implement separate routines; neither geometric checker nor
event engine imports the route generator as its collision oracle.

A movement lasts ceil(||b-a||/(speed*Delta)) ticks. An in-place turn through the
shortest signed angle alpha lasts ceil(|alpha|*turn_seconds/((pi/2)*Delta)).
Dijkstra labels (node,incoming heading) with this turn+move cost. Direct exact
endpoint edges avoid hidden endpoint rounding; optional local lattice routes
capture detours. An exact route is shortest only within these discrete states,
not the continuous cell. The generator ignores other vehicles; P5 detects their
conflicts and cannot claim P6 coordination.

Continuous pair checks use relative displacement r and velocity u in tick units.
Over overlap [lo,hi], minimizing ||r+u*t|| occurs at
clamp(-dot(r,u)/dot(u,u), 0, hi-lo), including all closed boundary instants.
Zero relative velocity uses t=0. The check rejects a minimum distance at or below
the sum of inflated radii plus epsilon, catching between-tick collisions without
sampling. Stationary and terminal occupancy are segments in the same check.

Requirements PHASE-037/039 and MATH-104/108/110/112/114 map to
routing/{geometry,graph,pathfinding}.py, simulation/spatial_replay.py and the
independent validation/spatial.py. Unit tests cover exact endpoints, corner cuts,
body obstacles, yaw/time units, cache invalidation, and a narrow offset opening
found only after refinement. Adversarial checker tests supply analytic collision
witnesses; integration tests check both profiles and offline export contracts.
Tests prove the stated simulated disk model, not full robot or arm kinematics.

P6 numerical hardening preserves the mathematical ceil in spatial timing:
translation ticks now use exact squared rational comparisons from all decimal
coordinate/speed/unit inputs, and turn ticks use the full represented-angle ratio.
This avoids both accidental extra ticks from binary division and lost extra ticks
from rounding an intermediate travel time. See domain/units.py and the independent
binary-search calculation in validation/spacetime_enumeration.py; no epsilon is
subtracted before ceil. Disk geometry and continuous collision tolerances are
unchanged by this numerical conversion.
