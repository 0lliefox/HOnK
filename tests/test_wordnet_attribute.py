"""WordNet's attribute links are not hasProperty.

WordNet's attribute pointer links a noun naming an attribute to the adjectives that are its values, both ways
(temperature <-> hot, cold; weight <-> heavy, light). Mapped to hasProperty, it read "temperature hasProperty hot" and
"temperature hasProperty cold", and the reverse "heavy hasProperty weight": false statements. v1.6.0 has no relation
for an attribute's value (v2.0.0 added attributeValue), so they are relatedTo: true, if less specific.
"""
import json
import os

EDGES = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, 'supporting_files', 'mappings',
                     'wn_edge_mappings.json')


def test_an_attribute_link_is_relatedto_not_hasproperty():
    with open(EDGES) as f:
        mappings = json.load(f)
    assert mappings['attribute'] == {'rel': 'relatedTo', 'relNegated': False}
