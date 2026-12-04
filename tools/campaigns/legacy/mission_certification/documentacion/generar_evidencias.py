"""Materializa las tablas y el inventario SHA-256 a partir de evidencia local."""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path


HERE = Path(__file__).resolve().parent
BASE = HERE.parent
RELEASE = BASE / 'mission_release_worktree'
QUALIFICATION = RELEASE / 'artifacts/qualification'
CORE = QUALIFICATION / 'release_core_v1'
DEMOS = QUALIFICATION / 'release_demos_v1'
LAYOUTS = QUALIFICATION / 'release_layouts_v1'
BOUNDS = BASE / 'bounds_worktree/artifacts/mission_bounds'
ANIMATION = BASE / 'worktree/artifacts'
RECEIPTS = BASE / 'receipts'
CONTROLS = {
    'interleaving': 'Intercalado', 'handoff': 'Relevo', 'wait': 'Espera',
    'bounded_buffer': 'Buffers unitarios', 'interleaving_detour': 'Desvío con intercalado',
}
DEMO_CASES = [(demo, start, profile) for demo in ('cell', 'expanded')
              for start in ('cold', 'warm') for profile in ('parallel', 'missions')]


def read(path):
    return json.loads(path.read_bytes())


def rel(path):
    return os.path.relpath(path, HERE)


def link(path, label):
    return f'[{label}]({rel(path)})' if path.is_file() else '—'


def number(value, places=0):
    return f'{value:,.{places}f}'.replace(',', '\u001f').replace('.', ',').replace('\u001f', '.') if value is not None else '—'


def table(rows, headers):
    rows = [headers, ['---'] * len(headers), *rows]
    return '\n'.join('| ' + ' | '.join(str(value) for value in row) + ' |' for row in rows) + '\n'


def portfolio_table(items):
    rows = []
    for label, folder, receipt in items:
        result_path = folder / 'result.json'
        if not result_path.is_file():
            receipt_status = read(receipt)['exit_code'] if receipt.is_file() else None
            status = 'TIMEOUT del supervisor' if receipt_status == 124 else 'Sin resultado publicado'
            rows.append([label, status, *(['—'] * 8), link(receipt, 'recibo')])
            continue
        result = read(result_path)
        resources = read(receipt)['solver_usage'] if receipt.is_file() else {}
        rows.append([
            label, result['status'] + (' · replay válido' if result['executable'] else ''),
            f"{number(result['objective'])}/{number(result['movement'])}",
            f"{number(result['requested_wall_seconds'])}/{result['maximum_iterations']}",
            number(result['planning_wall_seconds'], 2), number(result['planning_cpu_seconds'], 2),
            number(resources.get('measured_seconds'), 4), number(result['first_validated_seconds'], 2),
            number(result['peak_rss_kib']), result['stop_reason'] or '—',
            ' · '.join(link(path, label) for path, label in (
                (result_path, 'resultado'), (folder / 'bundle.json', 'plan y traza'), (receipt, 'recibo'),
            )),
        ])
    return table(rows, ['Caso', 'Estado', 'Cmax/mov.', 'Límite s/iter.', 'Pared s', 'CPU s', 'CP s',
                        'Primer validado s', 'Pico KiB', 'Parada', 'Evidencia'])


def activity_table(items):
    rows = []
    for label, path in items:
        if not path.is_file():
            continue
        metrics = read(path)
        motion = metrics['motion_ticks']
        loaded = sum(value for kind, value in motion.items() if kind.endswith(':loaded'))
        empty = sum(value for kind, value in motion.items() if kind.endswith(':empty'))
        wait = sum(row['end'] - row['start'] for row in metrics['wait_during_processing'])
        rows.append([label, number(loaded), number(empty), metrics['maximum_vehicles_moving'],
                     number(metrics['duration_multiple_vehicles']), number(wait), len(metrics['interleavings']),
                     len(metrics['handoffs']), link(path, 'métricas y testigos')])
    return table(rows, ['Caso', 'Mov. cargado', 'Mov. vacío', 'Máx. AMR', 'Ticks con ≥2 AMR',
                        'Espera durante proceso', 'Intercalados', 'Relevos', 'Evidencia'])


