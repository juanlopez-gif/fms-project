"""Plot measured incumbent and lower-bound progress on their respective clocks."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from math import floor
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt


def read(path):
    return json.loads(path.read_text())


def bound_series(path, parent=None):
    data = read(path)
    if parent:
        time, lower = parent
        if not data.get("resumed_from") or data["resumed_from"]["inherited_lower_bound_ticks"] != lower[-1]:
            raise ValueError("the supplied continuation does not inherit the previous proof")
        time, lower = list(time), list(lower)
    else:
        time, lower = [0.0], [data["analytic_lower_bound_ticks"]]
    if data["baseline"]:
        old = data["baseline"]["result"]
        time.append(time[-1] + old["baseline"]["solver"]["runtime_seconds"])
        lower.append(old["lower_bound_ticks"])
    for step in data["steps"]:
        if step["status"] == "finished":
            time.append(time[-1] + step["solver"]["runtime_seconds"])
            lower.append(step["proved_floor_ticks"])
    assert lower[-1] == data["best_lower_bound_ticks"]
    return time, lower


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--curve", nargs=3, action="append", metavar=("CASO", "ETIQUETA", "CARPETA"), required=True)
    parser.add_argument("--ladder", nargs=3, action="append", metavar=("CASO", "CHECKPOINT", "CONTINUACIÓN"), required=True)
    parser.add_argument("--extra", nargs=2, action="append", default=[], metavar=("CASO", "SONDEO"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    curves = defaultdict(list)
    keys = {}
    for case, label, directory in args.curve:
        folder = Path(directory)
        progress, outcome = folder / "progress.json", folder / "result.json"
        result = read(outcome)
        if result["executable"]:
            curves[case].append((label, read(progress), result))
        keys.update({str(source): sha256(source.read_bytes()).hexdigest() for source in (progress, outcome)})
    bounds = {}
    exact_scope = {}
    for case, original, continuation in args.ladder:
        archive = Path(original)
        times, floors = bound_series(archive)
        keys[str(archive)] = sha256(archive.read_bytes()).hexdigest()
        if continuation != "-":
            resumed = Path(continuation)
            times, floors = bound_series(resumed, parent=(times, floors))
            keys[str(resumed)] = sha256(resumed.read_bytes()).hexdigest()
        ladder = read(archive)
        bounds[case] = (times, floors, ladder["physical_makespan"])
        exact_scope[case] = (ladder["scope"], ladder["instance_hash"])
    for case, path in args.extra:
        source = Path(path)
        probe = read(source)
        times, floors, incumbent = bounds[case]
        assert exact_scope[case] == (probe["scope"], probe["instance_hash"])
        assert incumbent == probe["validated_upper_ticks"] and probe["invoked"]
        previous_time = times[-1]
        for elapsed, raw_bound in probe.get("lower_bound_observations", []):
            bound = floor(raw_bound)
            time = previous_time + min(elapsed, probe["solver_seconds"])
            if floors[-1] < bound <= probe["lower_bound_ticks"] and time >= times[-1]:
                times.append(time)
                floors.append(bound)
        times.append(previous_time + probe["solver_seconds"])
        floors.append(max(floors[-1], probe["lower_bound_ticks"]))
        keys[str(source)] = sha256(source.read_bytes()).hexdigest()
    if curves.keys() != bounds.keys():
        raise ValueError("provide search curves and a bound ladder for each plotted instance")
    plt.rcParams.update({"font.size": 10, "svg.fonttype": "none", "axes.spines.top": False, "axes.spines.right": False,
                         "axes.labelcolor": "#243246", "text.color": "#172b42"})
    figure, axes = plt.subplots(len(curves), 2, figsize=(11, 3.3 * len(curves)), squeeze=False, layout="constrained")
    colors = ("#135b80", "#ac4f28", "#336943", "#7756a0", "#71643a")
    for left_right, (case, runs) in zip(axes, curves.items(), strict=True):
        left, right = left_right
        for index, (label, progress, result) in enumerate(runs):
            if not progress:
                continue
            times = [row["elapsed_seconds"] for row in progress]
            costs = [row["objective"] for row in progress]
            assert costs[-1] == result["objective"]
            color = colors[index % len(colors)]
            left.step([*times, result["planning_wall_seconds"]], [*costs, costs[-1]], where="post", label=label, color=color)
            left.scatter(times, costs, color=color, s=13)
        left.set(title=f"{case} · Planes validados", xlabel="Tiempo de búsqueda (s de pared)", ylabel="Makespan (ticks)", xlim=(0, None))
        left.legend(frameon=False, fontsize=8)
        seconds, lower, incumbent = bounds[case]
        right.step(seconds, lower, where="post", color="#336943", label="Cota exacta ordenada")
        right.scatter(seconds, lower, color="#336943", s=13)
        right.axhline(incumbent, color="#135b80", linestyle="--", linewidth=1, label=f"Incumbente de comparación · {incumbent}")
        right.set(title=f"{case} · Cotas inferiores", xlabel="Tiempo acumulado de solver (s)", ylabel="Makespan (ticks)", xlim=(0, None))
        right.legend(frameon=False, fontsize=8)
        for axis in left_right:
            axis.grid(axis="y", alpha=0.18)
    args.out.mkdir(parents=True, exist_ok=False)
    for extension in ("svg", "png"):
        figure.savefig(args.out / f"incumbentes_y_cotas.{extension}", dpi=180)
    plt.close(figure)
    (args.out / "inputs.json").write_text(json.dumps(keys, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
