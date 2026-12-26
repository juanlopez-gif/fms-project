"""Pure rendering of comparison.html from synthetic comparison.json documents (P16-T05)."""
import html as htmllib
import re

import pytest

from fms.editor import strings
from fms.editor.report import render_report
from fms.layout.verdict import verdict

SCOPE = dict(instance_hash='h', objective='last_delivery_ticks')


def side(ub, lb=None, plan_hash='hash'):
    bounds = [] if lb is None else [dict(name='machine_window_travel', stage='s', lower_bound_ticks=lb,
                                         certified=True, status='BOUND', scope=SCOPE)]
    return dict(validated=True, status='VALIDATED', reasons=[], instance_hash='h', order_hash='o', model_hash='m',
                bounds=bounds,
                plan=dict(path='x/plan.json', plan_hash=plan_hash, validation_status='SPATIOTEMPORAL_VALIDATED'),
                last_delivery_ticks=ub, loaded_trips=3, empty_trips=2, loaded_movement_ticks=10,
                empty_movement_ticks=4, dock_waits=dict(D0=1, D1=2))


def empty():
    return dict(validated=False, status='NO_VALIDATED_PLAN', reasons=['move REJECTED: <bad> & "q"'], plan=None,
                instance_hash=None, bounds=[], last_delivery_ticks=None, loaded_trips=None, empty_trips=None,
                loaded_movement_ticks=None, empty_movement_ticks=None, dock_waits=None)


def doc(a, b):
    document = dict(schema_version='2', sides=dict(A=a, B=b))
    document['verdict'] = verdict(document)
    return document


def render(document, animations=None):
    return render_report(document, animations if animations is not None else
                         {k: '<svg xmlns="http://www.w3.org/2000/svg"></svg>' for k in 'AB'})


CASES = [(side(100, 50, 'ha'), side(40, 40, 'hb')), (side(100, 50), side(90, 40)), (side(100, 50), side(100, 40)),
         (side(100, 50), side(110, 40)), (side(100, 50), side(120, 105)), (side(100, 50), empty())]


@pytest.mark.parametrize('a,b', CASES)
def test_verdict_and_sentence_rendered(a, b):
    document = doc(a, b)
    page = render(document)
    assert page.count('data-verdict="%s"' % document['verdict']['verdict']) == 1
    assert htmllib.escape(document['verdict']['sentence'], quote=True) in page


def test_all_six_verdicts_covered():
    assert {doc(a, b)['verdict']['verdict'] for a, b in CASES} == set(strings.VERDICT_SENTENCES)


def test_not_comparable_lists_reasons_and_missing_without_numbers():
    document = doc(side(100, 50), empty())
    page = render(document)
    assert document['verdict']['verdict'] == 'NOT_COMPARABLE'
    assert strings.MISSING_TEXT['B_NO_VALIDATED_PLAN'] in page
    assert 'move REJECTED: &lt;bad&gt; &amp; &quot;q&quot;' in page
    assert '<iframe' in page and page.count('<iframe') == 1
    cell = re.search(r'data-side="B" data-metric="last_delivery_ticks">([^<]*)<', page)
    assert cell.group(1) == strings.REPORT_NOT_AVAILABLE


def test_values_and_dock_waits_sum():
    page = render(doc(side(100, 50), side(90, 40)))
    assert 'data-side="A" data-metric="dock_waits_total">3<' in page
    assert 'data-side="B" data-metric="ub">90<' in page
    assert 'data-side="A" data-metric="lb">50<' in page


def test_no_external_resources_or_scripts():
    page = render(doc(side(100, 50), side(90, 40)))
    assert not re.search(r'https?://(?!www\.w3\.org/)', page)
    assert '<script' not in page and '<link' not in page


def test_animation_in_own_container_and_escaped():
    animations = dict(A='<p title="a">hash-a & more</p>', B='<p>hash-b</p>')
    page = render(doc(side(100, 50, 'hash-a'), side(90, 40, 'hash-b')), animations)
    a, b = page.index('data-animation="A"'), page.index('data-animation="B"')
    assert a < b and 'srcdoc="&lt;p title=&quot;a&quot;&gt;hash-a &amp; more' in page[a:b]
    assert 'hash-b' not in page[a:b] and 'hash-a' not in page[b:]


def test_escape_of_sentence_and_reasons():
    document = doc(side(100, 50), empty())
    document['verdict']['sentence'] = 'x < y & "z"'
    page = render(document)
    assert 'x &lt; y &amp; &quot;z&quot;' in page and 'x < y' not in page


def test_missing_animation_message():
    page = render(doc(side(100, 50), side(90, 40)), dict(A=None, B=None))
    assert page.count(strings.REPORT_ANIMATION_MISSING) == 2 and '<iframe' not in page
