"""Self-contained comparison report (P16-T05): a pure function from comparison.json to one HTML page.

The verdict and the metric table are static HTML written here in Python (D-09 section 3: nothing is computed
or rewritten in JavaScript). The animation of each validated side is embedded as an ``iframe srcdoc`` so the
page opens without a server and carries no external resource and no relative path.
"""
from html import escape

from fms.editor import strings

CELL_METRICS = ('last_delivery_ticks', 'loaded_trips', 'empty_trips', 'loaded_movement_ticks',
                'empty_movement_ticks', 'dock_waits_total', 'ub', 'lb')
LABELS = ('A', 'B')

STYLE = ('body{font-family:sans-serif;margin:1.5em;color:#222}table{border-collapse:collapse}'
         'th,td{border:1px solid #bbb;padding:.3em .7em;text-align:right}th:first-child,td:first-child{text-align:left}'
         '.verdict{border:2px solid #444;padding:.6em 1em;margin:1em 0}.verdict strong{font-size:1.2em}'
         'iframe{width:100%;height:36em;border:1px solid #bbb}section{margin:1.5em 0}')


def _text(value):
    return escape(str(value), quote=True)


def _number(value):
    if type(value) is float and value.is_integer():
        value = int(value)
    return _text(value)


def _cell_value(side, verdict_doc, label, metric):
    if metric in ('ub', 'lb'):
        return verdict_doc.get('%s_%s' % (metric, label.lower()))
    if metric == 'dock_waits_total':
        waits = side.get('dock_waits')
        return None if waits is None else sum(waits.values())
    return side.get(metric)


def _shown(value):
    return _text(strings.REPORT_NOT_AVAILABLE) if value is None else _number(value)


def _verdict_block(verdict_doc):
    parts = ['<div class="verdict" data-verdict="%s"><strong>%s</strong>' % (_text(verdict_doc['verdict']),
                                                                              _text(verdict_doc['sentence']))]
    missing = verdict_doc.get('missing') or []
    if missing:
        items = ''.join('<li>%s</li>' % _text(strings.MISSING_TEXT.get(code, code)) for code in missing)
        parts.append('<p>%s</p><ul>%s</ul>' % (_text(strings.REPORT_MISSING_HEADING), items))
    why = verdict_doc.get('why_not_proven') or []
    if why:
        items = ''.join('<li data-why="%s">%s</li>' % (_text(code), _text(strings.NOT_PROVEN_TEXT.get(code, code)))
                        for code in why)
        parts.append('<p>%s</p><ul>%s</ul>' % (_text(strings.REPORT_NOT_PROVEN_HEADING), items))
    parts.append('</div>')
    return ''.join(parts)


def _metrics_table(sides, verdict_doc):
    head = '<tr><th>%s</th>%s</tr>' % (_text(strings.REPORT_METRIC_HEADER), ''.join(
        '<th>%s</th>' % _text(strings.REPORT_SIDE_LABEL % label) for label in LABELS))
    rows = []
    for metric in CELL_METRICS:
        cells = ''.join('<td data-side="%s" data-metric="%s">%s</td>' % (
            label, metric, _shown(_cell_value(sides[label], verdict_doc, label, metric))) for label in LABELS)
        rows.append('<tr><td>%s</td>%s</tr>' % (_text(strings.REPORT_METRIC_LABELS[metric]), cells))
    return '<table>%s%s</table>' % (head, ''.join(rows))


def _bounds_table(label, side):
    title = '<h3>%s</h3>' % _text(strings.REPORT_SIDE_LABEL % label)
    bounds = side.get('bounds') or []
    if not bounds:
        return '%s<p>%s</p>' % (title, _text(strings.REPORT_NO_BOUNDS))
    head = '<tr>%s</tr>' % ''.join('<th>%s</th>' % _text(column) for column in strings.REPORT_BOUND_COLUMNS)
    rows = ''.join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
        _text(bound.get('name')), _text(bound.get('stage')), _text(bound.get('status')),
        _text(strings.REPORT_CERTIFIED if bound.get('certified') is True else strings.REPORT_NOT_CERTIFIED),
        _shown(bound.get('lower_bound_ticks'))) for bound in bounds)
    return '%s<table>%s%s</table>' % (title, head, rows)