def bounds_table():
    rows = []
    for name, seed in [('Cell', 0), ('Expanded', 31)]:
        path = BOUNDS / f'ladder_{name.lower()}/checkpoint.json'
        data = read(path)
        resumed = path.parent.parent / f'resume_{name.lower()}/checkpoint.json'
        proved = ', '.join(str(step['ceiling_ticks']) for step in data['steps']
                           if step['solver']['status'] == 'INFEASIBLE')
        unknown = ', '.join(str(step['ceiling_ticks']) for step in data['steps']
                            if step['solver']['status'] == 'UNKNOWN')
        rows.append([f'{name} · semilla {seed}', f"{data['physical_makespan']}/{data['physical_movement']}",
                     data['best_lower_bound_ticks'], data['absolute_gap_ticks'], f"{number(100*data['relative_gap'], 2)} %",
                     proved, unknown, number(data['measured_solver_seconds'], 2), number(data['wall_seconds'], 2),
                     number(data['peak_rss_kib']), link(path, 'escalera') + ' · ' + link(resumed, 'reanudación')])
    return table(rows, ['Caso', 'Incumbente', 'Piso C1', 'Brecha ticks', 'Brecha relativa', 'Topes `INFEASIBLE`',
                        'Topes `UNKNOWN`', 'CP s', 'Pared s', 'Pico KiB', 'Prueba'])


def extended_bounds_table():
    rows = []
    for name in ('cell', 'expanded'):
        for stem in (f'extended_{name}', f'extended_next_{name}'):
            path = BOUNDS / stem / 'result.json'
            if not path.is_file():
                continue
            data = read(path)
            if not data.get('invoked'):
                continue
            gap = data['absolute_gap_ticks']
            rows.append([name.title(), data['ceiling_ticks'], data['status'], data['prior_lower_ticks'], data['lower_bound_ticks'],
                         gap, f"{number(100*gap/data['validated_upper_ticks'], 2)} %",
                         f"{data['workers']}/{data['seed']}", number(data['solver_seconds'], 3),
                         link(path, 'resultado') + ' · ' + link(RECEIPTS / f'c1_{stem}.json', 'recibo')])
    if not rows:
        return []
    return ['### Ampliación CP sobre los mismos protos',
            table(rows, ['Demo', 'Tope', 'Estado CP', 'Piso anterior', 'Piso resultante', 'Brecha ticks', 'Brecha relativa',
                         'Hilos/semilla', 'CP s', 'Evidencia'])]


def final_scope_table():
    rows = []
    directory = QUALIFICATION / 'release_evidence/scope'
    for demo, start, profile in DEMO_CASES:
        path = directory / f'{demo}_{start}_{profile}.json'
        if not path.is_file():
            continue
        data = read(path)['comparison']
        label = f"{demo.title()} · {'frío' if start == 'cold' else 'caliente'} · {profile}"
        rows.append([label, data['status'], 'Sí' if data.get('exact_mission_witness', {}).get('valid') else '—',
                     number(data.get('makespan_ticks')), number(data.get('lower_bound_ticks')), link(path, 'testigo')])
    if not rows:
        return []
    return ['### Testigos exactos de los bundles finales',
            'El comando de esta sección ejecuta un replay y acredita la admisión C1 con cero segundos CP. '
            'Sus pisos analíticos se informan por separado de las escaleras archivadas.',
            table(rows, ['Caso', 'Estado', 'Pertenencia C1', 'Cmax', 'Piso analítico', 'Evidencia'])]


