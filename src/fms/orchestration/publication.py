"""Exclusive ownership of one simulation or spatial solve output directory."""
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4
import os

from fms.orchestration.state import atomic_json


@dataclass(frozen=True)
class RunOutput:
    path: Path

    def checkpoint(self, value):
        atomic_json(self.path / 'checkpoint.json', value, compact=True)


def claim_output(path):
    path = Path(path)
    path.mkdir(exist_ok=True, parents=True)
    message = f'output directory must be new or empty; choose a fresh --out: {path}'
    if any(path.iterdir()):
        raise ValueError(message)
    try:
        with (path / '.fms-run').open('x') as marker:
            marker.write(str(uuid4()) + '\n')
            marker.flush()
            os.fsync(marker.fileno())
    except FileExistsError as exc:
        raise ValueError(message) from exc
    return RunOutput(path)


def publish_spatial(instance, plan, bundle, output, *, replay_report=False):
    """Write the verified bundle and its projections to the claimed run."""
    from fms.visualization.metrics import bundle_metrics
    from fms.visualization.spatial import export_spatial

    out = output.path
    for key, filename in (('trace', 'trace.json'), ('trajectories', 'trajectories.json'),
                          ('report', 'spatial_report.json')):
        atomic_json(out / filename, bundle[key])
    if replay_report:
        atomic_json(out / 'replay_report.json', bundle['report'])
    atomic_json(out / 'metrics.json', bundle_metrics(bundle))
    atomic_json(out / 'spatial_bundle.json', {'instance': instance.model_dump(), 'plan': plan, **bundle})
    return export_spatial(instance, bundle['trajectories'], bundle['trace'], bundle['report'], out)
