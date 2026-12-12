"""ARM SEPARATION (D-05, INV-013): independent check of the arm-separation rule of an instance.

For every pair of arms in ``instance.arms`` (dock arms R_source/R_sink included), the rule requires
``math.dist(a.position, b.position) >= a.reach + b.reach + spatial_config.tolerance``. There is no
extra epsilon: the exact limit ``d == a.reach + b.reach`` violates the rule.

Instances that violated the rule when it was introduced are listed in
``arm_separation_pre_rule.json`` and identified by ``content_hash`` (never by path). The mark is
informative only: such an instance is still rejected.
"""
from importlib import resources
import itertools
import json
import math

REGISTRY_NAME = 'arm_separation_pre_rule.json'


def check_arm_separation(instance):
    """Return the list of violating arm pairs (empty when the instance complies)."""
    tolerance = instance.spatial_config.tolerance
    violations = []
    for a, b in itertools.combinations(instance.arms, 2):
        distance = math.dist(a.position, b.position)
        minimum = a.reach + b.reach + tolerance
        if distance < minimum:
            violations.append({
                'code': 'ARM_SEPARATION', 'arm_a': a.id, 'arm_b': b.id,
                'distance': distance, 'minimum': minimum,
                'message': f'ARM_SEPARATION: {a.id}-{b.id} distance {distance!r} < minimum {minimum!r}',
            })
    return violations


def pre_rule_registry():
    """Entries of the registry of instances that violated the rule when D-05 introduced it."""
    data = json.loads(resources.files('fms.validation').joinpath(REGISTRY_NAME).read_text(encoding='utf-8'))
    return data['entries'] if isinstance(data, dict) else data


def is_pre_rule(instance):
    """True when the instance content (by content_hash) is registered as previous to the rule."""
    digest = instance.content_hash()
    return any(entry['content_hash'] == digest for entry in pre_rule_registry())
