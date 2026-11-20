"""The first LaSSI paper's entities load, as Parmenides relations in v1.6.0's vocabulary.

extra_entities.json (44 concepts, 33 relationships, added 9 Jun 2026) never loaded in any build up to v1.6.0: the
ParmenidesBuild writer asserted on its first entry's list-typed class, and the error was logged and skipped. Its
relationships are now relations/city_centres.txt, traffic_and_crowds.txt and parts_and_kinds.txt, read by the
Parmenides loader like relations.txt. Conversions (as release/v2.0.0, a95c01a, b1bc50d, bc3d326, 8221d39): a reflexive
relationship is written both ways only when the relation is symmetric; "hectic hasProperty traffic" is "traffic
hasProperty hectic"; composite_with is compositeFormWith (compound -> part); the four parts the file stated as
hasProperty (letter hasProperty front, street hasProperty corner, ...) are partOf, as LaSSI's own hasNModPartOf
examples have them; the common nouns city, city centre(s), city center(s) are LocationNoun, not LOC; the word lists
are not loaded (each word is in HOnK already), nor the sentence concept "traffic jam can slow traffic". Antonymy is
neqTo, as v1.6.0 files it (Oliver, 20 Nov 2026: load them).
"""
import os
import re
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir))

from knowledge_bases.parmenides_loader import ParmenidesLoader  # noqa: E402

PARMENIDES = os.path.join(HERE, os.pardir, 'supporting_files', 'parmenides')


def _relations():
    statements = []
    loader = ParmenidesLoader.__new__(ParmenidesLoader)
    loader.config = {'local_files': {'parmenides': PARMENIDES}}
    loader.mode, loader.source = 'graph', 'Parmenides'
    loader.builder = SimpleNamespace(should_cluster=False)
    loader.normalise_data = lambda term, pos: (term, pos)
    loader.graph_manager = SimpleNamespace(
        add_concept_to_graph=lambda term, pos, sense=None: None,
        add_relation_to_graph=lambda s, o, rel, w, s_pos, o_pos, s_sense, o_sense, source=None: statements.append(
            ((s, s_pos), rel, (o, o_pos))))
    loader.create_relations(loader.list_files('/relations'), None)
    return statements


def test_the_first_papers_entities_are_parmenides_relations():
    statements = _relations()
    assert (('city centre', 'LocationNoun'), 'partOf', ('city', 'LocationNoun')) in statements
    assert (('Newcastle', 'GPE'), 'isA', ('city', 'LocationNoun')) in statements
    assert (('traffic', 'Noun'), 'hasProperty', ('hectic', 'Adjective')) in statements
    assert (('slow', 'Adjective'), 'neqTo', ('fast', 'Adjective')) in statements
    assert (('front', 'Noun'), 'partOf', ('letter', 'Noun')) in statements


def test_every_relation_named_is_one_v160_has():
    names = {rel for _, rel, _ in _relations()}
    assert names <= {'eq', 'neqTo', 'isA', 'partOf', 'relatedTo', 'hasProperty', 'compositeFormWith'}


def test_no_common_noun_of_the_relation_files_is_a_named_entity():
    for _, _, (term, pos) in _relations():
        if term in ('city', 'city centre', 'city center', 'city centres', 'city centers', 'bus station',
                    'coach station', 'bus/coach station'):
            assert pos not in ('LOC', 'GPE', 'FAC'), (term, pos)


def test_named_stations_streets_and_car_parks_are_facilities():
    """Parmenides' location lists: the administrative areas (gpes.txt) are GPE; the stations, streets, roads, car
    park and church yard of the others were LOC up to v1.6.0, the OntoNotes type for places that are neither GPE nor
    facility; they are FAC (Oliver, 20 Nov 2026: FAC in, as for GeoNames)."""
    concepts = set()
    loader = ParmenidesLoader.__new__(ParmenidesLoader)
    loader.config = {'local_files': {'parmenides': PARMENIDES}}
    loader.mode, loader.source = 'graph', 'Parmenides'
    loader.builder = SimpleNamespace(should_cluster=False)
    loader.normalise_data = lambda term, pos: (term, pos)
    loader.graph_manager = SimpleNamespace(
        add_concept_to_graph=lambda term, pos, sense=None: concepts.add((term, pos)),
        add_relation_to_graph=lambda *a, **k: None, add_property_to_graph=lambda *a, **k: None)
    loader.store_data(loader.parse_data())
    assert ('Haymarket', 'FAC') in concepts and ('Fenkle Street', 'FAC') in concepts
    assert ('Northumberland Park Car Park', 'FAC') in concepts and ('Newcastle Bus Station', 'FAC') in concepts
    assert ('Tyne and Wear', 'GPE') in concepts
    assert not [c for c in concepts if c[1] == 'LOC']
