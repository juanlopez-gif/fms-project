"""User-facing texts of the comparison verdict (P16-T04, D-09). The verdict logic lives in fms.layout.verdict."""

VERDICT_SENTENCES = {
    'PROVEN_BETTER': 'B beats even the theoretical limit of A',
    'BEST_KNOWN_BETTER': "B's best known plan is better; A might still admit an equal or better one",
    'BEST_KNOWN_EQUAL': 'No difference between the best known plans',
    'BEST_KNOWN_WORSE': "B's best known plan is worse; it is not proven that B cannot improve",
    'PROVEN_NOT_BETTER': "No plan of B can improve on A's known plan",
    'NOT_COMPARABLE': 'A and B cannot be compared',
}

DIFFERENCE = '%d ticks %s in last delivery'

MISSING_TEXT = {
    'A_NO_VALIDATED_PLAN': 'A has no independently validated plan',
    'B_NO_VALIDATED_PLAN': 'B has no independently validated plan',
    'A_NO_CERTIFIED_BOUND': 'A has no certified lower bound for its own instance and objective',
    'B_NO_CERTIFIED_BOUND': 'B has no certified lower bound for its own instance and objective',
    'A_BOUND_ABOVE_PLAN': "A's certified bound exceeds its validated plan (inconsistent data)",
    'B_BOUND_ABOVE_PLAN': "B's certified bound exceeds its validated plan (inconsistent data)",
    'ORDER_NOT_SAME': 'the order (jobs) is not known to be the same on both sides',
    'MODEL_NOT_SAME': 'the model (time, policies, transport, vehicles) is not known to be the same on both sides',
}

# Why a policy comparison (P17-T07a) is never PROVEN_*: appended to the verdict sentence.
NOT_PROVEN_TEXT = {
    'BOUND_DOES_NOT_COVER_POLICY': ('Not provable: the certified lower bounds cover plans of the instance validated '
                                    'by the plan validator, not executions under an operation policy, so this '
                                    'comparison cannot be PROVEN.'),
}

# Comparison report (P16-T05): every interface text of comparison.html.
REPORT_TITLE = 'Layout comparison'
REPORT_POLICY_TITLE = 'Policy comparison (same layout)'
REPORT_VERDICT_HEADING = 'Verdict'
REPORT_METRICS_HEADING = 'Metrics'
REPORT_BOUNDS_HEADING = 'Lower bounds'
REPORT_ANIMATIONS_HEADING = 'Animations'
REPORT_METRIC_HEADER = 'Metric'
REPORT_SIDE_LABEL = 'Layout %s'
REPORT_NOT_AVAILABLE = 'n/a'
REPORT_METRIC_LABELS = {
    'last_delivery_ticks': 'Last delivery (ticks)',
    'loaded_trips': 'Loaded trips',
    'empty_trips': 'Empty trips',
    'loaded_movement_ticks': 'Loaded movement (ticks)',
    'empty_movement_ticks': 'Empty movement (ticks)',
    'dock_waits_total': 'Dock waits (ticks)',
    'ub': 'Best known plan (UB, ticks)',
    'lb': 'Certified lower bound (LB, ticks)',
}
REPORT_BOUND_COLUMNS = ('Bound', 'Stage', 'Status', 'Certified', 'Lower bound (ticks)')
REPORT_CERTIFIED = 'certified'
REPORT_NOT_CERTIFIED = 'not certified'
REPORT_NO_BOUNDS = 'no bounds recorded'
REPORT_MISSING_HEADING = 'Missing for a firm comparison'
REPORT_REASONS_HEADING = 'No validated plan'
REPORT_ANIMATION_TITLE = 'Animation of layout %s'
REPORT_ANIMATION_MISSING = 'The animation of this plan is not available'
REPORT_PLAN_HASH = 'Plan hash'
REPORT_DIFFERENCE_LABEL = 'Difference'
# Policy comparison in the report (P17-T07a).
REPORT_POLICIES_HEADING = 'Operation policies'
REPORT_POLICY_SIDE = 'Pick policy: %s (version %s); vehicle policy: %s (version %s)'
REPORT_POLICY_EXECUTION = 'Nominal S1 execution: %s; independent execution check: %s'
REPORT_PLAN_SIDE_NO_POLICY = 'Plan from the solver (no operation policy)'
REPORT_POLICY_NO_ANIMATION = 'No animation for a side executed under an operation policy'
REPORT_NOT_PROVEN_HEADING = 'Why this comparison is not proven'

# Local editor server (P16-T06): page and error texts.
EDITOR_TITLE = 'FMS layout editor'
EDITOR_PAGE_NOTE = 'Local analysis tool: it reads one instance and launches batch computations.'
EDITOR_OUT_NOT_EMPTY = '--out must be a new or empty directory: %s'
EDITOR_FORBIDDEN = 'forbidden: missing or wrong session token, or foreign Host header'
EDITOR_NOT_FOUND = 'not found'
EDITOR_BAD_JSON = 'the request body must be a JSON document'
EDITOR_BAD_MOVE = 'a move is a JSON object {"kind": "machine"|"arm", "id": string, "x": number, "y": number}'
EDITOR_BAD_BUDGET = 'budget_seconds must be a finite number > 0'
EDITOR_JOB_RUNNING = 'a comparison is already running; wait for it or cancel it'

# Editor page (P16-T07): visible texts of the plan, the moves, the comparison job and the A/B panel.
EDITOR_PLAN_HEADING = 'Cell plan'
EDITOR_PLAN_HINT = ('Drag a machine (its buffers and dock follow it) or an arm and drop it; '
                    'the server decides whether the new position is admissible.')
EDITOR_LEGEND = ('Blue circles: machines; green: buffers; blue squares: docks; orange: arms with their reach; '
                 'yellow: source and sink; grey rings: parking slots.')
EDITOR_RESET = 'Reset to the original layout'
EDITOR_BUDGET_LABEL = 'Budget per layout (seconds)'
EDITOR_COMPARE = 'Compare'
EDITOR_CANCEL = 'Cancel comparison'
EDITOR_AB_HEADING = 'A/B comparison (A: original layout, B: edited layout)'
EDITOR_MOVE_ACCEPTED = 'Move accepted: %s now at (%s).'
EDITOR_MOVE_REJECTED = 'Move rejected: %s cannot go to (%s). Reasons:'
EDITOR_MOVE_ERROR = 'The move could not be sent:'
EDITOR_RESET_DONE = 'Layout reset to the original.'
EDITOR_JOB_STARTED = 'Comparison started.'
EDITOR_JOB_STATE = 'Comparison state: %s (exit code %s)'
EDITOR_JOB_ERROR = 'The comparison could not start:'
EDITOR_REPORT_TITLE = 'Comparison report'
EDITOR_JOB_NOT_DONE = 'the comparison has not finished successfully; no report'

# Policy comparison (P17-T07b): same layout, another operating policy as side B (and optionally A).
EDITOR_BAD_POLICY = 'policy_a and policy_b must be PICK:VEHICLE strings accepted by fms compare, and policy_a needs policy_b: %s'
EDITOR_POLICY_NEEDS_ORIGINAL = ('a policy comparison uses the original layout; the layout is edited, '
                                'reset it first')
EDITOR_POLICY_A_LABEL = 'Policy for A'
EDITOR_POLICY_B_LABEL = 'Policy for B'
EDITOR_POLICY_NONE_A = 'solver plan (no policy)'
EDITOR_POLICY_NONE_B = 'edited layout (no policy)'
EDITOR_POLICY_HELP = ('Choose a policy for B to compare operating policies on the original layout; '
                      'leave it empty to compare the original and the edited layout.')
