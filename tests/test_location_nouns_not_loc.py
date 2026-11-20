"""A location noun is not the named-entity type LOC.

ontology_classes.json declared LocationNoun "sameAs" LOC, and the export applied it as a one-way copy of the type, so
every WordNet noun.location word was typed LOC, the OntoNotes type for named places that are neither GPE nor facility:
5,264 nodes, among them common nouns (city, here, arena) and cities, countries and states (Kigali LOC beside GeoNames'
Kigali). And the class walk read the key itself as a class: honk:sameAs, a subclass of LocationNoun. LocationNoun is a
class of words and implies no named-entity type.
"""
import json
import os
import sys
from types import SimpleNamespace

from pyoxigraph import DefaultGraph, NamedNode, Quad, Store

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))

from graph.graph_funcs_oxi import OXI_OWL_CLASS, OXI_RDF_TYPE, OxiGraphManager, OxiNamespace  # noqa: E402

BASE = "https://ofox.co.uk/honk#"
CLASSES = os.path.join(HERE, os.pardir, 'supporting_files', 'mappings', 'ontology_classes.json')


def _manager():
    m = OxiGraphManager.__new__(OxiGraphManager)      # skip __init__: no config, no database
    m.g, m.ns = Store(), OxiNamespace(BASE)
    m.equivalent_classes = {}                         # v1.6.0's copy table (no longer used)
    m.id_to_uri, m.rejected_classes, m.node_supersense = {}, [], {}
    m.builder = SimpleNamespace(run_id=0, benchmarking=SimpleNamespace(add_row=lambda *a, **k: None),
                                memory_benchmarking=SimpleNamespace(add_row=lambda *a, **k: None))
    with open(CLASSES) as f:
        m.ontology_classes = json.load(f)
    m.create_classes(m.g)
    return m


def _types(m, uri):
    return {q.object.value[len(BASE):] for q in m.g.quads_for_pattern(uri, OXI_RDF_TYPE, None)}


def test_a_location_noun_is_typed_location_noun_only():
    m = _manager()
    m.add_concept_to_graph('city', 'LocationNoun', sense='noun.location')
    assert _types(m, m.get_safe_uri('city', 'noun.location')) == {'LocationNoun'}


def test_no_class_is_made_of_the_files_keys():
    m = _manager()
    assert not list(m.g.quads_for_pattern(NamedNode(BASE + 'sameAs'), OXI_RDF_TYPE, OXI_OWL_CLASS))
