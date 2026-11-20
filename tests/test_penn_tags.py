"""Penn tags are given by Penn's definitions, in both graph writers.

Up to v1.6.0 a tag went only to nodes typed with its exact class (about 20,590 adjectives typed only with a finer
class had no JJ), could only require properties, which only inflected forms carry (dog had no NN, walk no VB, walks
was VB), and some tags named the wrong class: TO went to every preposition (4,368 nodes: when, of), POS to the
possessive determiners, CD to 2 nodes and DT to the numbers.
"""
import json
import os
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))

from pyoxigraph import DefaultGraph, Literal as OxiLiteral, Quad, Store  # noqa: E402
from rdflib import Graph, Literal as RDFLiteral, RDF  # noqa: E402

from graph.graph_funcs_oxi import OXI_RDF_TYPE, OXI_XSD_BOOLEAN, OxiGraphManager, OxiNamespace  # noqa: E402
from graph.graph_funcs_rdf import RDFGraphManager  # noqa: E402

BASE = "https://ofox.co.uk/honk#"
MAPPINGS = os.path.join(HERE, os.pardir, 'supporting_files', 'mappings')

# (label, class, inflection properties) -> the Penn tags it must have
WORDS = [
    ("dog", "Noun", (), {"NN"}),
    ("mice", "Noun", ("plural",), {"NNS"}),
    ("Paris", "ProperNoun", (), {"NNP"}),
    ("walk", "Verb", (), {"VB", "VBP"}),
    ("walks", "Verb", ("present", "third-person"), {"VBZ"}),
    ("walked", "Verb", ("past", "past participle"), {"VBD", "VBN"}),
    ("walking", "Verb", ("present participle",), {"VBG"}),
    ("must", "ModalVerb", (), {"MD"}),
    ("bigger", "Adjective", ("comparative",), {"JJR"}),
    ("happy", "UncomparableAdjective", (), {"JJ"}),
    ("to", "Preposition", (), {"TO", "IN"}),
    ("of", "Preposition", (), {"IN"}),
    ("seven", "Number", (), {"CD"}),
    ("the", "Determiner", (), {"DT"}),
    ("my", "PossessiveDeterminer", (), {"PRP$"}),
]


def _builder():
    noop = SimpleNamespace(add_row=lambda *a, **k: None)
    return SimpleNamespace(run_id=0, benchmarking=noop, memory_benchmarking=noop)


def _setup(m):
    m.id_to_uri, m.rejected_classes, m.node_supersense = {}, [], {}
    m.builder = _builder()
    with open(os.path.join(MAPPINGS, 'ontology_classes.json')) as f:
        m.ontology_classes = json.load(f)
    with open(os.path.join(MAPPINGS, 'pos_tag_mappings.json')) as f:
        m.pos_tag_mappings = json.load(f)
    if not hasattr(m, 'equivalent_classes'):
        m.equivalent_classes = {}
    m.create_classes(m.g)
    for label, cls, _, _ in WORDS:
        m.add_concept_to_graph(label, cls)


def _tags_oxi():
    m = OxiGraphManager.__new__(OxiGraphManager)
    m.g, m.ns = Store(), OxiNamespace(BASE)
    _setup(m)
    for label, _, props, _ in WORDS:
        for p in props:
            m.g.add(Quad(m.get_safe_uri(label), m.get_safe_uri(p), OxiLiteral('true', datatype=OXI_XSD_BOOLEAN),
                         DefaultGraph()))
    m.add_pos_tag_classes(m.g)
    tags = {m.get_safe_uri(tag).value: tag for tag in m.pos_tag_mappings}        # a tag's IRI is percent-encoded
    return {label: {tags[q.object.value] for q in m.g.quads_for_pattern(m.get_safe_uri(label), OXI_RDF_TYPE, None)
                    if q.object.value in tags} for label, _, _, _ in WORDS}


def _tags_rdf():
    from rdflib import Namespace
    m = RDFGraphManager.__new__(RDFGraphManager)
    m.g, m.ns = Graph(), Namespace(BASE)
    _setup(m)
    for label, _, props, _ in WORDS:
        for p in props:
            m.g.add((m.get_safe_uri(label), m.get_safe_uri(p), RDFLiteral(True)))
    m.add_pos_tag_classes(m.g)
    tags = {str(m.get_safe_uri(tag)): tag for tag in m.pos_tag_mappings}         # a tag's IRI is percent-encoded
    return {label: {tags[str(o)] for o in m.g.objects(m.get_safe_uri(label), RDF.type) if str(o) in tags}
            for label, _, _, _ in WORDS}


def test_each_word_has_penns_tags_oxigraph():
    assert _tags_oxi() == {label: tags for label, _, _, tags in WORDS}


def test_each_word_has_penns_tags_rdflib():
    assert _tags_rdf() == {label: tags for label, _, _, tags in WORDS}
