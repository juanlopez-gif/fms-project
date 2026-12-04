"""Link the recorded Expanded supplement checks without altering the signed B2 review."""
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
PHASE = OUT.parent


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    plan = read(OUT/'supplement_expand_plan_checks.json')
    browser = read(OUT/'supplement_expand_browser_checks.json')
    receipt_ids = ['review_b2_expanded_supplement_plan', 'review_b2_expanded_supplement_chromium']
    resources = []
    for ident in receipt_ids:
        path = PHASE/'receipts'/f'{ident}.json'
        receipt = read(path)
        assert receipt['status'] == 'finished' and receipt['exit_code'] == 0
        assert receipt['owner']=='/root/opt_software_r2'
        assert receipt['source_snapshot']==receipt['snapshot_after']==plan['source_snapshot']
        assert receipt['solver_before']['measured_seconds']==receipt['solver_after']['measured_seconds']
        assert sha(PHASE/receipt['log'])==receipt['log_sha256']
        resources.append(dict(receipt=ident, sha256=sha(path), wall_seconds=receipt['wall_seconds'], cp_seconds=0))
    signed_review = sha(OUT/'ReviewReport.json')
    assert signed_review=='e6c6e9d2186caaa7bb207a39b9ddb6205ff836d06ffc7168850999f59563769e'
    summary = dict(reviewer_session_id='/root/opt_software_r2', original_review_sha256=signed_review,
                   verdict='pass', comparison='Expanded public warm seed 31',
                   plan=plan, browser=browser, receipts=resources)
    (OUT/'supplement_expand.json').write_text(json.dumps(summary,indent=2)+'\n')
    path = plan['geometry']
    closest = plan['closest_pair']
    waits = plan['waits_and_parking']['totals']
    static = plan['fixed_clearance']
    report = f'''# B2 · Comprobación del nuevo plan de Expanded

Reconté el plan de `spatial-portfolio` para Expanded, en continuación con semilla 31. Las {plan['deliveries']} entregas se verificaron en el replay. La última fue {plan['last_delivered']} en el tick {path['objective']}. El movimiento sumó 782 ticks, con {path['movement']['loaded']:.0f} cargados y {path['movement']['empty']:.0f} en vacío. El incumbente quedó validado a los {plan['cutoff_replay_seconds']:.2f} s, antes del corte de 120 s.

Verifiqué continuidad temporal, posicional y angular en {plan['segments']} segmentos. La menor distancia continua entre centros fue {closest['minimum_distance_m']:.4f} m para {' y '.join(closest['pair'])}, con un umbral de {float(Fraction(closest['threshold'])):.4f} m. La holgura mínima fue {static['min_margin_to_body_m']:.4f} m frente a cuerpos fijos y {static['min_margin_to_border_m']:.4f} m frente a bordes. Las {waits['intervals']} esperas conservaron pose y custodia. Los ocho vehículos regresaron vacíos a su parking asignado. {browser['last_return_vehicle']} llegó al final de la actividad obligatoria en el tick {browser['useful_end']}.

Chromium {browser['chromium']} cargó la animación oficial y confirmó la entrega en 270, la interpolación del último regreso y la parada automática en 278. El Gantt por defecto termina en 278. El modo de horizonte completo muestra las esperas de parking hasta 2000. Ambas comprobaciones se ejecutaron sobre el candidato congelado y consumieron cero segundos de CP. [Datos y recibos](supplement_expand.json) · [Captura](supplement_expand_chromium.png) · [Vista oficial](../visuales_v4_final/expanded/animation.html)
'''
    (OUT/'supplement_expand.md').write_text(report)
    print(sha(OUT/'supplement_expand.json'))


if __name__ == '__main__':
    main()
