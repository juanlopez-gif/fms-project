"""Plot bounds and incumbents using separate solver and planning clocks."""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


PHASE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text())


def plot(demo, progress_file, output):
    history = read(progress_file)
    c1 = read(PHASE/'evidence'/f'baseline_c1_{demo}'/'result.json')
    c3_dir = PHASE/'bounds_worktree/artifacts/certified_floor'
    c3 = read(c3_dir/('run_cell_loaded_c3_full' if demo == 'cell' else 'run_expanded_c3_121')/'result.json')
    floor = c3['accepted_lower_bound_ticks']
    time = [row['elapsed_seconds'] for row in history]
    values = [row['objective'] for row in history]
    fig, axes = plt.subplots(1, 2, figsize=(9.0, 4.3), sharey=True)
    axes[0].step(time, values, where='post', color='#24724c', label='Incumbente validado')
    axes[0].scatter(time, values, s=21, color='#24724c')
    axes[0].axhline(floor, linestyle=':', color='#4a576e', label='Cota final del alcance exacto')
    axes[0].set_xlabel('Pared del planificador (s)')
    axes[0].set_ylabel('Makespan (ticks)')
    bounds = sorted(c1['history']+[[c1['solver_seconds'], c1['relaxation_optimum']]])
    axes[1].step([pair[0] for pair in bounds], [pair[1] for pair in bounds], where='post',
                 color='#26627c', label='C1, ejecución CP')
    axes[1].axhline(floor, linestyle=':', color='#4a576e', label=f'Cota final {floor}')
    axes[1].axhline(values[-1], linestyle='--', color='#24724c', label='Incumbente final')
    axes[1].set_xlabel('Reloj del experimento C1 (s)')
    for axis in axes:
        axis.legend(loc='best', fontsize='small')
        axis.grid(axis='y', alpha=.27)
    fig.suptitle(f'{demo.capitalize()} · búsqueda y certificación')
    fig.tight_layout()
    fig.savefig(output)
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('demo', choices=('cell', 'expanded'))
    parser.add_argument('progress', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    plot(args.demo, args.progress, args.output)
