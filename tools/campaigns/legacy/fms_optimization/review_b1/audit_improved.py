"""Apply the completed independent oracle to the later Cell pilot."""

import json
from pathlib import Path

from fms.orchestration.snapshot import snapshot

from audit_plans import review
from export_cases import EXPECTED_SNAPSHOT, PHASE, REVIEW


assert snapshot(Path.cwd()) == EXPECTED_SNAPSHOT
result = review(PHASE/'evidence/operational_v4_cell_warm/bundle.json', (150,343))
(REVIEW/'independent_cell_v4.json').write_text(json.dumps(
    dict(snapshot=EXPECTED_SNAPSHOT, **result),indent=2)+'\n')
print(json.dumps({k:result[k] for k in ('makespan','movement','loaded','empty','operational_end')}))