def full_bounds_table():
    rows = []
    for name in ('cell', 'expanded'):
        path = BOUNDS / f'full_objective_{name}/result.json'
        if not path.is_file():
            continue
        data = read(path)
        if 'absolute_gap_ticks' not in data:
            continue
        gap = data['absolute_gap_ticks']
        rows.append([name.title(), f"{data['validated_upper_ticks']}/{data['physical_movement']}",
                     data['status'], number(data['relaxed_incumbent_ticks']), data['lower_bound_ticks'],
                     gap, f"{number(100*gap/data['validated_upper_ticks'], 2)} %", number(data['solver_seconds'], 3),
                     number(data['peak_rss_kib']), ' · '.join(link(file, label) for file, label in (
                         (path, 'resultado'), (path.parent / 'model.pb', 'modelo'),
                         (path.parent / 'response.pb', 'respuesta'), (RECEIPTS / f'c1_full_{name}.json', 'recibo')))])
    if not rows:
        return []
    return ['### Optimización completa de la relajación C1',
            'Los estados de esta sección corresponden al modelo relajado. La brecha compara su piso con el '
            'incumbente físico admitido por el testigo exacto.',
            table(rows, ['Demo', 'Incumbente físico', 'Estado CP', 'Incumbente relajado', 'Piso C1', 'Brecha ticks',
                         'Brecha relativa', 'CP s', 'Pico KiB', 'Evidencia'])]


def layout_table(directory, profiles):
    rows = []
    for profile in profiles:
        path = directory / profile / 'selected_layout.json'
        if not path.is_file():
            continue
        selected = read(path)
        evaluated = directory / profile / 'design_results.json'
        bounds = {row['candidate_id']: row for row in
                  selected['certificate'].get('uncertainty', {}).get('intervals', [])}
        alternatives = []
        for row in read(evaluated):
            pair = f"{number(row['objective'])}/{number(row['movement'])}"
            if row['operational_optimal']:
                alternatives.append(f"{row['candidate_id']} {pair} óptimo")
            else:
                interval = bounds.get(row['candidate_id'], {})
                alternatives.append(f"{row['candidate_id']} [{number(interval.get('lower'))}, "
                                    f"{number(interval.get('upper'))}] y {pair}")
        rows.append([profile, selected['selected_candidate_id'] or '—', selected['certificate']['kind'],
                     '<br>'.join(alternatives), link(evaluated, 'evaluaciones') + ' · ' + link(path, 'selección')])
    return table(rows, ['Evaluador', 'Seleccionado', 'Certificado', 'Candidatos e intervalos primarios', 'Evidencia']) if rows else None


def concurrency_table():
    rows = []
    directory = QUALIFICATION / 'release_evidence/activity'
    for demo, start, profile in DEMO_CASES:
        path = directory / f'{demo}_{start}_{profile}.json'
        if not path.is_file():
            continue
        data = read(path)
        label = f"{demo.title()} · {'frío' if start == 'cold' else 'caliente'} · {profile}"
        categories = data['category']
        overlaps = data['overlaps']
        figures = [f"{categories[k]['maximum']} / {number(categories[k]['ticks_with_at_least_two'])}"
                   for k in ('translating', 'loading', 'unloading', 'processing', 'handling', 'active_pieces')]
        translation_fraction = categories['translating']['fraction_with_at_least_two']
        rows.append([label, *figures, f'{number(100*translation_fraction, 2)} %',
                     number(overlaps['process_and_transport']['ticks']), number(overlaps['process_and_handling']['ticks']),
                     number(overlaps['two_in_each_category']['ticks']), link(path, 'acciones y ventanas')])
    if not rows:
        return []
    return [
        '## Simultaneidad de vehículos, máquinas y brazos',
        'Cada par `máximo / ticks` cuenta recursos o piezas distintos en intervalos de duración positiva. '
        'El porcentaje de transporte simultáneo usa `[0,Cmax)` como denominador. Carga y descarga figuran '
        'por separado. Las transferencias se deduplican para los conteos de piezas y de vehículos.'
        ' [Cálculo](../measure_concurrency.py)',
        table(rows, ['Caso', 'Traslación', 'Carga', 'Descarga', 'Proceso', 'Brazos', 'Piezas', '≥2 traslación',
                     'Proceso y traslación', 'Proceso y manipulación', 'Triple ≥2/2/2', 'Evidencia']),
    ]


