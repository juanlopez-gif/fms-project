"""Draw the measured layout and first loading appointment."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='campaign output containing bundles and measurements')
    args = parser.parse_args()
    measurements = json.loads((args.output / 'measurements.json').read_text())
    bundle = json.loads((args.output / 'one/spatial_bundle.json').read_text())
    instance = bundle['instance']

    plt.rcParams.update({'font.size': 11, 'svg.fonttype': 'none'})
    fig, (map_ax, timeline_ax) = plt.subplots(2, figsize=(10.5, 7.2), layout='constrained',
                                               height_ratios=[2.5, 1.0])
    routes = {}
    for segment in bundle['trajectories']['segments']:
        if segment['type'] == 'MOVE':
            a, b = map(tuple, (segment['start_position'], segment['end_position']))
            routes[a, b] = True
    for a, b in routes:
        map_ax.plot([a[0], b[0]], [a[1], b[1]], color='#377d9a', linewidth=2, zorder=1)
    for group, marker, color in [('machines', 's', '#253e53'), ('arms', 'o', '#bb6e31'),
                                  ('docks', 'D', '#27696d'), ('parking_slots', 'P', '#72528b')]:
        x, y = zip(*(row['position'] for row in instance[group]), strict=True)
        map_ax.scatter(x, y, marker=marker, color=color, s=68, zorder=2)
    for item in instance['machines'] + instance['parking_slots']:
        map_ax.annotate(item['id'], item['position'], xytext=(0, 10), textcoords='offset points', ha='center')
    docks = {dock['id']: dock['position'] for dock in instance['docks']}
    labels_at = [('Origen', instance['layout']['source'], (0, -17)),
                 ('Destino', instance['layout']['sink'], (0, -17))]
    labels_at.extend((f"Muelle {m['id']}", docks[m['dock']], (0, -22)) for m in instance['machines'])
    for label, where, offset in labels_at:
        map_ax.annotate(label, where, xytext=offset, textcoords='offset points', ha='center')
    labels = [('Rutas cargadas observadas', None, '#377d9a'), ('Máquina', 's', '#253e53'),
              ('Brazo', 'o', '#bb6e31'), ('Muelle', 'D', '#27696d'), ('Parking', 'P', '#72528b')]
    map_ax.legend(handles=[Line2D([0], [0], color=color, marker=marker, label=label,
                                  linestyle='none' if marker else '-') for label, marker, color in labels],
                  loc='upper center', ncols=5, frameon=False, fontsize=9)
    map_ax.set(title='Mapa de capacidad de transporte · 1 Alvik', aspect='equal', xlabel='x (m)', ylabel='y (m)',
               xlim=(0, instance['layout']['width']), ylim=(0, instance['layout']['height']))
    map_ax.grid(alpha=0.16)

    first = {key: measurements['cases'][key]['first_loading'] for key in ('one', 'reactive')}
    release = first['one']['release']
    timeline_ax.axvline(release, color='#253e53', linestyle='--', linewidth=1, label=f'Pieza lista en t={release}')
    bands = [('one', 'Por misiones', 1), ('reactive', 'Reactivo', 0)]
    for key, _, y in bands:
        row = first[key]
        departed, arrived = row['departure'], row['arrival']
        x0, x1 = row['loading']
        timeline_ax.barh(y, arrived - departed, left=departed, height=0.34, color='#377d9a',
                         label='Trayecto desde parking' if y else None)
        timeline_ax.barh(y, x1 - x0, left=x0, height=0.34, color='#bb6e31', label='Carga' if y else None)
    end = max(row['loading'][1] for row in first.values()) + 1
    timeline_ax.set(yticks=[y for _, _, y in bands], yticklabels=[label for _, label, _ in bands],
                    xlabel='Tiempo simulado (ticks)', title='Primera carga del lote', xlim=(0, end),
                    xticks=range(0, end + 1, max(1, end // 17)))
    timeline_ax.legend(loc='upper left', ncols=3, frameon=False, fontsize=9)
    timeline_ax.set_ylim(-0.5, 1.65)
    timeline_ax.grid(axis='x', alpha=0.16)
    for suffix in ('png', 'svg'):
        fig.savefig(args.output / f'mapa_y_arranque.{suffix}', dpi=170)
    plt.close(fig)


if __name__ == '__main__':
    main()
