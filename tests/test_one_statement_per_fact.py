"""One statement per fact and source, in both graph writers (B1).

A node's IRI is its term and sense, so two of a source's concepts can be one node: ConceptNet's /c/en/chair and
/c/en/chair/n each state "chair RelatedTo seat" (weights 1 and 6.779), and up to v1.6.0 each was a statement of its
own (7,589 facts twice in the first v1.6.1 release build, all ConceptNet's). A source's fact is one statement, at the
larger weight, whichever comes first; two sources' statements of one fact stay apart (they corroborate).
"""
import os
import sys
from collections import Counter
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))

from pyoxigraph import Store  # noqa: E402
from rdflib import Graph, Namespace  # noqa: E402

from graph.graph_funcs_oxi import OxiGraphManager, OxiNamespace  # noqa: E402
from graph.graph_funcs_rdf import RDFGraphManager  # noqa: E402

BASE = "https://ofox.co.uk/honk#"
# concept ids: 1 and 2 are ConceptNet's chair and chair/n (one node), 3 is seat; (source, start, weight)
ROWS = [("ConceptNet", 1, 1.0), ("ConceptNet", 2, 6.779), ("Wiktionary", 1, 2.0)]


def _setup(m):
    noop = SimpleNamespace(add_row=lambda *a, **k: None)
    m.builder = SimpleNamespace(run_id=0, benchmarking=noop, memory_benchmarking=noop)
    m.mode, m.should_cluster, m.normalise_pos = 'db', False, True
    m.annotation_property_list, m.prop_id, m.declared_base_properties = {}, {}, set()
    m.stated, m.merged_statements = {}, Counter()
    m.full_mappings = {'relatedto': {'rel': 'relatedTo', 'relNegated': False, 'swap': False}}
    chair, seat = m.get_safe_uri('chair'), m.get_safe_uri('seat')
    m.id_to_uri = {1: chair, 2: chair, 3: seat}
    return chair, seat


def _statements_oxi(rows):
    m = OxiGraphManager.__new__(OxiGraphManager)
    m.g, m.ns, m.cross_pos_hints = Store(), OxiNamespace(BASE), []
    chair, seat = _setup(m)
    for source, start, weight in rows:
        m.add_relation_to_graph(start, 3, 'RelatedTo', weight, source=source)
    weight_of = {inst.value: dict(k)['weight'] for k, inst in m.annotation_property_list.items()}
    return sorted(weight_of[q.predicate.value] for q in m.g.quads_for_pattern(chair, None, seat))


def _statements_rdf(rows):
    m = RDFGraphManager.__new__(RDFGraphManager)
    m.g, m.ns, m.cross_pos_hints = Graph(), Namespace(BASE), []
    chair, seat = _setup(m)
    for source, start, weight in rows:
        m.add_relation_to_graph(start, 3, 'RelatedTo', weight, source=source)
    weight_of = {inst: float(str(dict(k)['weight'])) for k, inst in m.annotation_property_list.items()}
    return sorted(weight_of[p] for p in m.g.predicates(chair, seat))


def test_a_source_states_a_fact_once_at_its_larger_weight():
    for statements in (_statements_oxi, _statements_rdf):
        assert statements(ROWS) == [2.0, 6.779], statements.__name__
        assert statements(list(reversed(ROWS))) == [2.0, 6.779], statements.__name__
        assert statements([("ConceptNet", 2, 6.779), ("ConceptNet", 1, 1.0)]) == [6.779], statements.__name__
