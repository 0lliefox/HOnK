"""WordNet's named places have the named-entity type its own hierarchy gives; its common nouns have none.

WordNet's instances (synsets with an instance_hypernym) are named things; a named place is GPE, FAC or LOC by the
synsets above it (wn_place_types.json, Oliver's anchors of 16 Nov 2026). Up to v1.6.0 every noun.location word was LOC
instead (LocationNoun sameAs LOC), the common noun "city" included, and Kigali was LOC beside GeoNames' Kigali GPE.
tests/fixtures/wordnet_places.nt: real triples of WordNet.nt, Kigali (instance of national capital, under city,
municipality, administrative division) and the Aar (instance of river, under stream, body of water).
"""
import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))

from knowledge_bases.wordnet_loader import WordNetLoader  # noqa: E402

MAPPINGS = os.path.join(HERE, '..', 'supporting_files', 'mappings')


class _NoCache:
    def load(self, name):
        return None

    def save(self, name, data):
        pass


class _GraphManager:
    normalise_pos = False
    full_mappings = {}
    pos_tag_mappings = {}


def test_a_named_place_has_its_wordnet_type_and_a_common_noun_none():
    concepts = set()
    loader = WordNetLoader.__new__(WordNetLoader)
    loader.config = {'local_files': {'wordnet': os.path.join(HERE, 'fixtures', 'wordnet_places.nt'),
                                     'wordnet_place_types_file': os.path.join(MAPPINGS, 'wn_place_types.json')}}
    loader.graph_type, loader.verbose, loader.mode = 'oxigraph', False, None
    loader.pickle_manager, loader.graph_manager = _NoCache(), _GraphManager()
    with open(os.path.join(MAPPINGS, 'wn_edge_mappings.json')) as m:
        loader.mappings = {k.lower(): v for k, v in json.load(m).items()}
    with open(os.path.join(MAPPINGS, 'wn_place_types.json')) as f:
        loader.place_anchors = {k: list(v) for k, v in json.load(f).items() if not k.startswith('__')}

    def concept(term, pos, cursor=None, sense=None):
        concepts.add((term, pos, sense))
        return term, pos, sense
    loader.get_or_create_concept = concept
    loader.add_relation = lambda *a: None
    loader.add_url = lambda *a: None
    loader.store_data(loader.parse_data())
    types = defaultdict(set)
    for term, pos, sense in concepts:
        types[term].add(pos)
    assert 'GPE' in types['Kigali'] and 'LOC' in types['Aar']
    assert not types['city'] & {'GPE', 'FAC', 'LOC'}                         # a common noun
    assert not types['national capital'] & {'GPE', 'FAC', 'LOC'}
