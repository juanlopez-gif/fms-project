"""Plot the validated incumbent histories of the frozen operations campaign."""

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator


def read(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    series = (
        ("candidate8/cell_parallel_180", "4 AMR · semilla 0 · 180 s"),
        ("candidate8/expanded_parallel_180", "8 AMR · semilla 0 · 180 s"),
        ("candidate8/expanded_seed31", "8 AMR · semilla 31 · 60 s"),
        ("warm_candidate8/expanded", "8 AMR · continuación · 120 s"),
    )
    matplotlib.rcParams.update({"font.size": 10, "svg.hashsalt": "fms-incumbents"})
    fig, axes = plt.subplots(2, 4, figsize=(15, 5.8), layout="constrained", sharex="col")
    fig.suptitle("Evolución de las mejores soluciones validadas", fontsize=17, weight="bold")
    sources = {}
    for column, (relative, title) in enumerate(series):
        case = args.artifacts / relative
        progress_path, result_path = case / "progress.json", case / "result.json"
        progress, result = read(progress_path), read(result_path)
        times = [point["elapsed_seconds"] for point in progress]
        pairs = [(point["objective"], point["movement"]) for point in progress]
        continuation = "pair" in result
        if continuation:
            end = result["planning_wall_seconds"]
            final_pair = tuple(result["pair"])
        else:
            end = result["case_replay_completed_seconds"]
            final_pair = (result["objective"], result["movement"])
        if not result["executable"] or not all(
            point["status"] == "SPATIOTEMPORAL_VALIDATED" for point in progress
        ):
            raise ValueError(f"The history contains an unvalidated plan in {relative}")
        if not (times == sorted(times) and pairs == sorted(pairs, reverse=True)
                and times[-1] <= end and pairs[-1] == final_pair):
            raise ValueError(f"Inconsistent incumbent history in {relative}")
        sources[relative] = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (progress_path, result_path)
        }
        axes[0, column].set_title(title)
        axes[1, column].set_xlabel("Segundos desde el inicio")
        color = "#a44721" if continuation else "#20598e"
        for row, label in enumerate(("Makespan (ticks)", "Movimiento (ticks)")):
            ax = axes[row, column]
            values = [pair[row] for pair in pairs]
            ax.axvspan(0, times[0], color="#d9dee4", alpha=0.65)
            ax.step(times + [end], values + [values[-1]], where="post", color=color)
            ax.scatter(times, values, color=color, s=12, zorder=3)
            annotation_offset = (-7, -8) if values[-1] == max(values) else (-7, 8)
            ax.annotate(str(values[-1]), (end, values[-1]), xytext=annotation_offset,
                        textcoords="offset points", ha="right", va="center", color=color)
            ax.set_xlim(0, end * 1.04)
            if len(set(values)) == 1:
                ax.set_ylim(values[0] - 1, values[0] + 1)
            ax.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
            ax.grid(axis="y", color="#d9dee4", linewidth=0.6)
            if column == 0:
                ax.set_ylabel(label)
    fig.savefig(args.out / "incumbentes.svg", metadata={"Date": None})
    fig.savefig(args.out / "incumbentes.png", dpi=155)
    (args.out / "provenance.json").write_text(json.dumps({"sources_sha256": sources}, indent=2) + "\n")


if __name__ == "__main__":
    main()