def _policy_block(label, side):
    title = '<h3>%s</h3>' % _text(strings.REPORT_SIDE_LABEL % label)
    if side.get('source') != 'policy':
        return '%s<p>%s</p>' % (title, _text(strings.REPORT_PLAN_SIDE_NO_POLICY))
    policy = side.get('policy') or {}
    pick, vehicle = policy.get('pick') or {}, policy.get('vehicle') or {}
    execution = side.get('execution') or {}
    return '%s<p data-policy="%s">%s</p><p>%s</p>' % (
        title, label, _text(strings.REPORT_POLICY_SIDE % (pick.get('name'), pick.get('version'), vehicle.get('name'),
                                                          vehicle.get('version'))),
        _text(strings.REPORT_POLICY_EXECUTION % (execution.get('status'), execution.get('validation_status'))))


def _animation_block(label, side, animation):
    parts = ['<div data-animation="%s"><h3>%s</h3>' % (label, _text(strings.REPORT_ANIMATION_TITLE % label))]
    plan = side.get('plan')
    if side.get('source') == 'policy':
        parts.append('<p>%s</p>' % _text(strings.REPORT_POLICY_NO_ANIMATION))
        if not side.get('validated'):
            items = ''.join('<li>%s</li>' % _text(reason) for reason in side.get('reasons') or [])
            parts.append('<p>%s</p><ul>%s</ul>' % (_text(strings.REPORT_REASONS_HEADING), items))
    elif side.get('validated') and plan:
        parts.append('<p>%s: <code>%s</code></p>' % (_text(strings.REPORT_PLAN_HASH), _text(plan['plan_hash'])))
        if animation:
            parts.append('<iframe title="%s" srcdoc="%s"></iframe>' % (
                _text(strings.REPORT_ANIMATION_TITLE % label), escape(animation, quote=True)))
        else:
            parts.append('<p>%s</p>' % _text(strings.REPORT_ANIMATION_MISSING))
    else:
        items = ''.join('<li>%s</li>' % _text(reason) for reason in side.get('reasons') or [])
        parts.append('<p>%s</p><ul>%s</ul>' % (_text(strings.REPORT_REASONS_HEADING), items))
    parts.append('</div>')
    return ''.join(parts)


def render_report(document, animations):
    """HTML text of the comparison report; ``animations`` maps 'A'/'B' to the animation page text or None."""
    sides, verdict_doc = document['sides'], document['verdict']
    is_policy = any(sides[label].get('source') == 'policy' for label in LABELS)
    title = _text(strings.REPORT_POLICY_TITLE if is_policy else strings.REPORT_TITLE)
    body = [
        '<h1>%s</h1>' % title,
        '<section><h2>%s</h2>%s</section>' % (_text(strings.REPORT_VERDICT_HEADING), _verdict_block(verdict_doc)),
        '<section><h2>%s</h2>%s</section>' % (_text(strings.REPORT_METRICS_HEADING),
                                              _metrics_table(sides, verdict_doc)),
        '<section><h2>%s</h2>%s</section>' % (_text(strings.REPORT_BOUNDS_HEADING),
                                              ''.join(_bounds_table(label, sides[label]) for label in LABELS)),
        '<section><h2>%s</h2>%s</section>' % (_text(strings.REPORT_ANIMATIONS_HEADING), ''.join(
            _animation_block(label, sides[label], (animations or {}).get(label)) for label in LABELS)),
    ]
    if is_policy:
        body.insert(2, '<section><h2>%s</h2>%s</section>' % (_text(strings.REPORT_POLICIES_HEADING), ''.join(
            _policy_block(label, sides[label]) for label in LABELS)))
    return ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head>'
            '<body>%s</body></html>\n' % (title, STYLE, ''.join(body)))