def animation_tables():
    report = ANIMATION / 'animation_qualification_v4/browser/report.json'
    reason = {
        'cell': 'Retornos después de la última entrega', 'expanded': 'Retornos después de la última entrega',
        'failure': 'Último estado observado de la parada', 'joint_parking': 'Retorno real hasta 46 y ocupación posterior',
        'no_activity': 'El timeout termina en el estado inicial',
        'quarter_tick': 'Mantiene espera y liberación intermedias y convierte el tiempo simulado',
        'short_lot': 'Solo queda ocupación terminal tras la entrega',
    }
    rows = [[name, row['horizon'], number(row['makespan']), number(row['operational_end']), row['visual_end'],
             number(row['seconds_per_tick'], 2), row['status_at_end'].replace(' | ', ' · '), reason[name]]
            for name, row in read(report)['cases'].items()]
    matrix = table(rows, ['Control', 'H', 'Cmax', 'E', 'Fin visual', 's simulados/tick', 'Estado al final', 'Motivo'])

    directory = ANIMATION / 'animation_final_missions_v4'
    manifest = directory / 'manifest.json'
    examples = []
    for name, entry in read(manifest)['views'].items():
        window = entry['window']
        visuals = ' · '.join(link(directory / name / file, label)
                             for file, label in [('animation.html', 'HTML'), ('gantt.svg', 'Gantt')])
        examples.append([name, window['horizon'], window['makespan'], number(window['operational_end']),
                         window['visual_end'], visuals + ' · ' + link(Path(entry['bundle']), 'plan y traza')])
    return matrix + '\n' + table(examples, ['Vista ilustrativa', 'H', 'Cmax', 'E', 'Fin visual', 'Evidencia'])


def resources_table(state, captured):
    rows = []
    totals = {}
    for lane in ('certification', 'prototypes', 'bounds', 'demos', 'layouts', 'independent', 'animation'):
        path = BASE / 'ledgers' / f'{lane}.json'
        if not path.is_file():
            continue
        ledger = read(path)
        reserved = sum(lease['reserved_seconds'] for lease in ledger['leases'].values() if lease['status'] != 'settled')
        measured = ledger['measured_seconds']
        charged = measured + reserved + ledger['legacy_charge_seconds']
        rows.append([lane, number(measured, 3), number(reserved, 3), number(charged, 3), number(ledger['limit_seconds']),
                     ledger['denied_calls'], link(path, 'libro de solver')])
        totals[lane] = {'measured': measured, 'reserved': reserved, 'charged': charged, 'limit': ledger['limit_seconds']}
    elapsed = []
    for block in ('certification', 'animation'):
        quota = state[block]
        time_passed = int(captured.timestamp() - quota['started_at'])
        elapsed.append(f"{block} {quota['agent_calls']}/{quota['max_agent_calls']} llamadas, "
                       f"{number(time_passed)} s transcurridos desde apertura, límite {number(quota['max_wall_time'])} s")
    totals_table = table(rows, ['Cuenta', 'CP medido s', 'CP en reserva s', 'Cargo s', 'Límite s', 'Denegaciones', 'Evidencia'])
    return ' · '.join(elapsed) + '.\n\n' + totals_table, totals


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def manifest_files(integrated):
    folders = [RECEIPTS, BASE / 'ledgers', BASE / 'architecture', BASE / 'campaign_logs', QUALIFICATION,
               BOUNDS, BASE / 'bounds_worktree/artifacts/mission_graph_bound', ANIMATION / 'animation_qualification_v4',
               ANIMATION / 'animation_mission_views_v4_verified', ANIMATION / 'animation_final_missions_v4',
               ANIMATION / 'animation_inputs', ANIMATION / 'animation_a2', ANIMATION / 'animation_b2',
               BASE / 'mission_worktree/artifacts/bound_refinement',
               BASE / 'mission_next_worktree/artifacts/qualification/m3_scale/expanded_cold_missions']
    folders += sorted((RELEASE / 'artifacts').glob('missions_*'))
    files = set(BASE.glob('*.json')) | set(BASE.glob('*.sh')) | set(BASE.glob('*.py')) | set(BASE.glob('*.txt'))
    files.update([BASE / 'RESUME.md', HERE / 'RESULTADOS.md', HERE / 'INFORME.md', HERE / 'REPRODUCCION.md', Path(__file__),
                  RELEASE / 'pyproject.toml', RELEASE / 'requirements.lock', RELEASE / 'src/fms/cli.py',
                  RELEASE / 'src/fms/routing/mission_bounds.py', RELEASE / 'src/fms/routing/parallel_missions.py',
                  RELEASE / 'src/fms/routing/mission_patterns.py'])
    if integrated:
        files.discard(BASE / 'checkpoint.json')
        folders.append(RELEASE / 'artifacts/integration_cli')
        files.update([HERE / 'manifest_evidencias.json', HERE / 'INFORME_preintegracion.md',
                      HERE / 'RESULTADOS_preintegracion.md'])
    previous = BASE.parent / 'parallel_planner_upgrade'
    baseline = previous / 'baseline_verified.json'
    files.add(baseline)
    files.update(BASE.parent.parent / row['bundle'] for row in read(baseline)['archives'].values())
    for name in ('cell', 'expanded'):
        archived_bundle = read(BOUNDS / f'ladder_{name}/checkpoint.json')['bundle_path']
        files.add(Path(archived_bundle))
    for folder in folders:
        files.update(path for path in folder.rglob('*')
                     if path.is_file() and not any(part.startswith('.') or part == '__pycache__'
                                                  for part in path.relative_to(folder).parts)
                     and path.suffix not in {'.lock', '.pyc'})
    for path in sorted(files):
        if path.is_file():
            yield {'archivo': rel(path), 'bytes': path.stat().st_size, 'sha256': sha(path)}


def main():
    captured = datetime.now(timezone.utc)
    checkpoint = BASE / 'checkpoint_integracion_sellado.json'
    integrated = checkpoint.is_file()
    if not integrated:
        checkpoint = BASE / 'checkpoint.json'
    state = read(checkpoint)
    controls = [(label, CORE / name, RECEIPTS / f'release_core_v1_{name}.json') for name, label in CONTROLS.items()]
    demos = [(f"{demo.title()} · {'frío' if start == 'cold' else 'caliente'} · {profile}",
              DEMOS / f'{demo}_{start}_{profile}', RECEIPTS / f'release_demos_v1_{demo}_{start}_{profile}.json')
             for demo, start, profile in DEMO_CASES]
    reserved_run = RELEASE / 'artifacts/missions_b2_holdout'
    reserved_manifest = reserved_run / 'inputs/manifest.json'
    reserved = [(f"{case.replace('_', ' ').title()} · {profile}", reserved_run / f'{case}_{profile}',
                 RECEIPTS / f'{reserved_run.name}_{case}_{profile}.json')
                for case in sorted(read(reserved_manifest)['inputs']) for profile in ('parallel', 'missions')]
    activity_paths = [(label, folder / 'mission_metrics.json') for label, folder, _ in controls + demos + reserved]
    activity_paths.append(('Expanded · propuesta con relevo', DEMOS / 'expanded_cold_missions/mission_candidate_metrics.json'))
    for case in ('cell_347', 'expanded_683'):
        activity_paths.append((f"{case.replace('_', ' ').title()} · propuesta con relevo",
                               reserved_run / f'{case}_missions/mission_candidate_metrics.json'))
    budget, ledger_summaries = resources_table(state, captured)
    cell_layouts = QUALIFICATION / 'release_cell_layouts_v1'
    cell_layout_table = layout_table(cell_layouts, ('parallel', 'missions'))
    cell_layout_section = ['### Tres posiciones de M1 en Cell', cell_layout_table,
                           f"[Manifiesto de posiciones y configuración]({rel(cell_layouts / 'inputs/manifest.json')})"] \
        if cell_layout_table else []
    curves = [QUALIFICATION / f'release_evidence/{folder}/incumbentes_y_cotas.svg'
              for folder in ('curves_bounds', 'curves_final', 'curves')]
    curve = next((path for path in curves if path.is_file()), None)
    text = [
        '# Resultados y evidencias',
        'Se presentan ticks del modelo salvo unidades indicadas. CP se mide en el recibo del supervisor. '
        'El pico KiB es RSS del proceso instrumentado. Un resultado distinto de `OPTIMAL` en la cartera puede tener '
        'una prueba separada. [Informe y alcance](INFORME.md)',
        '## Controles pequeños', portfolio_table(controls),
        '## Comparación de demos', portfolio_table(demos),
        link(curve, 'Curvas de incumbentes y cotas') if curve else
        f"[Instrumento de curvas]({rel(BASE / 'plot_search_evidence.py')}) · [Historiales]({rel(DEMOS)})",
        '## Evaluación reservada',
        f"[Precompromiso materializado]({rel(reserved_manifest)}) · [Recibo de apertura]"
        f"({rel(RECEIPTS / f'{reserved_run.name}_prepare.json')}) · [Política](../architecture/heldout_policy.json) · "
        f"{link(BASE / 'heldout_comparison.json', 'Comparación estricta y cooperativa')}",
        portfolio_table(reserved),
        '## Actividad, esperas y cambios de AMR',
        'El movimiento suma traslaciones y giros según el estado de carga, con retornos físicos. La simultaneidad '
        'cubre `[0,Cmax)` y cuenta movimiento o giro. La espera suma solapes por pareja operación y AMR que hizo la '
        'descarga. Las métricas brutas conservan poses, procesos y ventanas. [Instrumento](../measure_missions.py)',
        activity_table(activity_paths),
        *concurrency_table(),
        '## Cotas compatibles con incumbentes',
        'Alcance `exact_ordered_mission_spatial_makespan`. El recálculo de la pertenencia exacta se exige antes de '
        'formar un gap. La reanudación conserva el piso demostrado. [Verificación A1](../mission_release_worktree/artifacts/missions_a1/REVIEW.md)',
        bounds_table(),
        *extended_bounds_table(),
        *full_bounds_table(),
        *final_scope_table(),
        '## Layouts', '### Cinco posiciones Tiny', layout_table(LAYOUTS, ('joint', 'parallel', 'missions')),
        'En los perfiles heurísticos, el valor «óptimo» se limita a los casos expresamente certificados. Cada intervalo '
        'primario reúne el piso y el makespan de su candidato. [Configuraciones finitas](../mission_release_worktree/artifacts/qualification/release_layouts_v1/inputs)',
        *cell_layout_section,
        '## Animación V4', animation_tables(),
        'Los HTML y Gantt de esta sección se exportaron con el candidato V4 aislado. El manifiesto identifica cada '
        'bundle y versión. La vista del intercalado conserva la espera `[42,92)` porque precede al retorno '
        '`[92,100)`. El registro de fallo muestra sus datos disponibles y su estado final. '
        '[Casos de Chromium](../worktree/artifacts/animation_qualification_v4/browser/report.json) · '
        '[Procedencia de las vistas](../worktree/artifacts/animation_final_missions_v4/manifest.json)',
        '## Recursos',
        'El total de certificación incluye sus carriles. Las cifras de los carriles desglosan ese total. El cargo '
        'conserva las reservas sin conciliar. El tiempo desde apertura incluye la espera posterior en una ventana vencida. '
        'La campaña histórica C8 queda fuera de estas cuentas. '
        '[Política y reserva independiente](../architecture/decision.md) · ' + link(checkpoint, 'Checkpoint'),
        budget,
    ]
    (HERE / 'RESULTADOS.md').write_text('\n\n'.join(text) + '\n', encoding='utf-8')
    manifest = {'schema_version': '1', 'capturado_utc': captured.isoformat(), 'checkpoint': rel(checkpoint),
                'checkpoint_sha256': sha(checkpoint),
                'snapshot_certificacion': state['certification']['candidate']['snapshot'],
                'snapshot_animacion': state['animation']['candidate']['snapshot'],
                'solver': ledger_summaries, 'manifiesto': list(manifest_files(integrated))}
    destination = HERE / ('manifest_final.json' if integrated else 'manifest_evidencias.json')
    destination.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
